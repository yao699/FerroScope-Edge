# T39 分辨率/ROI 证据目录

本目录只放**板端真实**产物；没有执行的模式保持缺失并标 `UNVERIFIED`，不放仿真图、推算图或伪造样张。

## 实际产物（2026-12-01，COM16 / CanMV v1.8-85）

### Attempt 3（三模式均有真实数据）

| 文件 | 来源 | 说明 |
|---|---|---|
| `summary_800x480.json` | `/sdcard/resolution_roi/summary_800x480.json` | 800×480 RGB565；29.175 FPS；`simulated=false` |
| `summary_1280x720.json` | `/sdcard/resolution_roi/summary_1280x720.json` | 1280×720 grayscale；29.204 FPS；`simulated=false` |
| `summary_1920x1080.json` | `/sdcard/resolution_roi/summary_1920x1080.json` | 1920×1080 grayscale；29.234 FPS；`simulated=false` |
| `summary_three_modes.json` | 上述三份合并 | 供 host 分析器一次算三模式 |
| `mode_800x480_30f_attempt3.jpg` | `/sdcard/resolution_roi/800p/mode_800x480.jpg` | 800×480 RGB565，36,314 B，SHA-256 `c900843a715fec9ca3af8d5c8ce862a2a6a44445ea33b739d05bca6702e8189f` |
| `mode_1280x720_30f_gray.jpg` | `/sdcard/resolution_roi/720p/mode_1280x720.jpg` | 1280×720 灰度，35,066 B，SHA-256 `465e367cca57f9eec6295e735aad822e11f44d633413fa5f4c00ceaa04c542a5` |
| `mode_1920x1080_30f_gray.jpg` | `/sdcard/resolution_roi/1080p/mode_1920x1080.jpg` | 1920×1080 灰度，64,134 B，SHA-256 `4f5cc9a718838239a2e7262fbf65d816b7d53ab6c45775804271b4685e43fde9` |
| `t39_800x480_30f_attempt3.log` | `mpremote exec` 原始输出 | 含 `T39_START/T39_MODE/T39_RESULT/DONE` |
| `t39_1280x720_30f_gray_attempt3.log` | 同上 | 灰度方案成功 |
| `t39_1920x1080_30f_gray_attempt3.log` | 同上 | 灰度方案成功 |
| `t39_1280x720_compress_attempt3.log` | 同上 | RGB565 高分辨率失败探针：copy/compress 时 USB 复位 |
| `analysis_three_modes.md` | `host/analyze_resolution_roi.py` | 无 target 参数，FOV/px-mm 明确 `UNVERIFIED` |

### Attempt 2（历史，不再作为当前结论）

| 文件 | 说明 |
|---|---|
| `summary_800x480_attempt2.json` 或旧 `summary_800x480.json` 覆盖前 | 800×480 RGB565 29.204 FPS、86,697 B；旧数据保留在报告/日志中 |
| `mode_800x480_30f.jpg` | 旧 800×480 样张，86,697 B，SHA `5ce76699…`；与新 36,314 B 文件不同，注意区分 |
| `t39_800x480_30f.log` | 旧 800×480 日志 |
| `t39_1280x720_5f_FAIL.log` / `t39_1920x1080_5f_FAIL.log` | 旧 RGB565 高分辨率在 `sensor.run()` 后复位；0 帧 |
| `analysis_800x480.md` | 旧分析，无 target，FOV UNVERIFIED |

> 文件名带 `attempt3`/`gray` 的才是当前三模式数据；旧 `mode_800x480_30f.jpg` 不要和新
> `mode_800x480_30f_attempt3.jpg` 混用。

## 关键读数（Attempt 3）

| mode | pixformat | FPS | JPEG B | snapshot/save ms | mem_free before→after |
|---|---|---|---|---|---|
| 800×480 | RGB565 | 29.175 | 36,314 | 1 / 90 | 3,966,560→3,965,408 |
| 1280×720 | gray | 29.204 | 35,066 | 0 / 71 | 3,966,496→3,965,248 |
| 1920×1080 | gray | 29.234 | 64,134 | 1 / 134 | 3,966,592→3,965,440 |

- 三者均 30 帧，frame p50 33 ms/p95 34 ms，曝光 30,004.83 µs（范围 33,008.09–55.616），
  增益 `UNVERIFIED`（`get_gain_db()` 不支持）。
- RGB565 720p/1080p 失败：`snapshot` 后 `copy/compress` 触发 USB 复位；不是 Python 异常，
  脚本无法板端捕获，需主机记录并复位重试。
- 目标尺度：当前画面未识别到直尺/棋盘格，`target_mm`/`target_pixels`/`distance_mm` 均未
  记录，故 FOV/px-per-mm `UNVERIFIED`。

## 采集时必须同时记录

- 板卡/固件/摄像头：`CanMV ...`、`find sensor ov5647_csi2`、`Sensor(id=2)`；
- 串口：COM 号、115200 8N1、USB 口/线材、是否 5V/2A 外供；
- 目标：`target_mm`、每个模式的 `target_pixels`、`distance_mm`、光照、是否垂直/对焦；
- 失败模式：黑屏/超时/`MemoryError`/不支持的分辨率，原样保留，不删。

`summary.json` 中的 `simulated` 必须为 `false`；若为 `true`，只能作为离线管线证据，不能复制进本目录冒充板端数据。