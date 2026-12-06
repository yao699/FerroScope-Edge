# T39 K230 采集分辨率与 ROI 基线（Attempt 2）

- 任务：t39 "K230 采集分辨率与 ROI 基线（800×480/720p/1080p）"
- Attempt：2，`2ddb8f65-de74-47f6-9135-f32600c87d28`
- 日期：2026-12-01
- 板卡：01Studio CanMV-K230-LP4-V3.0，板载 OV5647，COM16，CanMV v1.8-85-g80daa49
- 结论：**BLOCKED / PARTIAL — 800×480 真实通过；1280×720 与 1920×1080 在 `sensor.run()` 时板端 USB 掉线/复位，无帧；FOV/px-per-mm 无目标实测，UNVERIFIED。**
- 未 commit；只写 `k230/**`、`k230/docs/**`。

## 1. Preflight

- 任务板：t39 attempt 2；依赖 t4 已完成（camera PASS，LCD UNVERIFIED）。
- 已有成果：`k230/camera_lcd/` 已有 `app_common.py`、`fps_stats.py`、`cli_utils.py`、`resolution_logic.py`、`resolution_roi.py`、host 分析器和 12 个几何单测；未发现重复实现。
- 复用：复用 `app_common` 的 sensor/media 生命周期、`fps_stats` 的 ticks/percentile、`cli_utils` 参数解析；只补板端采集与保存路径。
- 范围：采集侧分辨率/FPS/JPEG/内存/FOV/ROI；不训练、不生成最终数据集、不接 LCD。

## 2. 真实命令与退出码

板端（COM16，`mpremote`/`serial_put`）：

```text
python k230\datasets\raw\_tools\serial_put.py COM16 k230\camera_lcd\resolution_roi.py /sdcard/camera_lcd/resolution_roi.py
PUT_OK /sdcard/camera_lcd/resolution_roi.py 8444 bytes

python -m mpremote connect COM16 exec "exec(open('/sdcard/run_t39.py').read())"   # 800x480, 30 frames
T39_START ... "modes": ["800x480"], "frames": 30 ...
T39_MODE {... "fps_30": 29.204, "image_bytes": 86697, "supported": true ...}
T39_RESULT {... "supported_modes": ["800x480"] ...}
DONE
exit 0
```

```text
# 1280x720, 5 frames
T39_START ... "modes": ["1280x720"] ...
find sensor ov5647_csi2, type 13, output 1920x1080@30
sensor(0), mode 0, buffer_num 4, buffer_size 0
serial.serialutil.SerialException: ClearCommError failed (PermissionError(13, '设备不识别此命令。', None, 22))
exit 1  → 板端复位；无 T39_MODE/summary
```

```text
# 1920x1080, 5 frames
T39_START ... "modes": ["1920x1080"] ...
sensor(0), mode 0, buffer_num 4, buffer_size 0
serial.serialutil.SerialException: ClearCommError failed (PermissionError(13, ...))
exit 1  → 同上；无帧
```

Host：

```text
python -m py_compile k230\camera_lcd\resolution_logic.py k230\camera_lcd\resolution_roi.py k230\camera_lcd\app_common.py k230\camera_lcd\host\analyze_resolution_roi.py k230\camera_lcd\tests\test_resolution_logic.py
PY_COMPILE_EXIT=0

python -m unittest discover -s k230\camera_lcd\tests -p "test_*.py" -v
Ran 22 tests ... OK
exit 0

python k230\camera_lcd\host\analyze_resolution_roi.py --summary k230\docs\evidence\resolution_roi\summary_800x480.json --roi 400x300 --out k230\docs\evidence\resolution_roi\analysis_800x480.md
WROTE ...\analysis_800x480.md
exit 0
```

## 3. 真实结果（800×480）

| 指标 | 值 | 备注 |
|---|---|---|
| 帧数 | 30 | 连续 `sensor.snapshot()` |
| 总耗时 | 993 ms | `ticks_ms` 差值 |
| FPS | **29.204** | `(frames-1)/elapsed` |
| frame p50 / p95 | 33 / 34 ms | 采集侧，不含 JPEG/推理 |
| snapshot_ms | 1 ms | 单帧快照 |
| save_ms | 100 ms | 停流后保存 copy JPEG |
| JPEG | **86,697 B** | q90，800×480 RGB565 |
| JPEG SHA-256 | `5ce7669902d989c88f2e0af67c683bed923c8e551dd05515d9cd80df40b351ba` | host 文件哈希 |
| mem_free before→after | 3,967,936 → 3,966,848 B | 约 3.97 MB 余量 |
| 曝光 | 30,004.83 µs | 范围 [33,008.09, 55.616] µs |
| 增益 | UNVERIFIED | `get_gain_db()` 返回 `not support get_gain_db now...` |
| 图像统计 | mean RGB [16.76, 25.98, 21.08], std [11.34, 9.45, 10.59] | 偏暗；未识别到直尺/棋盘格 |

1280×720 / 1920×1080：0 帧、0 字节、无 summary；板端在 `sensor.run()` 后 USB 掉线，主机 `ClearCommError`，随后 `mpremote reset` 恢复 REPL。不是 Python 异常，板端脚本无法捕获。

## 4. 保存路径问题（真实发现）

- 流中 `img.save()`：USB CDC 掉线，文件 0 字节。
- 停流后保存原 `img`：文件写完但全黑（缓冲失效）。
- 可行：`still = sensor.snapshot()` → `still_copy = still.copy()` → 30 帧测量 → `sensor.stop()`/`MediaManager.deinit()` → `still_copy.save()`。
- 本报告与 `resolution_roi.py` 使用该路径；`image_sha256` 由 `hashlib.sha256().digest()` + `ubinascii.hexlify` 计算（该固件 `hexdigest()` 不存在）。

## 5. FOV / 像素密度

当前场景没有已知尺寸目标，`target_mm`/`target_pixels`/`distance_mm` 均未记录，故：

- `px_per_mm`：**UNVERIFIED**
- `fov_mm` / `fov_deg`：**UNVERIFIED**

可确定的相对量（不依赖物理尺度）：

| ROI | 全图→320 | ROI→320 | 水平密度增益 |
|---|---|---|---|
| 400×300 | 0.40 | 0.80 | **2.0×** |
| 416 输入 | 0.52 | 1.04 | 2.0× |
| 512 输入 | 0.64 | 1.28 | 2.0× |

512 对 400 px 宽 ROI 是上采样，不增加真实细节；416 基本 1:1；320 为 0.8×。

## 6. 建议

- 默认采集 **800×480**：当前唯一稳定模式，29.2 FPS、86.7 KB/帧、约 3.97 MB 空闲，匹配 ST7701 800×480 与 T13 的 320 输入。
- ROI **中心 400×300**：相对全图缩到 320 约 2× 水平像素密度；视场缩小，需固定工位/夹具后确认。
- 模型输入 **320 优先**；若小缺陷召回不足再试 **416**；**512 不作为默认**（对 400 px ROI 是上采样）。
- 1280×720 / 1920×1080 当前 **不可用/UNVERIFIED**；在 5V/2A 外供、厂商确认驱动模式前不纳入配置。不得把 OV5647 标称 1080p 当作已通过。
- FOV/px-mm 必须先放直尺/棋盘格实测；没有目标数据前不写绝对 FOV、不推算缺陷毫米尺寸。

## 7. 验收矩阵

| 验收项 | 结果 | 证据 |
|---|---|---|
| 三种分辨率有真实数据 | **FAILED**（1/3；720p/1080p 板端复位） | `t39_1280x720_5f_FAIL.log`、`t39_1920x1080_5f_FAIL.log` |
| FOV/像素密度可复算 | **FAILED / UNVERIFIED**（无 target） | 无 `target_mm`；`analysis_800x480.md` |
| 明确推荐配置与限制 | **PARTIAL**（800×480/ROI/320；高分辨率阻塞） | 本文第 6 节 |
| 无法测的模式标 UNVERIFIED | **PASSED** | 第 3/5 节、证据 README |
| 只写 k230/**，不 commit | **PASSED** | `git status --short -- k230` 仅未跟踪 k230 目录 |

## 8. 剩余工作 / 解除阻塞

1. 使用 5V/2A 外供或带电源 USB Hub，重试 1280×720/1920×1080；一次只跑一个模式。
2. 镜头前放直尺/棋盘格（垂直光轴、占画面 30–70%、补光），记录 `target_mm`、`target_pixels`、`distance_mm`。
3. 用 host 分析器重算 FOV/px-mm，替换本文第 5 节与 `resolution_roi_baseline.md`。
4. 若 720p/1080p 仍复位，向 01Studio/CanMV 确认该固件的 `set_framesize` 支持矩阵与内存/供电要求；在此之前默认 800×480。

## 9. 交付物

- `k230/docs/resolution_roi_baseline.md`（本文档的完整基线）
- `k230/docs/evidence/resolution_roi/`：`summary_800x480.json`、`mode_800x480_30f.jpg`、`t39_800x480_30f.log`、两个失败日志、`analysis_800x480.md`、`README.md`
- `k230/camera_lcd/resolution_roi.py`、`resolution_logic.py`、`host/analyze_resolution_roi.py`
- `k230/camera_lcd/tests/test_resolution_logic.py`（12 测试）、`camera_check.py`、`t39_capture_once.py`、`run_t39.py`
- 未 commit；未改其他域。