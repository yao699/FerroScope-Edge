# T61 — T17 复审 R-01~R-03 修复（repair round 3）

- 任务：T61（kind=repair），attempt 1 `5e279f01-68cf-4a5b-8cff-bf2d9e07f0ec`
- 日期：2026-12-02
- 范围：`k230/kpu_pipeline/`、`k230/docs/`；未改 `pc_host/`、`docs/integration/protocol.md`、`algorithm/`、`hardware/`、`esp32p4/`
- 结论：**离线修复完成 / 20 个离线测试 PASS / py_compile PASS / 真实 T16 日志回放 PASS；未重新上板；UART 与真实光电触发仍 UNVERIFIED，不写 VERIFIED。**
- 未 commit。

## 1. Preflight

- 任务板：t61 attempt 1 已 claim 并置 in_progress；来源 t58 复审（needs_revision，R-01 high / R-02 medium / R-03 low）。
- 现有实现：`protocol_v1.py`、`serial_upload.py`、`t13_pipeline.py`、`tests/test_t16_protocol.py`、`README.md`、T16 报告。
- 复用判断：沿用 T54 的短写 suffix 重试、缺字段降级、长 ID 预算与采集延迟语义；本轮只补 R-01~R-03，不重写协议、不改 `pc_host` 校验器。
- 环境：`algorithm\.venv\Scripts\python.exe`（Python 3.12，含 onnx/onnxruntime，可导入 `pc_host.protocol.k230_detection`）。

## 2. R-01（high）— error 不得保留 trigger_id，缺字段消息必须是合法 schema

**问题**：`build_v1` 在 `ok/no_detection` 因缺 capture 字段降级为 `error` 时，清了 `trigger_timestamp/capture_latency_ms/image_sha256/image_bytes`，但保留了 `capture.trigger_id`。这违反 v1 的 V013（error/timeout 时 trigger_id 必须为 null），且原测试只断言 `is_uploadable=false`，没有真正调用 `validate_message`。

**修复**：
- `protocol_v1.py` 的 `if status == "error":` 分支增加 `trigger_id = None`。
- `_assert_missing_capture_field` 增加：
  - `assertIsNone(msg["capture"]["trigger_id"])`；
  - `validate_message(msg, strict=True)` 并断言 `.ok`，覆盖 5 个缺字段（trigger_timestamp、image_sha256、image_bytes、capture_latency_ms、roi）。
- 顺带把 `test_invalid_trigger_timestamp_is_not_uploadable` 也改为断言降级消息 schema 合法、trigger_id 为 null。

**结果**：5/5 缺字段降级消息均 `validate_message(strict=True).ok == True`；不再出现 V013。

## 3. R-02（medium）— image_bytes 与 timestamp 的严格校验

**问题**：
- `is_uploadable()` 用 `_int_or_none()` 归一化 `image_bytes`，篡改后的 `0/-1` 可能被当作普通整数；`_capture_problem()` 只检查 `None`，因此 `0/-1` 未被拒绝。
- `_canonical_timestamp()` 只检查“含 T/时区”或截取前 19 字符，`2025-13-40T08:11:48+00:00` 这类形态合法但日期非法的值会通过。

**修复**：
- 新增 `_positive_int_or_none()`：仅接受非 bool 的 `int >= 1`，不做字符串/浮点强转；`build_v1` 的 `image_bytes` 使用它。
- `_capture_problem()` 对 `image_bytes` 要求 `isinstance(int) and not bool and >= 1`；`is_uploadable()` 不再归一化 `image_bytes`，直接把原始 capture 值交给 `_capture_problem()`。
- `_canonical_timestamp()` 重写为严格解析：
  - 日期 `YYYY-MM-DD`、时间 `HH:MM:SS`、可选 1..6 位小数、`Z` 或 `±HH:MM`；
  - 校验月份 1..12、按闰年校验日、时 0..23、分/秒 0..59、偏移 0..23:59；
  - 板端无时区 `YYYY-MM-DD HH:MM:SS`（或 `T` 分隔）仍规范化为 `...+00:00`，`clock_synced=false` 语义不变。
- 新增 3 个 tamper 回归：
  - `test_zero_image_bytes_tamper_is_not_sent`（0，schema V003）；
  - `test_negative_image_bytes_tamper_is_not_sent`（-1，schema V003）；
  - `test_invalid_date_tamper_is_not_sent`（`2025-13-40T08:11:48+00:00`，schema V007）；
  - 每个都断言 `is_uploadable=false`、`validate_message(strict=True)` 失败且含对应 code、`Uploader` 不调用 transport。

**结果**：0/-1/非法日期均被拒绝，Uploader `sent=false reason=no_trigger transport.calls=0`。

## 4. R-03（low）— 文档语义与 is_uploadable 描述

**问题**：
- `README.md` 把旧 T16 板端 10 ms 的语义写成“触发→采集开始”，实际旧实现是在转换/停止之后取值，语义是“触发→采集阶段结束（含转换/停止）”。
- T16 报告把所有上传条件写成“有 trigger_id”，没有说明还校验 timestamp/latency/sha/bytes/roi。

**修复**：
- `k230/kpu_pipeline/README.md` §10.1：
  - 明确 T54 当前语义为“触发→快照完成”；
  - 旧 T16 10 ms 语义改为“触发→采集阶段结束（含转换/停止）”，并注明两者不可直接比较；
  - 上传条件补充六项 capture 字段重校验，明确“不是只查 trigger_id”。
- `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md` §3.1：
  - `is_uploadable()` 描述改为“仅允许 ok/no_detection，且 trigger_id、timestamp、latency、sha、bytes、roi 全部通过重校验；timeout/error 不发送”。

> 说明：代码当前 `capture_latency_ms` 仍是 T54 的“触发→快照完成”；本轮没有改 t13_pipeline，也没有把旧 10 ms 数值改写成新语义。文档同时保留两种语义，避免把历史证据误读为同一口径。

## 5. 验证命令与结果

```text
> algorithm\.venv\Scripts\python.exe -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v
Ran 20 tests in 0.032s
OK
exit 0

> algorithm\.venv\Scripts\python.exe -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py k230/kpu_pipeline/host/validate_t16_log.py
PYCOMPILE_EXIT=0
exit 0

> algorithm\.venv\Scripts\python.exe k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_t13_upload.log
{
  "frames_ok": 1,
  "frames_invalid": 0,
  "frames": [
    {"line": 9, "ok": true, "message_id": "k230-lp4-01:20250101_083735_450610:1",
     "status": "no_detection", "codes": [], "bytes": 1182}
  ],
  "invalid": []
}
T16_LOG_OK: 1 frame(s), 0 invalid
exit 0
```

## 6. 仍未验证 / 边界

- 未重新上板；本轮只有离线测试与真实历史 T16 日志回放，不能声称板端新行为 PASS。
- UART 物理接线、真实光电触发仍未验证；`UartTransport` 只是代码路径。
- 没有新增精度、FPS、数据集或硬件结论。
- `pc_host` schema/校验器、`docs/integration/protocol.md` 未改；K230 生产端只收紧，不改变 v1 公共字段。

## 7. 变更文件

- `k230/kpu_pipeline/protocol_v1.py`
- `k230/kpu_pipeline/tests/test_t16_protocol.py`
- `k230/kpu_pipeline/README.md`
- `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md`
- `k230/docs/reports/2026-12-02_T61_protocol_repair_round3.md`（本文件）