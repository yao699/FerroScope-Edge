# T39 K230 采集分辨率与 ROI 基线

> 状态：**三种分辨率均有真实板端数据（800×480 RGB565；1280×720 / 1920×1080 grayscale）；
> FOV / 绝对 px-per-mm 仍 `UNVERIFIED`，因为当前场景没有已知尺寸的直尺/棋盘格目标。**
>
> 数据：2026-12-01，01Studio CanMV-K230-LP4-V3.0 + 板载 OV5647，COM16，CanMV v1.8-85-g80daa49。
> 本文只写实际执行的命令和结果；仿真、推算、镜头标称值不冒充实测。
> 证据目录：`k230/docs/evidence/resolution_roi/`；未 commit；只写 `k230/**`。

## 1. Preflight

- 任务板：t39 attempt 3，依赖 t4；只写 `k230/**`，不 commit、不训练、不生成最终数据集。
- 已有成果：`k230/camera_lcd/` 已有 `app_common.py`、`fps_stats.py`、`cli_utils.py`、`resolution_logic.py`、`resolution_roi.py`、host 分析器和 22 个 host 单测；未发现重复实现。
- 复用决定：复用 `app_common` 的 sensor/media 生命周期、`fps_stats` 的 ticks/percentile、`cli_utils` 参数解析；新增 `resolution_roi.py --pixformat gray` 解决高分辨率内存问题。不引入第三方库。
- 范围：只测采集侧（分辨率、FPS、JPEG、内存、FOV/px-per-mm、ROI 密度），不训练、不做模型精度结论。

## 2. 硬件与软件基线

| 项 | 值 | 证据/状态 |
|---|---|---|
| 板卡 | 01Studio CanMV-K230-LP4-V3.0 | 用户确认；T02 基线 |
| 摄像头 | 板载 OV5647，CSI2/I2C4 | `find sensor ov5647_csi2, type 13, output 1920x1080@30`；`Sensor(id=2)` |
| 运行固件 | CanMV v1.8-85-g80daa49 (MicroPython e00a144) | 板端 REPL 实测 |
| 串口 | USB CDC，COM16 | 115200 8N1 |
| 供电 | 仅 USB Type-C | 高分辨率 RGB565 的 `.copy()`/`.compress()` 会复位；见 §4 |
| LCD | 未接 FFC | 本任务不需要 LCD |

## 3. 测量原理

### 3.1 物理尺度

在镜头前放直尺/棋盘格，目标平面**垂直光轴**、对焦清晰，记录：

- `target_mm`：基准物实际宽度；
- `target_pixels`：该基准在某一分辨率原图中的像素跨度；
- `distance_mm`：镜头前端到目标平面的距离。

```text
px_per_mm = target_pixels / target_mm
fov_mm    = image_width_px / px_per_mm
fov_deg   = 2 * atan(fov_mm / (2 * distance_mm))
```

没有 `target_pixels` 或 `target_mm` 时，FOV/px-per-mm 一律 `UNVERIFIED`，不用镜头标称值代替。

### 3.2 全图 resize 与 ROI crop

模型输入宽度记为 `S`（320/416/512）：

```text
full_px_per_mm = px_per_mm * S / image_width
roi_px_per_mm  = px_per_mm * S / roi_width
roi_gain       = image_width / roi_width
```

本基线固定 ROI 为 **400×300（居中）**；在 800×480 上 `roi_gain = 800/400 = 2.0`。

## 4. 关键实现发现（真实板端）

1. **`set_framesize` 的参数是关键字**：`sensor.set_framesize(width=w, height=h, chn=CAM_CHN_ID_0)`。
   位置参数 `set_framesize(1280, 720)` 会把 `720` 当成 `chn`，报
   `AssertionError: invaild chn id 720, should < 2`。已在 `probe_mode.py` 修正。
2. **高分辨率 RGB565 的内存瓶颈**：1280×720 / 1920×1080 的 `snapshot()` 可以成功，但
   `image.copy()` / `image.compress()` 会触发板端复位/USB 掉线（约 1.8–2.1 MB 的第二份
   frame 分配）。默认 `buffer_num 4` 仍出现在日志中；`set_framebuffers`/`set_framerate`
   在该固件上 `NotImplementedError`。
3. **grayscale 可行**：1280×720 / 1920×1080 改为 `Sensor.GRAYSCALE` 后，`snapshot → copy →
   stop → save` 完整通过；800×480 仍用 RGB565。高分辨率数据是灰度，颜色/白平衡不参与
   FOV/px-mm；若后续需要彩色高分辨率，必须先解决内存/厂商驱动支持。
4. **保存时机**：流中 `img.save()` 会让 USB CDC 掉线、文件 0 字节；停流后保存原 `img`
   会全黑。必须 `snapshot → copy → stop/deinit → copy.save()`。
5. **`Sensor(id=2, buffer_num=1)` 可构造**，但日志仍显示 `buffer_num 4`；不能据此声称
   已把 buffer 降到 1。

## 5. 执行记录

| 模式 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 800×480 RGB565，30 帧 | COM16，`run_t39.py` | PASS；29.175 FPS；JPEG 36,314 B | `t39_800x480_30f_attempt3.log`、`mode_800x480_30f_attempt3.jpg` |
| 1280×720 grayscale，30 帧 | COM16，`run_t39.py --pixformat gray` | PASS；29.204 FPS；JPEG 35,066 B | `t39_1280x720_30f_gray_attempt3.log`、`mode_1280x720_30f_gray.jpg` |
| 1920×1080 grayscale，30 帧 | COM16，`run_t39.py --pixformat gray` | PASS；29.234 FPS；JPEG 64,134 B | `t39_1920x1080_30f_gray_attempt3.log`、`mode_1920x1080_30f_gray.jpg` |
| RGB565 720p/1080p 对照 | `probe_mode3.py`/`probe_mode2.py` | FAIL；`copy`/`compress` 时 USB 复位，无文件 | `t39_1280x720_compress_attempt3.log` 等 |

## 6. 结果

### 6.1 时序/JPEG/内存（真实）

| mode | pixformat | supported | fps_30 | snapshot_ms | save_ms | JPEG bytes | mem_free before→after |
|---|---|---|---|---|---|---|---|
| 800×480 | RGB565 | yes | **29.175** | 1 | 90 | **36,314** | 3,966,560 → 3,965,408 |
| 1280×720 | gray | yes | **29.204** | 0 | 71 | **35,066** | 3,966,496 → 3,965,248 |
| 1920×1080 | gray | yes | **29.234** | 1 | 134 | **64,134** | 3,966,592 → 3,965,440 |

- 30 帧总耗时均约 992–994 ms；frame p50 **33 ms**、p95 **34 ms**。
- 曝光均 **30,004.83 µs**，范围 `[33,008.09, 55.616] µs`；增益 `UNVERIFIED`
  （`get_gain_db()` 在 CanMV v1.8-85 返回 `not support get_gain_db now...`）。
- JPEG SHA-256：
  - 800×480：`c900843a715fec9ca3af8d5c8ce862a2a6a44445ea33b739d05bca6702e8189f`
  - 1280×720：`465e367cca57f9eec6295e735aad822e11f44d633413fa5f4c00ceaa04c542a5`
  - 1920×1080：`4f5cc9a718838239a2e7262fbf65d816b7d53ab6c45775804271b4685e43fde9`
- 图像偏暗：800 灰度均值 1.74、720 均值 10.14、1080 均值 9.71（max 24/49/49）。
  未识别到直尺/棋盘格；不能据此测 FOV。
- 曝光已到约 30 ms（上限 33 ms），未加补光；正式标定需固定光源。

### 6.2 FOV / 像素密度

**UNVERIFIED**：当前场景没有已知尺寸目标，未量到 `target_pixels`/`target_mm`，因此没有
`px_per_mm`、`fov_mm`、`fov_deg`。不得用 OV5647 镜头标称 FOV 代替。

可确定的相对量（不依赖物理尺度）：

| ROI | 全图→320 | ROI→320 | 水平密度增益 |
|---|---|---|---|
| 400×300 | 320/800 = 0.40 | 320/400 = 0.80 | **2.0×** |
| 416 输入 | 416/800 = 0.52 | 416/400 = 1.04 | 2.0× |
| 512 输入 | 512/800 = 0.64 | 512/400 = 1.28 | 2.0× |

512 对 400 px 宽 ROI 是上采样，不增加真实细节；416 基本 1:1；320 为 0.8×。

### 6.3 建议

- **默认采集：800×480 RGB565**。它是唯一彩色、稳定、29.2 FPS、JPEG 约 36 KB、内存余量
  约 3.97 MB 的模式，和 ST7701 LCD 800×480 及 T13 的 320 输入一致。
- **ROI：画面中心 400×300**。相对全图缩到 320，水平像素密度约 2×；需在固定工位/夹具后
  确认视场是否覆盖缺陷区域。
- **模型输入：优先 320**（速度/内存最稳）；若训练侧确认小缺陷召回不足，再用 **416**
  （对 400 px ROI 约 1:1）；**512 不作为默认**（对 400 px ROI 是上采样）。
- **1280×720 / 1920×1080：仅灰度可用**，30 帧采集 29.2 FPS；彩色 RGB565 在 copy/compress
  时复位。高分辨率目前适合做 FOV/像素密度标定，不建议作为 T13 默认彩色输入。
- **FOV/px-mm：UNVERIFIED**。需要直尺/棋盘格 + 已知距离；没有目标数据前不写绝对 FOV，
  也不据此推算缺陷毫米尺寸。

## 7. 复现步骤

1. K230 Type-C 接 OTG/CDC，最好 5V/2A 外供；确认 COM 口。
2. 镜头前放直尺/棋盘格，垂直光轴、占画面 30–70%、补光/对焦；记录 `target_mm`、
   `distance_mm`、光照。
3. 上传 `config.py`、`fps_stats.py`、`cli_utils.py`、`app_common.py`、`resolution_logic.py`、
   `resolution_roi.py` 到 `/sdcard/camera_lcd/`（`serial_put.py`；`mpremote fs cp` 对大文件
   不可靠）。
4. 分模式运行，避免内存碎片：
   - 800×480：`--pixformat rgb565`
   - 1280×720 / 1920×1080：`--pixformat gray`
5. 合并 summary 并用 host 分析器：

```bash
python k230/camera_lcd/host/analyze_resolution_roi.py \
  --summary k230/docs/evidence/resolution_roi/summary_three_modes.json \
  --target-mm <实测mm> \
  --target-pixels "800x480=<px>,1280x720=<px>,1920x1080=<px>" \
  --distance-mm <实测mm> \
  --roi 400x300 \
  --out k230/docs/evidence/resolution_roi/analysis_three_modes.md
```

## 8. 风险与限制

- 800×480 可能是 sensor 缩放/裁剪模式，FOV 与 1080p 不同；以目标实测为准。
- `snapshot` 计时含驱动/内存拷贝；30 帧 FPS 是采集侧上限，不含 JPEG 编码/写卡/推理。
- 高分辨率灰度数据不含颜色；不能用于颜色缺陷判断。
- 图像偏暗；曝光已到约 30 ms（范围上限 33 ms），未加补光。缺陷检测需固定光源后再标定。
- 固定 400×300 ROI 在三种分辨率下覆盖不同物理范围；跨分辨率比较需按物理 ROI 缩放。
- RGB565 高分辨率失败是板端复位，不是 Python 异常；脚本无法在板端捕获，必须主机侧记录
  并复位重试。

## 9. 交付物

- `k230/camera_lcd/resolution_logic.py`（纯逻辑，host 单测）
- `k230/camera_lcd/resolution_roi.py`（板端采集，支持 `--pixformat gray`）
- `k230/camera_lcd/host/analyze_resolution_roi.py`（host 分析/报告）
- `k230/camera_lcd/tests/test_resolution_logic.py`
- `k230/camera_lcd/tests/camera_check.py`、`t39_capture_once.py`、`probe_mode.py`、`probe_mode2.py`、`probe_mode3.py`、`probe_mode4.py`、`run_t39.py`
- `k230/docs/evidence/resolution_roi/`：三模式 JPEG、summary、串口日志、失败日志、分析
- 本文件