# T13 — K230 相机 → ROI → YOLO11(uint8) → NMS → JSON

状态：**IMPLEMENTED / 真实板端软件触发端到端 PASS / 真实光电触发 UNVERIFIED / 精度未评估**（不是 VERIFIED）。
T16 附加：v1 协议 + USB CDC 上传已实测；UART 引脚未测。
日期：2026-12-01；板卡：01Studio CanMV-K230-LP4-V3.0；COM16；CanMV v1.8-85-g80daa49。

## 1. 目标与边界

在 K230 上完成一次真实采集与推理：

```text
OV5647 chn1 400x300 → RGB565 → RGB888 → CHW uint8 [3,300,400]
→ AI2D letterbox/resize 320x320 → KPU uint8 kmodel
→ YOLO11 decode/NMS → 结构化 JSON（类别/分数/框）
```

- 使用 T11 uint8 kmodel：`/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel`
  （3,079,728 B，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb`）。
- 不使用 LCD；不训练；不修改 `algorithm/**`；不 commit。
- 触发源：
  - `software_bench`：内部产生一次 50 ms 有效脉冲，走与 GPIO 相同的 `DebouncedTrigger` 路径；**不是光电传感器证据**。
  - `gpio`：GPIO52 / 下降沿 / 10 ms 去抖 / 20 ms 释放；真实光电传感器未接线，只验证了超时路径。
- 精度未评估：当前场景无金属样件、无真值；输出中的框不能当作精度结论。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `t13_pipeline.py` | 板端主流程；命令行参数、分段计时、JSON/JPEG 输出 |
| `tests/probe_chn1.py` | 验证 chn0 800×480 + chn1 400×300 配置 |
| `tests/probe_chn1_pipeline.py` | 预处理/KPU/NMS 最小链路 |
| `tests/verify_t13.py` | host 侧校验 4 次运行 + GPIO 超时 JSON/JPEG/SHA |
| `_ref/{YOLO,AIBase,AI2D,Utils}.py` | 从板端复制的官方库只读参考，便于审计 |

## 3. 部署

板端目录：

```text
/sdcard/kpu_pipeline/{t13_pipeline.py,trigger_logic.py,board_pin.py}
/sdcard/camera_lcd/{fps_stats.py,config.py,...}   # fps_stats.timestamp_text 使用
/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel
```

`mpremote fs cp local :/sdcard/...` 对大文件会报
`unexpected read during raw paste: b''`；使用：

```powershell
python k230\datasets\raw\_tools\serial_put.py COM16 k230\trigger\trigger_logic.py /sdcard/kpu_pipeline/trigger_logic.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\trigger\board_pin.py /sdcard/kpu_pipeline/board_pin.py
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\t13_pipeline.py /sdcard/kpu_pipeline/t13_pipeline.py
```

`serial_put.py` 可能在写成功后仍因回读空串报 `size mismatch`；以板端
`os.stat(path)[6]` 为准。

## 4. 运行

软件触发（当前可复现方式）：

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read())"
```

GPIO 模式（真实传感器未接时只应看到 timeout）：

```powershell
python -m mpremote connect COM16 exec "g={'__name__':'t13mod'}; exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read(),g); g['run'](['--trigger','gpio','--timeout-s','1'])"
```

参数：`--trigger software_bench|gpio`、`--pin 52`、`--edge falling`、
`--debounce-ms 10`、`--release-ms 20`、`--timeout-s 5`、`--conf 0.25`、
`--nms 0.45`、`--max-boxes 50`、`--out-dir /sdcard/kpu_pipeline/runs`。

## 5. 真实结果（4 次）

| run | total ms | infer ms | load ms | 检测数 | 备注 |
|---|---:|---:|---:|---:|---|
| 1 | 1856 | 20 | 742 | 4 | 软件触发 |
| 2 | 1853 | 19 | 737 | 2 | 软件触发 |
| 3 | 1867 | 19 | 743 | 3 | 软件触发 |
| 4 | 1864 | 20 | 743 | 10 | 增加 stop/deinit 计时 |

run4 细分：`trigger_to_capture=10`、`snapshot=0`、`convert=3`、`save=51`、
`chw=10`、`preprocess=1`、`inference=20`、`postprocess=1`、`stop=996`、`deinit=0`。
冷启动单次约 **1.86 s**，主要耗时是 `sensor.stop()` 约 **1.0 s** 和
`YOLO11` 加载约 **0.74 s**；KPU 前向 19–20 ms。**不能把 20 ms 当端到端 FPS。**

输出 shape `[1,8,2100]`，dtype `102`（float32），输入 `[3,300,400]`。
ROI JPEG 400×300、约 26 KB；`image_sha256` 与 JSON 一致。
检测分数 0.2522–0.5034，全部为 crack/dent/stain；无真值，不评估精度。

## 6. 关键实现细节

- chn1 必须先 `set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)` 再 `run()`；
  否则 `RuntimeError: sensor(0) chn(1) pixel format not set before run`。
- `set_framesize` 必须用 `width=`/`height=`/`chn=` 关键字；位置参数会把
  720 当成 chn。
- chn1 实际为 RGB565；`to_rgb888()` 后得到 3 通道，但该 RGB888 对象的
  `save()` 报 `OSError: current format not support save function!`。保存用
  原 RGB565 copy（`roi565.save`），CHW 从 RGB888 对象生成。
- 800×480 整帧 `to_rgb888()` 会触发 USB CDC 复位，已禁用；只使用
  chn1 400×300。
- 相机必须先 `sensor.run()` 再 `snapshot()`；`MediaManager.init()` 单独
  不够。
- 模型在 `sensor.stop()` 之后加载，避免相机缓冲与模型同时达到峰值；
  `free_before ~3.89 MB`、`free_after_load ~3.85 MB`、`free_end ~3.88 MB`
  （相机缓冲不完全计入 `gc.mem_free()`）。
- 板端 RTC 未校准，JSON 的 `trigger_timestamp` 显示 2025-01-01，仅作
  相对标记；`run_id` 同样来自 RTC。生产使用前应先校时。

## 7. 证据

`k230/docs/evidence/t13/`：

- `t13_run{1..4}.json` + `t13_run{1..4}_roi.jpg`
- `t13_gpio_timeout.json`
- 校验：`python k230\kpu_pipeline\tests\verify_t13.py` → `T13_ASSERT_OK`

## 8. 限制与下一步

1. 真实光电传感器未接线：GPIO 模式仅验证超时，不能写“实机触发 PASS”。
2. 精度未评估：无金属样件/真值；输出框不作精度结论。
3. 单次冷启动 1.86 s，`sensor.stop()` 1.0 s；若要连续/实时，需要：
   - 保持相机流、模型常驻，只在触发时取帧；
   - 或改为事件回调/AI2D 直接处理 chn1，避免 stop/deinit；
   - 重新做内存与稳定性测试。
4. 曝光仍为 T39 的 30,004.83 µs，运动件有拖影风险；未做低曝光+补光试验。
5. 下一步（另立任务）：真实传感器接线与 20 次遮挡、连续 FPS、精度评估。

## 9. T53 稳态尝试（BLOCKED）

`steady_state.py` 已实现“模型常驻 + 相机持续 run + 触发只 snapshot”的
测量路径（`model_loads=1`，不调用 `sensor.stop()`），但板端在当前 USB
供电下无法让相机流与 KPU/AI2D/图像转换同时工作：

- 相机先 run、再 import/load 模型 → 复位；
- 模型先 load、再启动相机 → `s.run()` 复位；
- 偶尔能 snapshot，随后在 copy/convert/CHW/reshape 复位；
- 单 chn0 400×300 也在 `TRANSPOSED` 后复位。

9 个板端探针日志在 `k230/docs/evidence/t53/`，`t53_runs.jsonl` 为 0 B；
没有 30 次 run、5 分钟内存曲线或低曝光样张。报告：
`k230/docs/reports/2026-12-02_T53_steady_state_throughput.md`。

静态校验：`python k230\kpu_pipeline\tests\verify_t53.py` →
`T53_STATIC_OK`，随后因无 `t53_summary.json` 以 `T53_BLOCKED` exit 2。
建议先换外部 5 V/2 A 供电/带电源 USB hub，并用官方 YOLO 例程对照。

## 10. T16 — v1 协议输出与串口上传

`protocol_v1.py` 把 T13 的扁平 JSON 映射为 `k230.detection.v1`，补齐
`trigger_id`、`trigger_timestamp`、`capture_latency_ms`，并由
`serial_upload.py` 按行上传。`t13_pipeline.py --upload` 在完成一次
T13 采集后写 `_v1.json`、打印 `T16_V1`，并发送一帧。

```powershell
# 软件触发 + 上传到 USB CDC stdout
python -m mpremote connect COM16 exec "g={'__name__':'t13mod'}; exec(open('/sdcard/kpu_pipeline/t13_pipeline.py').read(),g); g['run'](['--trigger','software_bench','--upload','--transport','stdout','--retries','0'])"
```

- `stdout` 是 USB CDC 串口，不是 UART 引脚；`--transport uart` 仅代码路径，
  未接线、未实测，不得写 UART PASS。
- 无 ACK；`--retries` 只覆盖短写/写异常，消费端按 `message_id` 去重。
- timeout/error 不发送：`is_uploadable()` 只允许 `ok` 与 `no_detection`，
  并且 `trigger_id`、`trigger_timestamp`、`capture_latency_ms`、`image_sha256`、
  `image_bytes`、`roi` 必须全部通过重校验；不是只查 `trigger_id`。
- PC 侧校验：`python k230\kpu_pipeline\host\validate_t16_log.py --file <log>`，
  调用 `pc_host.protocol.k230_detection.validate_message(strict=True)`。

真实板端证据：`k230/docs/evidence/t16/board_t13_upload.log`（T13 →
`no_detection`，1182 B，`sent=true`）、`board_smoke.log`（合成 `ok` 帧，
987 B；不是精度数据）、两份 `*_validation.json`（frames_ok=1，invalid=0）。

### 10.1 T54 修复（T17 F-01~F-04）

- **F-01 短写**：`serial_upload.Uploader.send` 记录 `offset`，重试只发送未写
  suffix；最终串口流恰好一行完整 JSON。`test_partial_then_complete_writes_exactly_one_line`
  用 `validate_lines` 断言 1 valid / 0 invalid。
- **F-02 缺字段**：`build_v1` 对 `ok/no_detection` 校验 `trigger_id`、
  `trigger_timestamp`、`capture_latency_ms`、`image_sha256`、`image_bytes`、`roi`；
  缺失/非法降级为 `error` + `K230_CAMERA_FAIL`，`is_uploadable()` 与
  `Uploader.send()` 发送前都会重校验，不发送空/残缺帧。
- **F-03 长 ID**：`message_id` 的 device/run 各 24 字符预算；超长时追加 64-bit
  SHA-256 摘要，保留 trigger_id 后缀，长度 ≤80，避免 trigger 1/2 碰撞。
  这是“可读前缀 + 摘要”的唯一性边界，消费端仍应按 message_id 去重。
- **F-04 采集延迟**：`capture_latency_ms` 在 `snapshot()` 返回后立即取
  （触发→快照完成），不包含后续转换/停止/保存时间；`timing_ms.trigger_to_capture`
  同值。旧 T16 板端 10 ms 的语义是“触发→采集阶段结束（含转换/停止）”，
  T54 之后的新运行采用“触发→快照完成”语义，两者不可直接比较。