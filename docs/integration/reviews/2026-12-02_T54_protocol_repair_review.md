# T54 协议修复独立复审（质量门 2 复审）

- 任务：t58 — T54 协议修复独立复审（round 2）
- 评审对象：t54（`9c356873-82e6-46a0-82d2-65fc90c30805`），T17 F-01~F-04 修复
- 评审人：algorithm_agent
- 日期：2026-12-02
- 范围：只读复核 `k230/kpu_pipeline/`、`k230/docs/` 与 T54 报告；仅写本报告
- 结论：**needs_revision**。F-01、F-03、F-04 代码层面关闭；F-02 的主要失败路径仍产出 schema-invalid 的 error 消息，且 `is_uploadable()` 的二次校验仍接受部分非法字段。不能判 PASS。

## 1. Preflight

- 任务板：t58 为 review（round 2），reviewed task=t54；本文只做静态/离线复核，不改代码、不 commit。
- 读取：`k230/kpu_pipeline/protocol_v1.py`（342 行）、`serial_upload.py`（127 行）、`t13_pipeline.py`（采集段）、`tests/test_t16_protocol.py`（253 行）、`k230/docs/reports/2026-12-02_T54_protocol_repair.md`、T16/T13 报告、`k230/kpu_pipeline/README.md`、`k230/docs/runbook_kpu_pipeline.md`、`pc_host/protocol/k230_detection.py` 校验器。
- 基线：T54 报告 §8 声称仅改 `k230/kpu_pipeline/` 与 `k230/docs/` 下 9 个文件；工作区这些文件仍为未跟踪状态，无法用 `git diff` 与提交基线比较。文件时间戳佐证：T54 文件为 2026-12-02 11:04–11:08；`pc_host/protocol/schema.json` 为 2026-12-01 17:11、`docs/integration/protocol.md` 为 2026-12-01 17:14，均早于 T54。未发现 T54 越界修改证据。
- 限制：没有重新上板；不评价 UART、真实光电触发、板端连续运行或新语义的实测延迟。本轮不把任何硬件项写成 PASS。

## 2. 实际执行的验证

全部使用 `algorithm/.venv`（Python 3.12.13）：

```text
> algorithm\.venv\Scripts\python.exe -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v
Ran 17 tests in 0.027s
OK
exit 0

> algorithm\.venv\Scripts\python.exe -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py
PY_COMPILE_EXIT=0

> algorithm\.venv\Scripts\python.exe k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_t13_upload.log
{"frames_ok": 1, "frames_invalid": 0, ...}
T16_LOG_OK: 1 frame(s), 0 invalid
VALIDATOR_EXIT=0
```

附加独立探针（未修改仓库文件）：

- F-01：用每次只接受 7 字节、随后接受剩余字节的 transport，`Uploader.send` 返回 `sent=True attempts=4 bytes=2206`，最终流 `newlines=1` 且与 `to_line(message)+"\n"` 完全相等。
- F-03：`device_id="d"*64`、`run_id="r"*48`、trigger 1/2 的 `message_id` 分别为 `ddddddd-d91323a5298f3b9f:rrrrrrr-a717f01b52129389:1` 与 `...:2`，唯一且都 ≤80。
- F-04：`t13_pipeline.py:169-178` 在 `sensor.snapshot()` 返回后立即取 `t_snap_done`，`trigger_to_capture = ticks_diff(t_snap_done, edge_ms)`；源码中已无 `ticks_diff(t_cap0, event.edge_ms)`。

## 3. 逐项结论

### F-01 短写重试 — PASS

`serial_upload.py:91-116` 维护 `offset`，重试只发送 `payload[offset:]`；只有 `offset == len(payload)` 才返回 `sent=true`。`test_partial_then_complete_writes_exactly_one_line`（`tests/test_t16_protocol.py:153-167`）不仅检查 attempts，还用 `validate_lines` 对最终字节流断言 1 valid / 0 invalid，并检查只有一个换行。独立多段短写探针也得到恰好一行完整 JSON。原 T17 F-01 关闭。

### F-02 缺字段降级 / Uploader 二次校验 — FAIL（残留 R-01、R-02）

缺失字段的“不发送”部分有效：`build_v1` 对 `trigger_timestamp`、`image_sha256`、`image_bytes`、`capture_latency_ms`/`trigger_to_capture`、`roi` 缺失均降级为 `error`，`is_uploadable=false`；`Uploader.send` 不写 transport。5 个缺字段测试与 1 个篡改测试均通过。

但以下两点未关闭：

**R-01（high）— 降级后的 error 消息仍是 schema-invalid。**

`protocol_v1.py:216-236` 把 status 改为 `error`，但 `trigger_id` 没有被清空；`capture` 在 `:254-263` 仍写入原来的正整数 `trigger_id`。T14 校验器的 error 分支要求 `capture.trigger_id` 为 null（`pc_host/protocol/k230_detection.py:610-615`，V013）。实测：

```text
trigger_timestamp  status=error trigger_id=1 schema_ok=False codes=['V013_STATUS_INCONSISTENT']
image_sha256       status=error trigger_id=1 schema_ok=False codes=['V013_STATUS_INCONSISTENT']
image_bytes        status=error trigger_id=1 schema_ok=False codes=['V013_STATUS_INCONSISTENT']
roi                status=error trigger_id=1 schema_ok=False codes=['V013_STATUS_INCONSISTENT']
trigger_to_capture status=error trigger_id=1 schema_ok=False codes=['V013_STATUS_INCONSISTENT']
```

把 `capture.trigger_id` 置 null 后，同一消息 `schema_ok=True`。因此 T54 报告 §3 “capture 的四个证据字段置 null，满足 V013”不成立：遗漏了 trigger_id；现有 `_assert_missing_capture_field` 只断言 status/error/is_uploadable，没有对降级消息调用 `validate_message`，所以测试未暴露该回归。

**R-02（medium）— `is_uploadable()` 不是真正的字段有效性校验。**

`_capture_problem`（`protocol_v1.py:136-150`）只检查 `image_bytes is None`，不检查正整数；`_canonical_timestamp`（`:57-67`）只做形态拼接，不验证 RFC3339 的日期/时间范围。`Uploader.send`（`serial_upload.py:79-87`）依赖 `is_uploadable`，于是以下消息被实际发送：

```text
image_bytes=0    is_uploadable=True schema_ok=False V003_FIELD_MISSING sent=True calls=1
image_bytes=-1   is_uploadable=True schema_ok=False V003_FIELD_MISSING sent=True calls=1
trigger_timestamp="2026-99-99T99:99:99+00:00" is_uploadable=True schema_ok=False V007_TIMESTAMP_INVALID sent=True calls=1
```

这与 README “缺失/非法…不发送空/残缺帧”（`k230/kpu_pipeline/README.md:178-181`）及 T54 报告 §3 的“同样的字段重校验”不一致。若只把 F-02 理解为“缺字段”，5 个缺失用例确实通过；但 T54 报告明确声称“非法”也降级，Uploader 二次校验应拒绝 schema-invalid 消息，故仍判 F-02 未完全关闭。

### F-03 长 ID — PASS

`protocol_v1.py:167-173` 对 device/run 各限 24 字符，超长时保留 7 字符可读前缀 + 16 hex SHA-256 摘要；`:277-281` 保留 `:<trigger_id>` 后缀。`test_long_ids_do_not_collide_and_keep_trigger`（`tests/test_t16_protocol.py:222-237`）覆盖 64/48 长 ID 的 trigger 1/2，并做 strict schema 校验；独立探针结果一致。64-bit 摘要碰撞是已记录的边界，不阻塞。原 T17 F-03 关闭。

### F-04 采集延迟语义 — PASS（代码），文档有低危残留 R-03

`t13_pipeline.py:169-178` 在 `snapshot()` 返回后立即取 `t_snap_done`，`capture_latency_ms` 与 `timing_ms.trigger_to_capture` 同值，不再包含 `copy/to_rgb888/stop/deinit/save`。`test_capture_latency_is_taken_after_snapshot`（`tests/test_t16_protocol.py:239-249`）检查源码顺序并断言旧表达式不存在。T13/T16 报告均加了“旧值 10 ms 是旧语义、不可直接比较”的修正说明。代码语义关闭；未重新上板，不声称新值已实测。

**R-03（low）— 文档仍有一处旧语义写反。** `k230/kpu_pipeline/README.md:187` 写“旧 T16 板端 10 ms 数值语义为‘触发→采集开始’”，而 T13 报告 `:65`、T16 报告 `:55`、T54 报告 `:87` 都写“触发→采集阶段结束（含转换/停止）”。另外 T16 报告 `:49` 仍写“`is_uploadable()` 仅允许 `ok`/`no_detection` 且有 trigger_id”，未反映 T54 新增的字段校验，容易误导后续维护。应统一措辞。

## 4. 验收矩阵

| 项 | 结果 | 说明 |
|---|---|---|
| F-01 短写恰好 1 valid/0 invalid | PASS | 测试 + 独立多段短写探针；`sent=true` 仅在整帧写完 |
| F-02 缺字段降级 + 不发送 | PARTIAL | 5 个缺失字段不发送，但降级消息 schema-invalid（R-01） |
| F-02 Uploader 二次校验拒绝非法值 | FAIL | image_bytes 0/-1、非法形态 timestamp 仍发送（R-02） |
| F-03 长 ID 不碰撞且保留 trigger | PASS | 64/48 + trigger 1/2 唯一，≤80 |
| F-04 snapshot 后取延迟 | PASS | 源码顺序与旧表达式断言；文档有 R-03 |
| 回归 17/17、py_compile、T16 回放 | PASS | 17 tests OK；exit 0；frames_ok=1/invalid=0 |
| 无越界修改/未 commit | PASS（受限） | 仅见 k230 文件 12-02 时间戳；无提交基线，无法做完整 diff |

## 5. 非阻塞观察

- `Uploader.send` 对所有不可上传消息返回 `reason="no_trigger"`，包括“采集字段缺失/被篡改”；语义上容易与真正的 trigger timeout 混淆，建议区分 `not_uploadable` 或 `invalid_capture`。
- F-01 只覆盖 transport 返回短计数的场景；若 transport 在写入部分字节后抛异常，`offset` 无法得知已写入量，仍可能留下半帧。该风险未在 T54 测试中覆盖，建议在 transport 契约中写明“抛异常前不得有部分写入”，或增加可查询写入量的接口。
- F-04 的回归测试是源码文本顺序断言，能防止旧表达式回归，但不证明运行时取点正确；重新上板时仍需记录新语义的 `capture_latency_ms`。
- 本轮未重跑 UART、真实光电触发、板端连续运行；这些仍是 T37/T39 的验证范围，不能因本报告写成 PASS。

## 6. 结论与要求

**verdict = needs_revision。**

T54 对 T17 F-01、F-03、F-04 的代码修复成立，F-02 的“缺字段不发送”也成立；但 F-02 的降级路径仍生成 schema-invalid 的 error 消息（R-01），且 `is_uploadable` 对非法 `image_bytes`/时间戳仍放行并实际发送（R-02）。在这些问题修复并由新的独立复审确认前，t54 不能作为质量门 2 的 PASS，也不能写 VERIFIED。

required fixes：

1. R-01：`build_v1` 降级为 `error` 时把 `capture.trigger_id` 置 `None`；在 `_assert_missing_capture_field` 中对降级消息增加 `validate_message(..., strict=True).ok` 断言；覆盖 5 个缺字段。
2. R-02：`_capture_problem`/`is_uploadable` 校验 `image_bytes` 为 ≥1 的整数；对 timestamp 做严格 RFC3339 校验（或复用等价校验），不接受仅“看起来像”的字符串；增加 tamper 回归（0、-1、非法日期）并断言 `Uploader` 不调用 transport。
3. R-03：统一 `README.md:187` 与 T16 报告 `:49` 的语义/判定描述；不要求重新上板。

本报告只新增评审文档，未修改任何实现文件，未 commit。