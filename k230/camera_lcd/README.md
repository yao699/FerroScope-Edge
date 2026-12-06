# K230 摄像头采集与 LCD 实时预览（T04）

**状态（2026-11-26）：camera PASS；LCD UNVERIFIED (no FFC)。**
CanMV IDE 经 USB CDC 实机运行 `ide_probe_camera.py`，OV5647 在 CSI2 被识别，
800×480 RGB565 单帧抓取成功（`ok=True`，`sensor_id=2`）。LCD 未接 FFC，因此本目录
**没有** LCD 连续预览、10 张实机样张或实机 FPS/曝光数据。预览/抓图脚本与 PC 校验器
已用 stub media 在 CPython 上跑通；LCD 接好后必须按
[`docs/runbook_camera_lcd.md`](../docs/runbook_camera_lcd.md) 执行并回填。

## 1. 目录与文件

```text
k230/camera_lcd/
├── config.py              # 板卡/分辨率/曝光/路径默认值，全部可用命令行覆盖
├── app_common.py          # 传感器、Display、MediaManager、存储、哈希封装
├── fps_stats.py           # 纯 Python 帧率/帧间隔统计（板端与 PC 共用）
├── cli_utils.py           # 轻量 --key value / --no-flag 解析
├── preview_lcd.py         # LCD 连续预览（默认 300 s），写 CSV + JSON
├── capture_samples.py     # 预览中抓取 N 张 JPEG（默认 10），写 manifest
├── probe_camera.py        # 摄像头单帧探测（不初始化 LCD）
├── ide_probe_camera.py    # CanMV IDE 单文件探测（2026-11-26 实机 PASS 用）
├── resolution_logic.py    # T39 纯几何/ROI 计算（板端与 PC 共用）
├── resolution_roi.py      # T39 三分辨率采集：FPS/JPEG/内存/静态图
├── host/
│   ├── verify_samples.py  # PC 端 Pillow 校验：可打开/尺寸/字节/SHA256/数量
│   ├── analyze_resolution_roi.py # T39 FOV/px-mm/ROI 分析报告
│   ├── canmv_serial_log.py# PC 端串口日志：加时间戳落盘
│   ├── fetch_firmware.ps1 # 下载并校验固定版本 CanMV 镜像
│   └── probe_host.ps1     # 采集主机环境证据（无板时也运行）
├── tests/
│   ├── test_t04_logic.py  # 10 个纯逻辑单测
│   ├── test_resolution_logic.py # T39 12 个几何/ROI 单测
│   └── offline_sim/       # stub media + 合成 JPEG 的离线端到端仿真
├── samples/               # 实机样张落点（当前为空，禁止放模拟图）
└── logs/                  # 实机日志落点（当前为空）
```

## 2. 固定版本与工具链

| 项 | 选择 | 依据 |
|---|---|---|
| 固件 | 仓库镜像 **v1.0**（SDK v1.6，nncase v2.8.3）；板卡实测运行 **v1.8-85** | GitHub `kendryte/k230_canmv` 正式 release；2026-11-26 探测自报 v1.8-85，二者不是同一版本 |
| 镜像 | `k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img`（1,157,644,800 B） | SHA-256 `93E9DB53…F1F974C0`；未证明已烧录 |
| 烧录 | K230BurningTool v2.2.8，目标 **SDCARD** | 板子从 MicroSD 启动；本轮未执行烧录 |
| 开发接口 | CanMV IDE（本次实机使用）/ VS Code + CanMV 扩展 | 2026-11-26 经 USB CDC 运行单文件脚本成功 |
| 串口 | 115200 8N1（CDC 记录口径）；CH342K COM15/COM13 另列 | CDC 口号从略；CH342K 映射仍未确认 |

下载与校验（Windows PowerShell 5.1）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File host/fetch_firmware.ps1 -CheckOnly
powershell -NoProfile -ExecutionPolicy Bypass -File host/fetch_firmware.ps1
```

第二条命令会下载到 `%TEMP%\k230_firmware`、打印 `SHA256=`（压缩包）与
`IMAGE_SHA256=`（解压镜像）。仓库不提交 240 MB 镜像。2026-11-26 已在
`E:\k230_tools\` 得到完整 `.img`，SHA-256 为
`93E9DB530DF7B1BEA05A7F2244349F12CF320C54F85F5D8AF70C17B0F1F974C0`；
压缩包哈希未计算，保持 `UNVERIFIED`。该镜像**未被证明已烧录**，板卡当前运行 v1.8-85。

> 免 Docker 的“直接本机编译”只用于定制固件，见 `docs/env_report.md` 第 5 节；
> T04 不需要重编固件。

## 3. 板端运行

### 3.1 摄像头单帧探测（LCD 未接也可跑）

CanMV IDE 打开单文件 `ide_probe_camera.py` 直接运行；它不 import 项目模块、不初始化
LCD，适合先确认摄像头链路：

```python
# CanMV IDE 运行当前文件；期望看到
# find sensor ov5647_csi2, type 13, output 1920x1080@30
# T04_CAMERA_PROBE {... 'sensor_id': 2, 'ok': True ... 'image_width': 800 ...}
```

2026-11-26 实机输出已存
[`docs/evidence/t04_camera_probe_20261126.txt`](../docs/evidence/t04_camera_probe_20261126.txt)：
OV5647 CSI2、`sensor_id=2`、800×480 RGB565、`ok=True`。**这只证明单帧摄像头链路，
不证明 LCD、持续预览、10 张样张或 FPS。**

板端完整脚本需要把 `camera_lcd/` 复制到 SD 卡根目录（或 IDE 能访问的路径），
使板端路径为 `/sdcard/camera_lcd/`，然后执行：

```python
python /sdcard/camera_lcd/preview_lcd.py
python /sdcard/camera_lcd/preview_lcd.py --preview-seconds 300
python /sdcard/camera_lcd/capture_samples.py --count 10 --interval 2
```

`preview_lcd.py` 默认就是 300 s（验收要求的 ≥ 5 分钟）。运行期间 LCD 上显示
`PREVIEW 00:01:23/00:05:00 FPS 29.8`；串口每 10 s 打印一行
`T04_PREVIEW_PROGRESS {...}`，结束时打印 `T04_PREVIEW_RESULT {...}`。

抓图脚本先预热 2 s，再按 `--interval` 逐张保存，保存前后 LCD 预览不中断；结束时
LCD 显示 `DONE 10/10`，并打印 `T04_CAPTURE_RESULT {...}`。

### 常用命令行参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--camera-id` | 2 | `Sensor(id=2)`；板载 OV5647 走 CSI2，已实机确认；不是 0 |
| `--width` / `--height` | 800 / 480 | 必须与 ST7701 面板模式一致 |
| `--no-display` | 显示开启 | 无 LCD 时只采集/统计，便于排查 |
| `--no-overlay` | 叠加开启 | 关闭 FPS/进度文字，减少绘制开销 |
| `--to-ide` | False | 开启会把帧回传 IDE，内存/帧率开销明显 |
| `--manual-exposure-us` | 自动曝光 | 手动曝光值（微秒）；必须在 `sensor.run()` 前设置 |
| `--manual-gain-db` | 自动增益 | 仅与手动曝光一起生效 |
| `--preview-seconds` | 300 | 预览时长（秒） |
| `--count` / `--interval` | 10 / 2.0 | 样张数量 / 间隔（秒） |
| `--warmup-seconds` | 2.0 | 抓图前预热 |
| `--quality` | 95 | JPEG 质量 |
| `--sample-dir` / `--log-dir` | `/sdcard/camera_lcd/{samples,logs}` | 输出目录 |

也支持 `--count=30` 与 `--no-display` 形式；`--help` 打印全部默认值。

## 4. 输出格式

### 4.1 预览

- `logs/preview_<stamp>.csv`：每秒一行
  `elapsed_s,frames,fps_1s,exposure_us,gain_db,frame_ms`
- `logs/preview_<stamp>_summary.json`：`board_metadata` + `FpsStats.summary()` +
  `requested_seconds/completed/exposure_range/free_space_mb`

`completed` 的条件是实际时长 ≥ 请求时长 × 0.95 且帧数 > 1；5 分钟验收要求
`completed=true` 且 `elapsed_s ≥ 285`。

### 4.2 样张

- `samples/k230_sample_01_<YYYYmmdd_HHMMSS>.jpg` … 默认 10 张
- `samples/manifest.jsonl`：每张一行，字段
  `index,file,width,height,bytes,sha256,exposure_us,gain_db,quality,timestamp,elapsed_s,fps_avg,save_ms`
- `samples/manifest.csv`：同样字段的 CSV，供 PC 校验器读取
- `logs/capture_<stamp>.csv` + `_summary.json`：整次抓图的逐秒 FPS 与汇总

FPS 用 `time.ticks_ms()` 在**端到端循环**里测：`snapshot → 叠加 → show_image → 记账`，
不是传感器标称帧率。`frame_ms_p50/p95` 是相邻记账点间隔；`fps_avg = (帧数-1)/时长`。
JPEG 保存耗时单独记在 `save_ms`，不混入预览 FPS。

## 5. PC 端校验与日志

把 `/sdcard/camera_lcd/samples` 与 `/sdcard/camera_lcd/logs` 复制到 PC 后：

```powershell
python host/verify_samples.py --dir samples --expect 10 --report samples/verify_report.json
python host/canmv_serial_log.py --list
python host/canmv_serial_log.py --port COM7 --duration 360 --out logs/canmv_serial.log
```

校验器逐张检查：文件存在且是裸文件名（拒绝路径穿越）、字节数、SHA256、Pillow 能
打开且为 JPEG、尺寸与 manifest 一致、数量与重复项；全通过打印
`RESULT: PASS (10/10 ...)` 并返回 0。

## 6. 离线验证（无板也能复现）

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
python tests/offline_sim/run_sim.py
```

`offline_sim/run_sim.py` 注入 `tests/offline_sim/stubs/media/*`，用 Pillow 合成
800×480 JPEG，跑 1.3 s 预览 + 3 张抓图，再调用 `verify_samples.py`；全部通过时打印
`SIM_RESULT {"passed": true, ...}`。**这是 stub + 合成图，不是实机证据**，产物在
`tests/offline_sim/_out/`（已 gitignore）。

## 7. 与硬件基线的一致性

T04 只使用板载资源，不涉及外部 GPIO：

- 摄像头：板载 OV5647（CSI2/I2C4）；2026-11-26 实机识别为 `ov5647_csi2`，脚本用 `Sensor(id=2)`；无需外接 FFC，不热插拔板载摄像头。
- LCD：J1 31P MIPI-DSI，官方 3.5" 800×480 ST7701S；**未接 FFC**，方向/针序以实物丝印为准，显示项保持 `UNVERIFIED`。
- 供电/数据：官方 USB-C，5V/1A+；CanMV IDE 经 USB CDC 实机连接成功；板载 CH342K（COM15/COM13）映射未确认，不接外部 5V。
- 启动：MicroSD；烧录目标 SDCARD，不写 eMMC；本轮未执行烧录。

LCD FFC 针序、面板型号、电源余量仍未核对；接线前必须按
`docs/runbook_camera_lcd.md` 的实物核对表确认；本目录脚本不替代该核对。

## 8. 已知限制

- LCD 未接：`preview_lcd.py`/`capture_samples.py` 的 LCD 路径尚未实机执行；摄像头单帧已 PASS，但持续采集/FPS/曝光仍未验证。
- 板卡运行 v1.8-85，仓库镜像是 v1.0；摄像头证据归属 v1.8-85。固定 v1.0 需重烧复跑。
- `sensor.exposure()` / `get_exposure_time_range()` 在部分固件/传感器组合上可能返回
  `None` 或抛异常，脚本会记录 `null` 而不是伪造数值。
- `Display.show_image()` 要求图像不超过屏幕；本工程固定 800×480，若换 2.4" 640×480
  屏需同步改 `--width/--height`，否则会拒绝显示。
- `--to-ide` 在大分辨率下会掉帧/闪烁，验收默认关闭。
- 无 RTC 时板端时间可能从 2000-01-01 起算，文件名仍唯一（含 ticks 毫秒后缀），
  但 `timestamp` 字段不能当作真实墙钟；以 PC 串口日志时间为准。
- `PROJECT_PLAN.md` 写 30 张样张，本任务合同写 10 张；默认 10，验收需要 30 时用
  `--count 30`，不要改默认值。

## 9. T39 分辨率 / ROI 基线

`resolution_roi.py` 在 800×480、1280×720、1920×1080 上逐个模式抓 1 张静态 JPEG，
记录 `snapshot_ms`/`save_ms`/JPEG 字节、30 帧采集 FPS、帧时间 p50/p95、`gc.mem_free`
前后；不支持的模式输出 `supported=false` 并继续，不编造数据。它只测采集侧，不接 LCD。

```python
import resolution_roi
resolution_roi.main(["--modes", "800x480,1280x720,1920x1080",
                     "--frames", "30",
                     "--pixformat", "rgb565",   # 720p/1080p 用 gray
                     "--out-dir", "/sdcard/resolution_roi"])
```

板端输出 `T39_START/T39_MODE/T39_RESULT/DONE`、`summary.json`、`metrics.csv` 和
三张 `mode_<w>x<h>.jpg`。物理 FOV/px-per-mm 必须由 host 用已知目标（直尺/棋盘格）
计算，不能用镜头标称值代替：

```powershell
python host/analyze_resolution_roi.py --summary <summary.json> `
  --target-mm 100 --target-pixels "800x480=<px>,1280x720=<px>,1920x1080=<px>" `
  --distance-mm 300 --roi 400x300 --out ../docs/resolution_roi_baseline.md
```

当前状态（2026-12-01，COM16 / CanMV v1.8-85）：三种分辨率均有真实 30 帧数据——
800×480 RGB565 29.175 FPS / 36,314 B；1280×720 grayscale 29.204 FPS / 35,066 B；
1920×1080 grayscale 29.234 FPS / 64,134 B；曝光均 30.0 ms，gain UNVERIFIED。
**RGB565 的 720p/1080p 在 `image.copy()/compress()` 时板端 USB 复位**，所以高分辨率
只能用 grayscale；`set_framesize` 必须用 `width=/height=/chn=` 关键字（位置参数会把
720 当 chn）。保存 JPEG 必须 `snapshot → copy → stop/deinit → copy.save()`：流中保存
会让 USB CDC 掉线，停流后保存原 `img` 会得到全黑图。FOV/px-per-mm 因无直尺/棋盘格
目标未测，保持 `UNVERIFIED`。详见
[`docs/resolution_roi_baseline.md`](../docs/resolution_roi_baseline.md) 与
`docs/evidence/resolution_roi/`。