# T66 独立复审报告：T62 F-01/F-02 定向修复（第 4 轮）

- 复审对象：t65（T62 F-01/F-02 repair）
- 复审任务：t66，attempt 1，attempt_id `28d24e0e-466f-43c7-b049-91e14d456b22`
- 复审日期：2026-12-02
- 范围：`docs/integration/reviews/**`（只写本报告）；未改代码、未 commit、未碰板子
- 结论：**PASS（静态/离线复审）**。T62 F-01/F-02 已由 t65 关闭；真实 UART/USB CDC 上传与真实光电触发仍未验证，不写成 VERIFIED。

## 1. Preflight 与输入

- 读取 `k230/kpu_pipeline/serial_upload.py`（150 行）、`k230/kpu_pipeline/protocol_v1.py`（551 行）、`k230/kpu_pipeline/tests/test_t16_protocol.py`（344 行）、`k230/docs/reports/2026-12-02_T65_uploader_strict_validation.md`、`k230/docs/evidence/t13/t13_run4.json`。
- 使用仓库内 `algorithm/.venv` 的 CPython 3.12 运行；测试路径为 `k230/kpu_pipeline/tests`。
- 不依赖测试辅助函数的结论：本报告独立构造消息、独立调用 `Uploader.send`，并统计 transport 的 `write()` 调用次数。

## 2. 修复点核对

### 2.1 Uploader 在写 transport 前校验原始 message

`serial_upload.py:79-100` 的顺序为：

1. 先调用 `protocol_v1.is_uploadable()`（`:80`），保留 timeout/error 不发、短写重试等既有语义；
2. 对**原始** `message` 调用 `protocol_v1.validate_upload_message(message, strict=True)`（`:91`）；
3. 校验失败立即返回 `sent=False`、`reason="schema_invalid"`、`attempts=0`，并带 `validation_code`/`validation_path`（`:92-100`），**尚未执行 `to_line()`，也未调用 `transport.write()`**；
4. 只有严格校验通过后才进入 `to_line()`、`MAX_LINE_BYTES` 检查与短写重试（`:101-143`）。

这与 T62 F-01 的根因对应：`is_uploadable()` 会归一化 timestamp/trigger_id/latency/SHA，不能作为写 transport 前的唯一闸门；现在严格校验在容错闸门之后、写之前执行。

### 2.2 严格校验器覆盖四类篡改

`protocol_v1.py:446-519` 的 `validate_upload_message()`：

- `:462-467` 校验 `schema`、顶层必需字段；
- `:490-494` 校验 `capture` 的 7 个必需字段；
- `:498-500` `trigger_id` 必须是原始 int（排除 bool）且 >=1；
- `:501-502` `trigger_timestamp` 必须带 `Z` 或 `±HH:MM` 且为合法 RFC3339；
- `:503-505` `capture_latency_ms` 必须是有限 number（排除 bool/字符串）；
- `:506-509` `image_sha256` 必须是 64 位小写十六进制；
- `:510-513` `image_bytes` 必须是非 bool、>=1 的 int；
- `:514-518` ROI 必须是两个 1..4096 的 int。

`is_uploadable()`（`:522-544`）仍保留容错归一化，但其注释明确要求 `Uploader.send()` 再做原始严格校验；两者职责分离。

### 2.3 F-02：bool image_bytes

`protocol_v1.py:237-239`（容错闸门）与 `:510-513`（严格校验）均显式排除 `bool`，不会因为 `bool` 是 `int` 子类而放行；`False`/`True` 均被拒绝。

## 3. 独立实测

使用 `k230/docs/evidence/t13/t13_run4.json` 构造正常 `build_v1()` 消息；下列每个 case 都重新深拷贝消息、修改一个字段，然后实际调用 `Uploader(transport, retries=2).send(msg)`。`RecordingTransport` 统计 `write()` 次数，不伪造返回。

| case | 篡改 | `is_uploadable()`（容错） | 严格校验码 | `pc_host` strict | `sent` | `calls` |
|---|---|---|---|---|---|---|
| 正常 build_v1 | 无 | True | ok | 通过 | **True** | **1** |
| naive timestamp | `2025-01-01T08:11:48`（无时区） | True（归一化会补时区） | V007_TIMESTAMP_INVALID | 同名错误 | False | 0 |
| string trigger_id | `"1"` | True（会转 int） | V015_TRIGGER_ID_INVALID | V015 + V003 | False | 0 |
| string latency | `"10"` | True（会转 number） | V003_FIELD_MISSING | V003 | False | 0 |
| uppercase SHA | 64 位大写 | True（会转小写） | V014_IMAGE_HASH_INVALID | V014 | False | 0 |
| bool image_bytes False | `False` | False | V003_FIELD_MISSING | V003 | False | 0 |
| bool image_bytes True | `True` | False | V003_FIELD_MISSING | V003 | False | 0 |

正常消息：`sent=True`、`reason=ok`、`calls=1`、`bytes=2206`，无回归。四类 tamper 均为 `sent=False`、`reason=schema_invalid`、`calls=0`；bool 两例因容错闸门先拒绝，返回 `reason=no_trigger`、`calls=0`，满足“拒绝且不发送”。

## 4. t65 回归测试是否真正走 Uploader

是。`test_t16_protocol.py` 中：

- `_assert_raw_schema_tamper_is_not_sent()`（`:240-258`）显式调用 `serial_upload.Uploader(transport, retries=2).send(msg)`，并断言 `report["sent"] is False`、`transport.calls == 0`；四个 tamper 测试（`:260-275`）复用它。
- `test_bool_image_bytes_is_rejected_and_not_sent()`（`:277-289`）对 `False`/`True` 各构造消息并调用 `Uploader.send()`，断言不发送、`calls == 0`。
- `test_uploader_valid_build_sends_once()`（`:123-131`）断言正常消息 `sent=True`、`calls=1`。
- `test_uploader_revalidates_after_tampering()`（`:302-311`）在 `build_v1` 后把 `image_sha256` 置为 `None`，仍走 Uploader，验证不是只测 `validate_message`。

不是“只改 is_uploadable 或只测 schema”的情况。

## 5. 验证命令与结果

```text
python -m unittest discover -s k230/kpu_pipeline/tests -p "test_*.py" -v
→ Ran 26 tests in 0.027s
→ OK
→ exit 0

python -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py
→ exit 0
```

独立探针（`Uploader.send` + RecordingTransport）结果见 §3，`PROBE_OK`，exit 0。

## 6. 验收矩阵

| t66 验收项 | 结果 | 证据 |
|---|---|---|
| 四类 tamper 均不发送，`transport.calls=0` | PASS | 独立探针：V007/V015/V003/V014，`sent=False`、`calls=0` |
| 正常 `build_v1` `sent=true`、`calls=1` | PASS | 独立探针：`sent=True`、`calls=1`、`bytes=2206` |
| bool `image_bytes` False/True 拒绝且不发送 | PASS | 独立探针 + `test_bool_image_bytes...`，`calls=0` |
| t65 回归确实走 `Uploader.send` | PASS | `_assert_raw_schema_tamper_is_not_sent`、bool 测试均调用 Uploader 并检查 calls |
| 只审 F-01/F-02、不改代码/不 commit/不碰板子 | PASS | 仅写本报告；未运行板端命令 |

## 7. 范围观察与限制

1. **O-01（范围登记）**：t65 的 changedPaths 使用 inScope 通配符；实际改动为 `k230/kpu_pipeline/protocol_v1.py`、`serial_upload.py`、`tests/test_t16_protocol.py` 及 T65 报告。属于登记方式问题，不影响本轮代码结论，建议后续任务用精确路径。
2. **O-02（已知限制）**：`validate_upload_message()` 是板端“上传相关子集”，未覆盖完整 JSON Schema 的所有约束（例如未知顶层键）；T65 报告已声明这一点。T66 只核对 T62 F-01/F-02 的四类篡改与 bool，不把“完整 schema 等价”写成已证明。
3. **O-03（未验证项）**：未连接 K230，未执行真实 UART/USB CDC 上传，未接光电传感器；T65/T66 均为离线结论，不写 VERIFIED。

## 8. 结论

T65 在 `Uploader.send()` 写 transport 前对原始消息执行严格校验，四类归一化绕过均被拒绝，bool `image_bytes` 的 F-02 回归已关闭；正常 `build_v1` 仍正常发送。**T66 结论：PASS（静态/离线）**。真实硬件/串口上传仍为 UNVERIFIED。