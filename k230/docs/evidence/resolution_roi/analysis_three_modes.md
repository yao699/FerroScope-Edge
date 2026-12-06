# T39 K230 采集分辨率与 ROI 基线

由 `k230/camera_lcd/host/analyze_resolution_roi.py` 生成；数据来源为板端 `resolution_roi.py` 的 summary。

- Board: `01Studio CanMV-K230-LP4-V3.0`
- Sensor expected: `OV5647 (onboard, CSI2/I2C4; verified 2026-11-26: find sensor ov5647_csi2, Sensor(id=2))`
- CanMV/固件: `CanMV MicroPython v1.0 image (SDK v1.6, nncase v2.8.3); board observed running v1.8-85 on 2026-11-26`
- 采集帧数/模式: 30
- 目标物理宽度: UNVERIFIED
- 目标平面距离: UNVERIFIED
- ROI: 400x300 (centered)
- 模型输入宽度候选: 320, 416, 512

## 1. 采集时序、JPEG 与内存

| mode | supported | fps_30 | snapshot_ms | save_ms | JPEG bytes | mem_free before→after |
|---|---|---|---|---|---|---|
| 800x480 | yes | 29.18 | 1 | 90 | 36314 | 3966560 → 3965408 |
| 1280x720 | yes | 29.20 | 0 | 71 | 35066 | 3966496 → 3965248 |
| 1920x1080 | yes | 29.23 | 1 | 134 | 64134 | 3966592 → 3965440 |

## 2. FOV / 像素密度

**UNVERIFIED**：未提供可用的 `--target-pixels`（或模式不支持），因此没有 FOV / px-per-mm。不得用猜测值代替。

## 3. 全图 resize vs ROI crop（模型输入）

有效像素密度 = px/mm × 模型输入宽度 / 源宽度；ROI 裁切后源宽度变为 ROI 宽度，因此密度增益为 `image_width / roi_width`。

## 4. 建议

**UNVERIFIED / 数据不足**：no mode meets measured FPS and pixel-density floor

限制：本报告只测采集侧；镜头畸变、景深、对焦、光照、缺陷尺寸分布未测。FOV 依赖目标平面距离；未给距离时角度 FOV 为 UNVERIFIED。

