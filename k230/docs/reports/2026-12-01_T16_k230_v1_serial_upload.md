# T16 — K230 v1 检测协议与串口上传（含触发元数据）

状态：**IMPLEMENTED / 真实 K230 USB CDC 上传 PASS / UART 引脚未测 / 未 commit / 非 VERIFIED**
日期：2026-12-01
板卡：01Studio CanMV-K230-LP4-V3.0，COM16，CanMV v1.8-85-g80daa49
任务：t16，attempt `4b5c78e1-e627-4b31-b260-fa704a61b37b`

## 1. 结论

T13 的扁平结果已能转换为 `k230.detection.v1`，并补齐
`trigger_id`、`trigger_timestamp`、`capture_latency_ms`。在真实 K230 上：

- 合成 `ok` 帧：987 B，schema 校验通过，`T16_UPLOAD sent=true`；
- 真实 T13 一次软件触发：`no_detection`，v1 1182 B，schema 校验通过，
  `T16_UPLOAD sent=true`；
- GPIO 超时：`is_uploadable=false`，`sent=false reason=no_trigger`，
  日志中没有空 JSON 行；
- 重发/短写：7 个离线 unittest 覆盖，2 次失败后成功与耗尽路径均通过。

边界：`stdout` 是 USB CDC 串口链路，已实测；`UartTransport` 代码存在但
**未接 UART 引脚、未实测**，不得写成 UART PASS。无 ACK，重发只覆盖写失败/
短写，消费端必须按 `message_id` 去重。真实光电触发仍未接线（UNVERIFIED）。

## 2. Preflight

- 任务板：t16 为 `work`，依赖 T13/T14；T13 已 completed，T14 协议已交付
  `pc_host/protocol/schema.json`、`docs/integration/protocol.md`。
- 现有实现：`k230/kpu_pipeline/t13_pipeline.py` 已输出扁平 JSON；未发现既有
  v1 适配器或串口 Uploader，新增而不是重写。
- 复用：直接复用 `pc_host.protocol.k230_detection` 的 schema 校验；不复制规则。
- 范围：只改 `k230/**`；未改 `pc_host/**`、`algorithm/**`、根文档。
- 硬件：COM16 在线；T11 uint8 kmodel 3,079,728 B
  `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb`。

## 3. 实现

### 3.1 `k230/kpu_pipeline/protocol_v1.py`

- `build_v1(payload, device_id, clock_synced=False, firmware=None)`：
  T13 flat → v1；`status=ok & detections=[]` 映射为 `no_detection`；
  timeout 映射为 `K230_TRIGGER_TIMEOUT`；错误文本映射为
  CAMERA/MODEL/INFERENCE/STORAGE/UNKNOWN。
- `capture.trigger_id` 原样保留；缺 trigger_id 直接报错，不伪造。
- `capture_latency_ms = timings.trigger_to_capture`；时间戳把
  `YYYY-MM-DD HH:MM:SS` 转为 `...+00:00`，板端未校时则
  `clock_synced=false`。
- bbox `[x,y,w,h]`，`bbox_space="roi"`；`message_id` 为
  `<device>:<run_id>:<trigger_id>`。
- `is_uploadable()` 仅允许 `ok` / `no_detection`，且
  `trigger_id`、`trigger_timestamp`、`capture_latency_ms`、`image_sha256`、
  `image_bytes`、`roi` 必须全部通过重校验（不是只查 `trigger_id`）；
  timeout/error 不发送。
- `to_line()` 输出一行 JSON，限制 ≤16384 B。

> **T54 语义修正（2026-12-02）**：`capture_latency_ms` 原实现是在
> `snapshot()`、转换、`sensor.stop()`/`deinit()` 之后才计算，语义实际为
> “触发→采集阶段结束（含转换/停止）”。T54 改为在 `snapshot()` 返回后立即取时间，语义为
> “触发→快照完成”；`timing_ms.trigger_to_capture` 同值。本文 §4 的旧板端
> 数值 10 ms 是旧语义，不能与新值直接比较。T54 同时增加了短写 suffix 重试、
> 缺字段降级 error、长 ID 预算；详见 `2026-12-02_T54_protocol_repair.md`。

### 3.2 `k230/kpu_pipeline/serial_upload.py`

- `StdoutTransport`：写 USB CDC/REPL stdout，每行一个 JSON。
- `UartTransport`：可配 `uart_id/baudrate/tx/rx`；代码路径存在，**未接线**。
- `Uploader.send()`：仅可上传消息写一行；短写/异常按 `retries` 重试；
  无 ACK；timeout 返回 `sent=false reason=no_trigger attempts=0`。

### 3.3 集成

`t13_pipeline.py` 新增 `capture_latency_ms`、`_v1.json`、`T16_*` 日志和
`--upload` 参数（`--transport stdout|uart`、`--device-id`、`--clock-synced`、
`--uart-id/--baudrate/--tx/--rx`、`--retries/--retry-delay-ms`）。协议模块
采用 lazy import，缺文件时 T13 仍可独立运行。

## 4. 验证

命令与结果：

```text
python -m py_compile k230/kpu_pipeline/protocol_v1.py \
  k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py \
  k230/kpu_pipeline/host/validate_t16_log.py \
  k230/kpu_pipeline/tests/t16_board_smoke.py
PY_COMPILE_EXIT=0

python -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v
Ran 7 tests ... OK   (exit 0)

python k230/kpu_pipeline/host/validate_t16_log.py \
  --file k230/docs/evidence/t16/board_smoke.log
T16_LOG_OK: 1 frame(s), 0 invalid (exit 0)

python k230/kpu_pipeline/host/validate_t16_log.py \
  --file k230/docs/evidence/t16/board_t13_upload.log
T16_LOG_OK: 1 frame(s), 0 invalid (exit 0)
```

板端原始证据：

- `k230/docs/evidence/t16/board_smoke.log`（合成 ok 帧，987 B；仅协议/上传测试，
  不是检测精度数据）。
- `k230/docs/evidence/t16/board_t13_upload.log`（真实 T13 →
  `no_detection`，1182 B；`T16_UPLOAD sent=true`）。
- `k230/docs/evidence/t16/board_t13_v1.json`（从板端复制，1182 B，
  `validate_file(..., strict=True) → ok=True`）。
- `board_t13_roi.jpg` 400×300 RGB，19,463 B（真实 ROI，图像偏暗）。
- `board_smoke_validation.json` / `board_t13_upload_validation.json`：
  `frames_ok=1, frames_invalid=0`。

真实 T13 一次运行的 v1 关键字段：

```json
{
  "message_id": "k230-lp4-01:20250101_083735_450610:1",
  "result": {"status": "no_detection", "count": 0, "is_defect": false},
  "capture": {
    "trigger_id": 1,
    "trigger_timestamp": "2025-01-01T08:37:37+00:00",
    "capture_latency_ms": 10.0,
    "image_bytes": 19463,
    "clock_synced": false
  },
  "timing_ms": {"trigger_to_capture": 10.0, "inference": 20.0, "total": 1860.0}
}
```

## 5. 验收对照

| 要求 | 结果 | 证据 |
|---|---|---|
| JSON 增加 trigger_id/timestamp/capture_latency_ms | PASS | 板端 v1 JSON 三字段齐全 |
| 串口上传 | PASS（USB CDC stdout） | `T16_UPLOAD sent=true`，host 校验 ok |
| 重发 | PASS（离线） | 7 个 unittest 的重试/耗尽/短写用例 |
| 无触发不发送空结果 | PASS | timeout `sent=false reason=no_trigger`，日志仅 1 帧 |
| schema 兼容 | PASS | `pc_host` strict 校验，0 invalid |
| UART 引脚 | UNVERIFIED | 代码存在，未接线、未实测 |
| 真实光电触发 | UNVERIFIED | 传感器未接线；T13 GPIO 仅超时 |

## 6. 限制与下一步

1. `stdout` 走 USB CDC，不是 UART0/UART3 引脚；UART 需接 3.3V USB-TTL
   （TX/RX 交叉、共地）后另测。
2. 无 ACK：重发可能重复，PC 端必须按 `message_id` 去重。
3. 板端 RTC 为 2025-01-01，`clock_synced=false`；生产前先校时。
4. `no_detection` 是当前暗场景/无目标的结果，不是精度结论；不训练、不评估。
5. 真实光电触发、20 次遮挡、连续 FPS 仍是 T37/T42/T53 范围。

## 7. 变更文件

- `k230/kpu_pipeline/protocol_v1.py`（新增）
- `k230/kpu_pipeline/serial_upload.py`（新增）
- `k230/kpu_pipeline/t13_pipeline.py`（修改）
- `k230/kpu_pipeline/host/validate_t16_log.py`（新增）
- `k230/kpu_pipeline/tests/test_t16_protocol.py`（新增）
- `k230/kpu_pipeline/tests/t16_board_smoke.py`（新增）
- `k230/kpu_pipeline/README.md`、`k230/docs/runbook_kpu_pipeline.md`（T16 段）
- `k230/docs/evidence/t16/`（板端日志、v1 JSON、ROI JPEG、校验 JSON）

未 commit；未改其他域。