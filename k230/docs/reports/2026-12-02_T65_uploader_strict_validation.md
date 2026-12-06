# T65 — Uploader 发送前严格校验原始消息（F-01/F-02）

- 任务：t65（repair），修复 T62 第三轮复审的 F-01（medium）与 F-02（low）。
- 范围：`k230/kpu_pipeline/**`、`k230/docs/reports/**`；未改 `pc_host/**`、`algorithm/**`、`hardware/**`、`esp32p4/**`。
- 结果：**IMPLEMENTED / OFFLINE TESTS PASS**；未上板，UART 与真实光电触发仍 **UNVERIFIED**，不写 VERIFIED。
- 日期：2026-12-02。

## 1. 问题与根因

`Uploader.send()` 原来只调用 `protocol_v1.is_uploadable()`。该函数是兼容旧消息的**容错闸门**，会归一化原始值：

- `_canonical_timestamp()` 会给无时区 timestamp 补 `+00:00`；
- `_int_or_none("1")` 会把字符串 `trigger_id` 变成整数；
- `_finite_or_none("10")` 会把字符串 latency 变成数字；
- `_sha_or_none()` 会先把 SHA 转小写。

因此，`build_v1()` 之后被篡改的原始消息仍可能通过 `is_uploadable()`，进入 transport。T62 复审实测四类篡改均 `sent=true`、`transport.calls=1`。

板端没有 `pc_host` 包，不能直接 import 上位机校验器。修复采用**板端等价严格校验器** `protocol_v1.validate_upload_message()`，并在测试中用 `pc_host.protocol.k230_detection.validate_message(strict=True)` 交叉核对错误码。

## 2. F-01 修复

`k230/kpu_pipeline/serial_upload.py` 的 `Uploader.send()` 现在：

1. 先用 `is_uploadable()` 保留原有语义（timeout/error 返回 `reason=no_trigger`，不发送）；
2. 对通过容错闸门的**原始 message** 调用 `protocol_v1.validate_upload_message(message, strict=True)`；
3. 不合法立即返回 `sent=false`、`reason=schema_invalid`、`attempts=0`，并附 `validation_code` / `validation_path`，**不调用 transport.write()**；
4. 合法才 `to_line()`、检查 `MAX_LINE_BYTES`，再进入已有短写重试逻辑。

严格校验覆盖：schema、顶层必需对象、`capture` 必需字段、`trigger_id` 原始 int、timestamp 必须带 `Z` 或 `±HH:MM` 且为合法 RFC3339、latency 必须是 number（非 bool/字符串）、SHA 必须 64 位小写十六进制、`image_bytes` 必须非 bool 且 >=1 的 int、ROI 两个正整数。

## 3. F-02 修复

`image_bytes` 在 `is_uploadable()` 和严格校验器中都明确排除 `bool`：

```python
isinstance(image_bytes, bool) or not isinstance(image_bytes, int) or image_bytes < 1
```

`False` 与 `True` 均拒绝，不发送；不会因为 `bool` 是 `int` 子类而放行。

## 4. 回归测试

新增/覆盖于 `k230/kpu_pipeline/tests/test_t16_protocol.py`：

| 用例 | 篡改 | 期望 |
|---|---|---|
| `test_naive_timestamp_tamper_is_not_sent` | `2025-01-01T08:11:48`（无时区） | V007，`schema_invalid`，calls=0 |
| `test_string_trigger_id_tamper_is_not_sent` | `"1"` | V015，`schema_invalid`，calls=0 |
| `test_string_latency_tamper_is_not_sent` | `"10"` | V003，`schema_invalid`，calls=0 |
| `test_uppercase_sha_tamper_is_not_sent` | 大写 SHA | V014，`schema_invalid`，calls=0 |
| `test_bool_image_bytes_is_rejected_and_not_sent` | `False` / `True` | 拒绝，`no_trigger`，calls=0 |
| `test_uploader_valid_build_sends_once` | 未篡改的 `build_v1` | `sent=true`，calls=1 |

四类 tamper 还同时断言：
- 容错闸门 `is_uploadable()` 原本会接受（证明 F-01 的真实性）；
- `protocol_v1.validate_upload_message()` 失败且错误码匹配；
- `pc_host.protocol.k230_detection.validate_message(strict=True)` 也失败并包含同一错误码；
- `Uploader` 不调用 transport。

原有 `zero/-1/invalid-date`、缺字段、timeout、短写、partial-then-success、长 ID、snapshot 时序测试全部保留。

## 5. 验证命令与结果

```text
python -m unittest discover -s k230/kpu_pipeline/tests -p "test_*.py" -v
→ Ran 26 tests in 0.025s
→ OK
→ exit 0

python -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py
→ exit 0
```

## 6. 限制

- 未连接 K230，未执行板端上传；`stdout`/`uart` 实机传输均未重新测试。
- 未接光电传感器；真实触发仍 UNVERIFIED。
- 板端严格校验器是 `pc_host` 校验器的**上传相关子集**，不是完整 schema 实现；测试用上位机校验器交叉核对本轮四类错误码。
- 未 commit；仅修改 `k230/kpu_pipeline/**` 与本报告。