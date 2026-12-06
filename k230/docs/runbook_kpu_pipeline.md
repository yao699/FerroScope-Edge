# Runbook — T13 K230 KPU 端到端（相机 + 触发 + 推理）

状态：软件触发端到端已在真实 K230 上通过；真实光电触发未接线，硬件触发 UNVERIFIED。
适用：01Studio CanMV-K230-LP4-V3.0 / CanMV v1.8-85 / COM16 / OV5647。

## 0. 安全与前置

- 只接 K230 USB Type-C 数据线（OTG/CDC）和 5V/2A 电源；不接 P4。
- 光电传感器**不得直接接 24V 到 GPIO52**；按 `docs/runbook_trigger.md` 的
  隔离/光耦/钳位方案，正式接线需 Lead + 用户批准。
- 本 runbook 只用 GPIO52 做只读/超时检查；不声称真实光电触发通过。
- 不 commit；只写 `k230/**`。

## 1. 检查板卡与模型

```powershell
Get-CimInstance Win32_SerialPort | Select-Object DeviceID,Name
python -m mpremote connect list
python -m mpremote connect COM16 exec "import os; print(os.stat('/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel')[6])"
```

期望：COM16 为 `1209:abd1`；kmodel 为 **3,079,728 B**。

## 2. 部署脚本

```powershell
python k230\datasets\raw\_tools\serial_put.py COM16 k230\trigger\trigger_logic.py /sdcard/kpu_pipeline/trigger_logic.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\trigger\board_pin.py /sdcard/kpu_pipeline/board_pin.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\t13_pipeline.py /sdcard/kpu_pipeline/t13_pipeline.py
python -m mpremote connect COM16 exec "import os; print([os.stat(p)[6] for p in ['/sdcard/kpu_pipeline/trigger_logic.py','/sdcard/kpu_pipeline/board_pin.py','/sdcard/kpu_pipeline/t13_pipeline.py']])"
```

`serial_put.py` 可能在成功后仍报 `size mismatch`（回读为空），以 `os.stat` 为准。

## 3. 软件触发（可复现验收路径）

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read())"
```

期望：

```text
T13_RESULT ok rc 0
T13_JSON /sdcard/kpu_pipeline/runs/t13_....json
T13_TIMES {... 'inference': 19/20, 'load': ~740, 'stop': ~996 ...}
T13_DET [...]
T13_DONE
```

- 这次运行会生成 JSON + ROI JPEG；把文件复制回 host：

```powershell
python -m mpremote connect COM16 fs cp :/sdcard/kpu_pipeline/runs/<name>.json k230\kpu_pipeline\<name>.json
python -m mpremote connect COM16 fs cp :/sdcard/kpu_pipeline/runs/<name>_roi.jpg k230\kpu_pipeline\<name>_roi.jpg
```

## 4. GPIO 模式（真实传感器未接时只应超时）

```powershell
python -m mpremote connect COM16 exec "g={'__name__':'t13mod'}; exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read(),g); g['run'](['--trigger','gpio','--timeout-s','1'])"
```

期望（未接线、GPIO52 上拉）：

```text
T13_RESULT timeout rc 2
T13_ERROR no trigger event within 1.000 s
```

这不是失败：它证明 GPIO 轮询、去抖和超时路径工作；真实遮挡需接传感器后另测。

## 5. 结果校验

```powershell
python k230\kpu_pipeline\tests\verify_t13.py
```

期望 `T13_ASSERT_OK`；校验 4 个 JSON、JPEG 400×300、SHA 一致、输出
`[1,8,2100]`、框在 ROI 内、GPIO 超时 JSON。

## 6. 已知故障与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `RuntimeError: sensor(0) chn(1) pixel format not set before run` | chn1 未设格式 | 先 `set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)` |
| `OSError: current format not support save function!` | 对 `to_rgb888()` 对象 save | 保存 RGB565 copy，CHW 用 RGB888 |
| `ClearCommError ... PermissionError(13)` / COM16 消失 | 相机/保存/内存导致板复位 | `python -m mpremote connect COM16 reset`，重试；记录复现步骤 |
| `AssertionError: invaild chn id 720` | `set_framesize` 位置参数 | 用 `width=`,`height=`,`chn=` |
| JSON 时间 2025-01-01 | 板 RTC 未校时 | 记录为相对时间，不影响推理 |
| 检测框很多、分数集中在 0.25 | 暗场景/无目标/阈值边界 | 不据此评精度；需要样件与真值 |

## 7. 结果解释边界

- **PASS**：真实板端相机 → ROI → RGB888 → AI2D/KPU → NMS → JSON 全链路跑通；
  ROI JPEG 可打开；分段计时齐全；GPIO 超时路径可复现。
- **UNVERIFIED**：真实光电传感器触发、连续/实时 FPS、精度、低曝光抗拖影、
  LCD（未接）。
- 单次冷启动约 1.86 s；其中 `sensor.stop()` 约 1.0 s、模型加载约 0.74 s；
  KPU 前向 19–20 ms。不得把 20 ms 写成端到端时延。

## 8. T16 — v1 JSON 与串口上传

部署 v1 两个模块（`t13_pipeline.py` 同样需要更新）：

```powershell
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\protocol_v1.py /sdcard/kpu_pipeline/protocol_v1.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\serial_upload.py /sdcard/kpu_pipeline/serial_upload.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\t13_pipeline.py /sdcard/kpu_pipeline/t13_pipeline.py
```

软件触发并上传到 USB CDC：

```powershell
python -m mpremote connect COM16 exec "g={'__name__':'t13mod'}; exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read(),g); g['run'](['--trigger','software_bench','--upload','--transport','stdout','--retries','0'])"
```

期望：`T16_STATUS`、一行 `k230.detection.v1` JSON、`T16_UPLOAD {"sent":true,...}`。
无触发（GPIO 超时）时不应出现 JSON 行，`T16_UPLOAD` 为
`{"sent":false,"reason":"no_trigger","attempts":0}`。

PC 侧解析/校验：

```powershell
python k230\kpu_pipeline\host\validate_t16_log.py --file k230\docs\evidence\t16\board_t13_upload.log
```

边界：`stdout` 已实测；UART 引脚未接线、未测；无 ACK，重发只覆盖写失败，
消费端按 `message_id` 去重；板端 RTC 未校时，`clock_synced=false`。

T54 修复后的约束（部署时必须同时更新 `protocol_v1.py` / `serial_upload.py` /
`t13_pipeline.py`）：

- 短写重试只补发未写 suffix，串口流中只允许一行完整 JSON；
- `ok/no_detection` 缺 `trigger_id`、`trigger_timestamp`、`capture_latency_ms`、
  `image_sha256`、`image_bytes`、`roi` 任一字段时，v1 降级为 `error`
  （`K230_CAMERA_FAIL`），`Uploader` 不发送；
- `message_id` 对超长 device/run 使用 24 字符预算 + 64-bit 摘要，保留
  trigger_id 后缀；`device_id=64/run_id=48` 时 trigger 1/2 不碰撞；
- `capture_latency_ms` 语义为“触发→`snapshot()` 返回”；旧 T16 的 10 ms
  是“触发→采集开始”，不能与新值混用；
- 本轮只做离线回归，未重新上板；UART/真实光电触发仍 UNVERIFIED。