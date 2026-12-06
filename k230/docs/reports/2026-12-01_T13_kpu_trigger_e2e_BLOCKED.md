# T13 K230 KPU 实机推理与光电触发输出 — BLOCKED

- 日期：2026-12-01
- 负责人：k230_agent
- Attempt：1，`361c345e-8163-4e75-9150-0b1423f45123`
- 状态：**BLOCKED: COM16 disappeared after camera/RGB conversion reset; no end-to-end T13 output**
- 结论：**未完成 T13 端到端验收；不声称 KPU 实机链路通过，不声称光电触发通过，不声称精度/FPS。**

## 0. Preflight

- 任务板：t13 依赖 t11、t4、t36；三项均已完成（t11 KPU 转换/板端 smoke、t4 摄像头/LCD 环境、t36 触发逻辑/离线测试）。
- 已有成果：`k230/model_convert/`（T11 kmodel）、`k230/camera_lcd/`（T39 分辨率基线）、`k230/trigger/`（T36 触发逻辑）；无重复 t13 实现。
- 文件范围：只写 `k230/kpu_pipeline/**`、`k230/docs/**`；未 commit；未改 algorithm/pc/esp32p4/hardware。
- 复用决定：不重写 YOLO 后处理，复用板端官方 `libs.YOLO.YOLO11` + `aidemo.yolov8_det_postprocess`；相机/触发复用 `camera_lcd` 与 `trigger` 的参数与逻辑。

## 1. 固定基线

| 项 | 值 | 来源 |
|---|---|---|
| 相机 | OV5647 CSI2/I2C4，`Sensor(id=2)` | T39 实测 |
| 采集 | 800×480 RGB565 | T39/D-014 |
| ROI | 居中 400×300 | Captain m03460 |
| 模型输入 | 320×320 | Captain m03460 |
| kmodel | `t08_yolo11n_320_uint8.kmodel`，3,079,728 B，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb` | T11 |
| 类别顺序 | scratch, dent, crack, stain | `dataset/labelimg/classes.txt` |
| 触发 | GPIO52 / falling / 10 ms debounce / 20 ms release | T36（真实传感器未接线） |

## 2. 已确认的板端事实

- COM16 曾在线：`USB 串行设备 (COM16)`，`mpremote connect list` 为 `1209:abd1`。
- 板端 `/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel` 存在，`os.stat` = **3,079,728 B**。
- 板端 `/sdcard/libs/YOLO.py` 69,878 B、`AIBase.py` 8,657 B、`AI2D.py` 11,714 B、`Utils.py` 9,706 B 存在。
- 官方 API 已核对：
  - `libs.YOLO.YOLO11(task_type="detect", mode="image", ...)` 加载 kmodel；`config_preprocess()` 用 AI2D；`preprocess(chw)` / `inference(tensors)` / `postprocess(results)` 可分步计时；后处理为 `aidemo.yolov8_det_postprocess`。
  - `AIBase.run(input_np)` 接收 CHW uint8；`Ai2d` 支持 `crop/pad/resize/build`，`letterbox_pad_param` 为左上填充。
  - 相机 `img` 支持 `copy/compress/crop/save/to_rgb888/to_numpy_ref`；`crop(200,90,400,300)` 在该固件返回的仍是 800×480，不能用它裁 ROI。

## 3. 实际执行的探测与结果

| 命令/脚本 | 结果 | 结论 |
|---|---|---|
| `mpremote connect COM16 exec "print('ALIVE')"` | `ALIVE` | REPL 正常 |
| `probe_image.py` | `IMG 800 480`；`crop(...)` 返回 `800 480` | `image.crop` 不产生 ROI；不能依赖 |
| `probe_numpy_roi.py` | `HWC (480,800,3)`；`ROI (300,400,3)`；随后 USB 复位，`ClearCommError` | 在相机缓冲仍占用时做 ROI 切片/转置触发复位 |
| `probe_pipeline.py`（v1） | `CAPTURED 800 480`；`to_rgb888()` 后 USB 复位 | 全帧 RGB888 转换撞内存/带宽 |
| `probe_pipeline.py`（v2，stop 后转换） | `RGB 800 480`；随后 `ClearCommError` | stop/deinit 后仍不能安全做整帧 RGB888 |
| `probe_convert_after_stop.py` | 上传前 COM16 已消失，未能执行 | 板卡掉线 |

关键错误原文：

```text
serial.serialutil.SerialException: ClearCommError failed
(PermissionError(13, '设备不识别此命令。', None, 22))
```

之后 `Get-CimInstance Win32_SerialPort` 只剩 Bluetooth COM3/4/8/9/10/14 与 CH34x COM12/13/15，`1209:abd1` 不再出现；多次等待未恢复。Captain 已确认主机侧 COM16 确实消失，并非日志误判。

## 4. 根因判断

- T39 已证明：800×480 RGB565 可稳定 29.175 FPS；高分辨率 RGB565 的第二份 frame copy/compress 会复位。
- 本次在 800×480 RGB565 相机缓冲（4 个 buffer）之上再分配整帧 RGB888（约 1.15 MB）并做 ROI/CHW 拷贝，超过 MicroPython 可用堆（约 4.1 MB）与媒体缓冲上限；表现是 USB CDC 复位，不是 Python 异常。
- 因此 **不能**用“Python 层 `to_rgb888()` + ROI 切片”做 T13 前处理；Captain 已确认同一判断。

## 5. 未完成项（全部 UNVERIFIED）

| 验收项 | 状态 | 说明 |
|---|---|---|
| 相机取帧→AI2D→KPU→NMS→结构化输出 端到端 | **FAILED/UNVERIFIED** | 无一次完整成功；板卡掉线 |
| 逐段计时（capture/preprocess/infer/postprocess） | **UNVERIFIED** | 无完整链路；T11 的 18.8 ms 只是单次前向，不是端到端 |
| 光电触发驱动单次采集 | **UNVERIFIED** | t36 逻辑已就绪，真实传感器未接线；未做 GPIO 实机触发 |
| 更低曝光+补光组合 | **UNVERIFIED** | 未执行；T39 曝光 30,004.83 µs 仅供参考 |
| 检测结果 JSON/图片 | **UNVERIFIED** | 未生成 T13 结果 |
| 精度 | **未评估** | 无真实缺陷样件，禁止用空场景/合成图代替 |

## 6. 板子恢复后的最小复现步骤（建议）

1. 重新插 K230 Type-C **OTG/CDC** 口，确认 `Get-CimInstance Win32_SerialPort` 出现 `USB 串行设备 (COMxx)`，`mpremote connect list` 有 `1209:abd1`。
2. 不再做整帧 `to_rgb888()`；优先走 **sensor chn1 RGB888 400×300**：
   - chn0：800×480 RGB565（保留全幅/保存）；
   - chn1：`set_framesize(width=400,height=300,chn=CAM_CHN_ID_1)`、`set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)`；
   - `roi = sensor.snapshot(chn=CAM_CHN_ID_1)`，直接 HWC→CHW；
   - 若 chn1 不支持，改用 **AI2D crop + resize**：输入 800×480 RGB565/RGB888 由 AI2D 硬件裁剪 400×300→320×320，禁止 Python 整帧转换。
3. 先只测「AI2D + KPU + NMS」分段，确认不复位；再合相机。
4. 触发用 `--software-trigger` 注入一次事件，真实 GPIO 触发单独标 UNVERIFIED。
5. 全程 `gc.collect()`，每段记录 `gc.mem_free()`，不开 Display。

## 7. 证据与产物

- 板端探测脚本：`k230/kpu_pipeline/tests/probe_image.py`、`probe_crop.py`、`probe_numpy_roi.py`、`probe_pipeline.py`、`probe_convert_after_stop.py`。
- 官方库参考副本：`k230/kpu_pipeline/_ref/{YOLO.py,AIBase.py,AI2D.py,Utils.py}`（仅参考，不修改）。
- 本报告：`k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e_BLOCKED.md`。
- 未生成 T13 结果 JSON/图片；未 commit。

## 8. 状态声明

**BLOCKED: COM16 disappeared after camera/RGB conversion reset; no end-to-end T13 output.**

不写 `PASS`、不写 `VERIFIED`、不写 `HARDWARE_TESTED`。T11 的 KPU 单次前向与 T39 的相机采集是上游证据，不能替代 T13 端到端结论。