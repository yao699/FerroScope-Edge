# T54 — 修复 T17 F-01~F-04：短写、缺字段、长 ID 与采集延迟语义

- 任务：T54（kind=implementation），attempt 2 `9c356873-82e6-46a0-82d2-65fc90c30805`
- 日期：2026-12-02
- 范围：`k230/kpu_pipeline/`、`k230/docs/`
- 结论：**IMPLEMENTED / 17 个离线测试 PASS / py_compile PASS / 真实 T16 日志校验 PASS；未重新上板，UART 与真实光电触发仍 UNVERIFIED，不写 VERIFIED。**
- 未 commit；未修改 `pc_host/`、`docs/integration/protocol.md`、`algorithm/`、`hardware/`、`esp32p4/`。

## 1. Preflight

- 任务板：t54 attempt 1 `44c30b2c-…` 已 stale；本次使用自动派单的 attempt 2，并已 claim/in_progress。
- 输入评审：`docs/integration/reviews/2026-12-01_T17_k230_protocol_review.md`，verdict=needs_revision，F-01..F-04。
- 现有实现：`protocol_v1.py`（v1 映射/上传判定）、`serial_upload.py`（stdout/UART transport + retry）、`t13_pipeline.py`（采集/推理/上传）、`tests/test_t16_protocol.py`（7 个既有用例）。
- 复用判断：沿用 T16 的 v1 schema 与 `pc_host` 校验器，不重写协议、不改消费端；仅修 K230 生产端与回归测试。
- 环境：`algorithm/.venv` 的 Python（onnx/onnxruntime 环境）用于运行离线测试；板端未在本次修复后重新执行，原因见 §5。

## 2. F-01 — 短写重试不再拼接半帧

**位置**：`k230/kpu_pipeline/serial_upload.py`，`Uploader.send()`。

**原因**：原实现每次重试都发送完整 `payload`；若 transport 第一次只写入前半帧、第二次写入完整帧，串口流变成“半帧 + 完整帧”，仍可能返回 `sent=true`。

**修复**：

- 增加 `offset`，只发送 `payload[offset:]` 未写 suffix；
- `written` 做 `None/负数/超过 chunk` 归一化；
- 只有 `offset == len(payload)` 时返回 `sent=true`；
- 失败/短写仍按 `retries` 计数，不把半帧当成功。

**回归测试**：`test_partial_then_complete_writes_exactly_one_line`

- 假 transport 第一次只接受一半，第二次接受剩余；
- 断言 `report["sent"] is True`、`attempts == 2`、`bytes == len(line)+1`；
- 最终字节流恰好等于 `to_line(message) + "\n"`，只有一个 `\n`；
- `validate_lines(...)` 恰好返回 1 条，且 `result.ok is True`（1 valid / 0 invalid）。

## 3. F-02 — 缺字段不得发送

**位置**：`k230/kpu_pipeline/protocol_v1.py`，`build_v1()` 与 `is_uploadable()`。

**原因**：原 `ok/no_detection` 分支允许 `trigger_timestamp`、`image_sha256`、`image_bytes`、`capture_latency_ms` 为 `None`，`is_uploadable()` 只检查 `trigger_id`，因此残缺采集会被上传。

**修复**：

- 增加 `_capture_problem(ts, sha, image_bytes, latency, roi)`，对 `ok/no_detection` 校验：
  - `trigger_id` 为正整数；
  - `trigger_timestamp` 可规范化为带时区时间；
  - `image_sha256` 为 64 位 hex；
  - `image_bytes` 为正整数；
  - `capture_latency_ms` 为 0..60000 的有限数；
  - `roi` 为 2 个 1..4096 的整数。
- 任一缺失/非法：`result.status` 降级为 `error`，`error.code="K230_CAMERA_FAIL"`，message 列出缺失字段，`detections=[]`；`capture` 的四个证据字段置 `null`，满足 V013。
- `is_uploadable()` 做同样的字段重校验；`Uploader.send()` 发送前调用它，因此即使消息在 `build_v1` 后被篡改，也不会发送。
- 同时收紧 `roi`/`timings_ms` 的默认值：`ok/no_detection` 不再用 `[400,300]` 或 0 掩盖缺失；`timings_ms` 缺 `trigger_to_capture` 直接降级 error。

**回归测试**（5 个缺失 + 1 个非法 + 1 个篡改）：

- `test_missing_trigger_timestamp_is_not_uploadable`
- `test_missing_image_sha256_is_not_uploadable`
- `test_missing_image_bytes_is_not_uploadable`
- `test_missing_capture_latency_is_not_uploadable`
- `test_missing_roi_is_not_uploadable`
- `test_invalid_trigger_timestamp_is_not_uploadable`
- `test_uploader_revalidates_after_tampering`：`build_v1` 后将 `image_sha256` 改为 `None`，`Uploader` 不写、`reason=no_trigger`、`transport.calls=0`。

## 4. F-03 — 长 ID 的 message_id 不碰撞

**位置**：`k230/kpu_pipeline/protocol_v1.py`，`message_id` 构造。

**原因**：原实现 `("%s:%s:%d" % (...))[:80]`，当 `device_id` 64 + `run_id` 48 时，截断发生在 trigger 后缀之前，trigger 1/2 得到相同 80 字符前缀，消费端去重键碰撞。

**修复**：

- `_budget_id(value, limit=24)`：device/run 各最多 24 字符；
- 超长时保留 7 字符可读前缀 + `-` + 64-bit SHA-256 摘要（16 hex），总长 24；
- `message_id = "<device24>:<run24>:<trigger_id>"`，trigger 后缀始终保留，总长 ≤ 80；
- 对 `device_id=64/run_id=48` 的 trigger 1/2，message_id 不同且分别以 `:1`/`:2` 结尾。

**注意**：这是“可读前缀 + 64-bit 摘要”的唯一性边界；摘要碰撞概率可忽略但不是数学上的绝对保证。消费端仍必须按 `message_id` 去重，不能按 device/run 自行拼接。

**回归测试**：`test_long_ids_do_not_collide_and_keep_trigger`，并用 `validate_message(strict=True)` 校验两条消息。

## 5. F-04 — capture_latency_ms 语义

**位置**：`k230/kpu_pipeline/t13_pipeline.py`，`run()` 采集段。

**原因**：原实现在 `snapshot()`、`b.copy()`、`to_rgb888()`、`sensor.stop()`、`MediaManager.deinit()` 之后才计算 `ticks_diff(t_cap0, event.edge_ms)`，实际语义是“触发→采集阶段结束”，不是“触发→采集完成”。

**修复**：

- `b = sensor.snapshot(...)` 返回后立即 `t_snap_done = time.ticks_ms()`；
- `timing_ms.trigger_to_capture = ticks_diff(t_snap_done, event.edge_ms)`；
- `capture_latency_ms` 使用同一值，不再包含转换/停止/保存时间；
- 旧代码行已删除，`T16` 报告和 `T13` 报告已加语义修正说明。

**测试**：`test_capture_latency_is_taken_after_snapshot` 对源码做回归断言：`snapshot` 行 < `t_snap_done` 行 < `trigger_to_capture` 行，且旧表达式 `ticks_diff(t_cap0, event.edge_ms)` 不存在。

> 说明：本次没有重新上板，所以没有“新语义”的板端数值；旧 T16 证据中的 10 ms 是旧语义，不能与新值比较。

## 6. 验证命令与结果

```text
> algorithm\.venv\Scripts\python.exe -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v
Ran 17 tests in 0.032s
OK
exit 0

> algorithm\.venv\Scripts\python.exe -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py k230/kpu_pipeline/host/validate_t16_log.py
PYCOMPILE_EXIT=0

> algorithm\.venv\Scripts\python.exe k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_t13_upload.log
T16_LOG_OK: 1 frame(s), 0 invalid
exit 0
（真实 T16 日志：no_detection，1182 B，message_id k230-lp4-01:20250101_083735_450610:1）
```

`git diff --check -- k230/kpu_pipeline k230/docs` → exit 0；`git status --short` 仅显示未跟踪的 `k230/kpu_pipeline/`、`k230/docs/`，未 commit。

## 7. 仍未验证 / 边界

- 未重新上板执行 T13/T16；本次只有离线回归与真实历史日志回放，不能声称板端新行为 PASS。
- UART 物理接线、真实光电触发仍未验证；`UartTransport` 只是代码路径。
- `pc_host` 协议 schema/校验器、`docs/integration/protocol.md` 未改；T54 只收紧生产端。
- `message_id` 的 64-bit 摘要边界见 §4；消费端去重策略不变。
- 本次没有新增精度、FPS 或检测性能结论。

## 8. 变更文件

- `k230/kpu_pipeline/protocol_v1.py`
- `k230/kpu_pipeline/serial_upload.py`
- `k230/kpu_pipeline/t13_pipeline.py`
- `k230/kpu_pipeline/tests/test_t16_protocol.py`
- `k230/kpu_pipeline/README.md`
- `k230/docs/runbook_kpu_pipeline.md`
- `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md`
- `k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md`
- `k230/docs/reports/2026-12-02_T54_protocol_repair.md`（本文件）