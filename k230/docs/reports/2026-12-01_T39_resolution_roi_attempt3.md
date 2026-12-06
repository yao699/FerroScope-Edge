# T39 K230 采集分辨率与 ROI 基线（Attempt 3）

- 任务：t39 "K230 采集分辨率与 ROI 基线（800×480/720p/1080p）"
- Attempt：3，`0659da6c-32a1-4ecd-8506-1d6c36422027`
- 日期：2026-12-01
- 板卡：01Studio CanMV-K230-LP4-V3.0，板载 OV5647，COM16，CanMV v1.8-85-g80daa49
- 结论：**三种分辨率均有真实板端 30 帧数据（800×480 RGB565；1280×720 / 1920×1080
  grayscale）；FOV/px-per-mm 因无已知尺寸目标仍 `UNVERIFIED`；按任务验收不能标
  completed，收口为 `BLOCKED`（仅 FOV 项），不是三种模式都失败。**
- 未 commit；只写 `k230/**`、`k230/docs/**`；未接 LCD、未训练、未生成最终数据集。

## 1. Preflight

- 任务板：t39 attempt 3；依赖 t4（camera PASS，LCD UNVERIFIED）。
- 已有成果：`k230/camera_lcd/` 的 `app_common.py`、`fps_stats.py`、`cli_utils.py`、
  `resolution_logic.py`、`resolution_roi.py`、host 分析器和 22 个 host 单测；没有重复实现。
- 复用：复用 `app_common` 的 sensor/media 生命周期、`fps_stats` 的 ticks/percentile、
  `cli_utils` 参数解析；新增 `--pixformat gray` 解决高分辨率内存问题。
- 范围：采集侧分辨率/FPS/JPEG/内存/FOV/ROI；不训练、不接 LCD、不生成最终数据集。

## 2. 真实命令与退出码

板端（COM16；`mpremote` + `serial_put`）：

```text
python k230\datasets\raw\_tools\serial_put.py COM16 k230\camera_lcd\resolution_roi.py /sdcard/camera_lcd/resolution_roi.py
PUT_OK /sdcard/camera_lcd/resolution_roi.py 8444 bytes

# 800×480 RGB565，30 帧（run_t39.py 当前配置）
python -m mpremote connect COM16 exec "exec(open('/sdcard/run_t39.py').read())"
T39_START ... "modes": ["800x480"], "frames": 30 ...
T39_MODE {... "fps_30": 29.175, "image_bytes": 36314, "pixformat": "rgb565", "supported": true ...}
T39_RESULT {... "supported_modes": ["800x480"] ...}
DONE
exit 0

# 1280×720 grayscale，30 帧（run_t39.py 改为 720p/gray 后执行）
T39_START ... "modes": ["1280x720"], "frames": 30 ...
T39_MODE {... "fps_30": 29.204, "image_bytes": 35066, "pixformat": "gray", "supported": true ...}
exit 0

# 1920×1080 grayscale，30 帧（run_t39.py 改为 1080p/gray 后执行）
T39_START ... "modes": ["1920x1080"], "frames": 30 ...
T39_MODE {... "fps_30": 29.234, "image_bytes": 64134, "pixformat": "gray", "supported": true ...}
exit 0
```

RGB565 高分辨率对照（失败，保留原样）：

```text
# 1280×720 / 1920×1080，pixformat=rgb565
find sensor ov5647_csi2, type 13, output 1920x1080@30
sensor(0), mode 0, buffer_num 4, buffer_size 0
serial.serialutil.SerialException: ClearCommError failed
  (PermissionError(13, '设备不识别此命令。', None, 22))
→ 板端 USB 复位；无 T39_MODE/summary/JPEG
```

Host 验证：

```text
python -m py_compile k230\camera_lcd\resolution_logic.py k230\camera_lcd\resolution_roi.py `
  k230\camera_lcd\app_common.py k230\camera_lcd\host\analyze_resolution_roi.py `
  k230\camera_lcd\tests\test_resolution_logic.py
PY_COMPILE_EXIT=0

python -m unittest discover -s k230\camera_lcd\tests -p "test_*.py" -v
Ran 22 tests ... OK
exit 0

python k230\camera_lcd\host\analyze_resolution_roi.py `
  --summary k230\docs\evidence\resolution_roi\summary_three_modes.json `
  --roi 400x300 --out k230\docs\evidence\resolution_roi\analysis_three_modes.md
WROTE ...\analysis_three_modes.md
exit 0
```

## 3. 真实结果

| mode | pixformat | supported | fps_30 | snapshot_ms | save_ms | JPEG bytes | mem_free before→after |
|---|---|---|---|---|---|---|---|
| 800×480 | RGB565 | yes | **29.175** | 1 | 90 | **36,314** | 3,966,560 → 3,965,408 |
| 1280×720 | gray | yes | **29.204** | 0 | 71 | **35,066** | 3,966,496 → 3,965,248 |
| 1920×1080 | gray | yes | **29.234** | 1 | 134 | **64,134** | 3,966,592 → 3,965,440 |

- 三者均 30 帧；elapsed 992–994 ms；frame p50 33 ms、p95 34 ms。
- 曝光均 30,004.83 µs，范围 `[33,008.09, 55.616]` µs；增益 `UNVERIFIED`
  （`get_gain_db()` 返回 `not support get_gain_db now...`）。
- JPEG SHA-256：
  - 800×480：`c900843a715fec9ca3af8d5c8ce862a2a6a44445ea33b739d05bca6702e8189f`
  - 1280×720：`465e367cca57f9eec6295e735aad822e11f44d633413fa5f4c00ceaa04c542a5`
  - 1920×1080：`4f5cc9a718838239a2e7262fbf65d816b7d53ab6c45775804271b4685e43fde9`
- 图像偏暗：800 灰度均值 1.74、720 均值 10.14、1080 均值 9.71；ASCII 预览无直尺/
  棋盘格。曝光已到约 30 ms（范围上限 33 ms），未加补光；不能据此测 FOV。

## 4. 关键实现发现

1. **`set_framesize` 参数必须是关键字**：`width=w, height=h, chn=CAM_CHN_ID_0`。
   位置参数 `set_framesize(1280, 720)` 会把 `720` 当 `chn`，报
   `AssertionError: invaild chn id 720, should < 2`。
2. **RGB565 高分辨率内存瓶颈**：`snapshot()` 成功，但 `image.copy()`/`compress()` 触发
   板端 USB 复位（第二份约 1.8–2.1 MB frame 分配）；不是 Python 异常，板端脚本无法捕获。
   `set_framebuffers`/`set_framerate` 在该固件 `NotImplementedError`；`Sensor(id=2,
   buffer_num=1)` 可构造，但日志仍 `buffer_num 4`。
3. **grayscale 方案可行**：1280×720/1920×1080 用 `Sensor.GRAYSCALE`，`snapshot → copy →
   stop → save` 全部通过。高分辨率数据没有颜色；彩色高分辨率仍需解决内存/驱动。
4. **保存时机**：流中 `img.save()` 会让 USB CDC 掉线、文件 0 字节；停流后保存原 `img`
   会全黑。必须 `snapshot → copy → stop/deinit → copy.save()`。
5. **`hexdigest()` 不存在**：该固件 `hashlib.sha256()` 只有 `.digest()`；用
   `ubinascii.hexlify()` 转十六进制。

## 5. FOV / 像素密度

当前场景没有已知尺寸目标，`target_mm`/`target_pixels`/`distance_mm` 均未记录，故：

- `px_per_mm`：**UNVERIFIED**
- `fov_mm` / `fov_deg`：**UNVERIFIED**

可确定的相对量（不依赖物理尺度，ROI 400×300）：

| ROI | 全图→320 | ROI→320 | 水平密度增益 |
|---|---|---|---|
| 400×300 | 320/800 = 0.40 | 320/400 = 0.80 | **2.0×** |
| 416 输入 | 416/800 = 0.52 | 416/400 = 1.04 | 2.0× |
| 512 输入 | 512/800 = 0.64 | 512/400 = 1.28 | 2.0× |

512 对 400 px 宽 ROI 是上采样，不增加真实细节；416 基本 1:1；320 为 0.8×。

## 6. 建议

- **默认采集：800×480 RGB565**。唯一彩色、稳定、29.2 FPS、JPEG 约 36 KB、内存余量
  约 3.97 MB 的模式，匹配 ST7701 800×480 与 T13 的 320 输入。
- **ROI：画面中心 400×300**。相对全图缩到 320 约 2× 水平像素密度；需在固定工位/夹具后
  确认视场覆盖缺陷区域。
- **模型输入：320 优先**；小缺陷召回不足再 **416**（对 400 px ROI 约 1:1）；
  **512 不作默认**（对 400 px ROI 上采样）。
- **1280×720 / 1920×1080：仅灰度可用**，30 帧 29.2 FPS；彩色 RGB565 高分辨率会复位。
  高分辨率适合 FOV/像素密度标定，不建议作为 T13 默认彩色输入。
- **FOV/px-mm：UNVERIFIED**；需直尺/棋盘格 + 已知距离，不能写镜头标称值。

## 7. 验收矩阵

| 验收项 | 结果 | 证据 |
|---|---|---|
| 三种分辨率有真实数据 | **PASSED**（3/3，30 帧；720p/1080p 为 grayscale） | 三份 `summary_*.json`、三张 `mode_*_attempt3/gray.jpg`、三份日志 |
| FOV/像素密度可复算 | **FAILED / UNVERIFIED**（无 target；仅相对密度） | 无 `target_mm`/`target_pixels`；`analysis_three_modes.md` |
| 明确推荐配置与限制 | **PASSED**（800×480/ROI 400×300/320 优先；高分辨率仅灰度） | 本文 §6 |
| 无法测试的模式标 UNVERIFIED | **PASSED**（FOV、gain 明确 UNVERIFIED） | §3、§5 |
| 只写 k230/**，不 commit | **PASSED** | 仅 k230 目录未跟踪；未 commit |

## 8. 剩余工作 / 解除 FOV 阻塞

1. 镜头前放直尺/棋盘格（垂直光轴、占画面 30–70%、补光/对焦），记录 `target_mm`、
   每个模式的 `target_pixels`、`distance_mm`。
2. 用 `host/analyze_resolution_roi.py` 重算 FOV/px-mm，替换 `resolution_roi_baseline.md`
   §6.2 与本文 §5。
3. 若需要彩色 720p/1080p：先解决 RGB565 第二份 frame 的内存/驱动限制；当前只有灰度通过。
4. 上电/固定光源后再确认曝光/增益；本报告的 gain 未验证。

## 9. 交付物

- `k230/docs/resolution_roi_baseline.md`（含三模式数据、灰度方案、FOV 未验证）
- `k230/docs/reports/2026-12-01_T39_resolution_roi_attempt3.md`（本文）
- `k230/docs/evidence/resolution_roi/`：三模式 summary/JPEG/日志、合并 summary、分析、失败日志、README
- `k230/camera_lcd/resolution_roi.py`（`--pixformat gray`）、`resolution_logic.py`、
  `host/analyze_resolution_roi.py`、`tests/test_resolution_logic.py`
- `k230/camera_lcd/tests/`：`camera_check.py`、`t39_capture_once.py`、`probe_mode*.py`、`run_t39.py`
- 未 commit；未改其他域。