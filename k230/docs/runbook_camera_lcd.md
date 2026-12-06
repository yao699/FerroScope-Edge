# K230 摄像头/LCD 实机执行手册（T04 验收用）

> 状态：**摄像头链路已实机 PASS；LCD 未接 FFC，待执行**。2026-11-26 CanMV IDE
> 经 USB CDC 运行 `ide_probe_camera.py`，OV5647 CSI2 / 800×480 RGB565 / `ok=True`。
> 本手册的 LCD 5 分钟预览、10 张样张、实机 FPS/曝光仍未执行，是板卡接好 LCD 后的
> 唯一操作入口，不是已完成的测试记录。硬件型号/针序仍按 T02 为 `UNVERIFIED`；
> 未完成第 1 节核对前**不得上电接 LCD**。

## 0. 目的与产出

在 01Studio CanMV-K230-LP4-V3.0 上完成：

1. LCD 连续预览 **≥ 5 分钟**，记录端到端 FPS、分辨率、曝光/增益；
2. 保存 **10 张**实机 JPEG（`PROJECT_PLAN.md` 的 30 张口径用 `--count 30` 另跑一次）；
3. 产出可复核的串口日志、CSV、summary JSON、manifest 与 PC 校验报告；
4. 回填 `k230/docs/reports/2026-11-24_T04_k230_env_camera_lcd.md` 与
   `k230/docs/env_report.md` 的实机表格；当前结论是 **camera PASS / LCD UNVERIFIED**，
   不得把未执行的 LCD/样张项写成通过，也不得把 stub 仿真产物当实机证据。

时间盒：硬件核对 15 min + 烧录/启动 20 min + 预览 6 min + 抓图 1 min + 校验 10 min，
约 1 小时；不含首次下载镜像的时间。

## 1. 上电前实物核对（T02 遗留项，必须逐项打勾）

| # | 检查 | 通过标准 | 结果 |
|---|---|---|---|
| 1 | 板卡型号 | 丝印 01Studio CanMV-K230-LP4-V3.0，K230 + 1 GB LPDDR4 | ☐ |
| 2 | 板载摄像头 | OV5647 板载（CSI2/I2C4，用户原理图确认）；无需外接 FFC，不热插拔板载摄像头 | ☐ |
| 3 | LCD FFC | J1 31P MIPI-DSI；3.5" 800×480 ST7701S（或 2.4" 640×480），针序/方向按官方丝印；是否已接由用户确认 | ☐ |
| 4 | 供电 | 官方 USB-C，5V/1A+；不接外部 5V，不反接 | ☐ |
| 5 | 启动介质 | MicroSD（≥ 8 GB，Class 10 起），卡内无重要数据 | ☐ |
| 6 | 防静电 | 断电操作 LCD FFC；不要带电插拔 LCD 排线/板载摄像头 | ☐ |

任一项不通过：停止，拍照记录，向 Lead 报告；不要“先试试看”。

## 2. 烧录 CanMV 固件

仓库固定镜像：CanMV MicroPython **v1.0**（SDK v1.6 / nncase v2.8.3），
`k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz`，240,399,459 B。
完整 `.img` 已在 `E:\k230_tools\`（1,157,644,800 B，SHA-256
`93E9DB530DF7B1BEA05A7F2244349F12CF320C54F85F5D8AF70C17B0F1F974C0`）。

> **版本差异（2026-11-26）**：板卡实际运行 **CanMV v1.8-85**，不是 v1.0；摄像头 PASS
> 证据归属 v1.8-85。若本轮烧录 v1.0，烧完必须重新运行 `ide_probe_camera.py` 并在
> 报告中注明版本；不得把 v1.0 写成已实机验证。

```powershell
# Windows PowerShell 5.1；先只校验 URL/大小
powershell -NoProfile -ExecutionPolicy Bypass -File k230/camera_lcd/host/fetch_firmware.ps1 -CheckOnly

# 完整下载 + SHA256 + 解压（网络慢时可能 15-20 分钟）
powershell -NoProfile -ExecutionPolicy Bypass -File k230/camera_lcd/host/fetch_firmware.ps1
```

把打印的 `SHA256=` / `IMAGE_SHA256=` 回填 `env_report.md` 4.1。然后用
**K230BurningTool**：

1. 选择解压后的 `.img`；
2. 目标介质选 **SDCARD**（不是 eMMC/NOR）；
3. 插卡，按 01Studio 丝印进入烧录模式（BOOT 键/短接，以实物为准），上电；
4. 烧录完成 → 断电 → 重新插卡 → 上电。

串口工具 `k230_flash` / `k230_flash_py` 可用，但参数以工具 `--help` 为准；本手册不
复制未核对的参数。

## 3. 启动与连接

1. 板子启动后，优先用 **CanMV IDE 经 USB CDC** 连接 REPL；2026-11-26 已实测可用。
   Windows 也可能同时出现板载 CH342K 的 COM15/COM13，但不要把 CH342K 当成 CDC。
2. 记录证据：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File k230/camera_lcd/host/probe_host.ps1
python k230/camera_lcd/host/canmv_serial_log.py --list
```

把新探测文件与 `--list` 输出存到 `k230/docs/evidence/`。若仍只有 Bluetooth 口，
检查 USB 线是否数据线、驱动是否安装；不要猜 COM 号。

3. **先跑摄像头单帧探测**（不初始化 LCD，LCD 未接也能跑）：
   在 CanMV IDE 打开并运行 `k230/camera_lcd/ide_probe_camera.py`。期望：
   `find sensor ov5647_csi2 ...`、`T04_CAMERA_PROBE ... 'sensor_id': 2, 'ok': True`。
   若失败，先按第 7 节排查摄像头，不要继续接 LCD/跑 5 分钟。
4. 需要跑完整脚本时，把整个 `k230/camera_lcd/` 放到板端
   `/sdcard/camera_lcd/`（优先用 IDE 打开文件；U 盘卷标未确认，不把 U 盘当既定事实）。
   不要复制 `tests/offline_sim/_out/`。
5. **接 LCD FFC 后**，在 CanMV IDE/扩展中打开
   `/sdcard/camera_lcd/preview_lcd.py`，先跑 5 秒烟测：

```python
python /sdcard/camera_lcd/preview_lcd.py --preview-seconds 5
```

通过标准：LCD 出现实时画面与 `PREVIEW ... FPS ...` 叠加；串口打印
`T04_PREVIEW_RESULT` 且 `completed=true`。失败按第 7 节排查，不要直接跑 5 分钟。

## 4. 验收 A：LCD 连续预览 ≥ 5 分钟

同时开 PC 串口日志（另开一个 PowerShell，`COM7` 换成实测口）：

```powershell
python k230/camera_lcd/host/canmv_serial_log.py --port COM7 --duration 380 `
  --out k230/camera_lcd/logs/canmv_serial_preview.log
```

板端执行：

```python
python /sdcard/camera_lcd/preview_lcd.py --preview-seconds 300
```

观察与记录：

- LCD 连续显示 ≥ 5 分钟，无花屏、黑屏、明显卡死；允许短暂撕裂但不得持续；
- 串口每 10 s 一行 `T04_PREVIEW_PROGRESS`；结束一行 `T04_PREVIEW_RESULT`；
- 记录 `frames / elapsed_s / fps_avg / fps_min_window / fps_max_window /
  frame_ms_p50 / frame_ms_p95 / exposure_us / gain_db / exposure_range`；
- 若手动曝光对比：另跑一次 `--manual-exposure-us 8000`（值按环境调），单独记一组，
  不与自动曝光数据混表。

通过标准：`completed=true` 且 `elapsed_s >= 285`，串口无异常退出。把
`/sdcard/camera_lcd/logs/preview_*` 复制到 PC 的
`k230/camera_lcd/logs/board_20261124_preview/`。

## 5. 验收 B：10 张实机样张

```python
python /sdcard/camera_lcd/capture_samples.py --count 10 --interval 2 --quality 95
```

通过标准：

- 板端打印 10 行 `T04_CAPTURE_SAMPLE`，结束 `captured_count=10`、`completed=true`；
- `/sdcard/camera_lcd/samples/` 有 10 张 `k230_sample_*.jpg` + `manifest.csv` +
  `manifest.jsonl`；
- 抓图过程中 LCD 预览不中断，结束显示 `DONE 10/10`。

把整个 `samples/` 与 `logs/` 复制到 PC：

```powershell
# 目标目录示例；不要覆盖已有实机证据
New-Item -ItemType Directory -Force k230/camera_lcd/samples/board_20261124 | Out-Null
Copy-Item <U盘>:\camera_lcd\samples\* k230/camera_lcd/samples/board_20261124\ -Recurse
Copy-Item <U盘>:\camera_lcd\logs\*    k230/camera_lcd/logs/board_20261124\ -Recurse
```

`PROJECT_PLAN.md` 要求 30 张时：

```python
python /sdcard/camera_lcd/capture_samples.py --count 30 --interval 2
```

单独放 `samples/board_20261124_30/`，不要与 10 张验收集混在一起。

## 6. PC 校验与证据归档

```powershell
python k230/camera_lcd/host/verify_samples.py `
  --dir k230/camera_lcd/samples/board_20261124 `
  --manifest k230/camera_lcd/samples/board_20261124/manifest.csv `
  --expect 10 --report k230/camera_lcd/samples/board_20261124/verify_report.json
```

通过标准：`RESULT: PASS (10/10 ...)`，退出码 0；每张 JPEG 可被 Pillow 打开、尺寸
800×480、SHA256 与 manifest 一致。再人工打开 2–3 张确认画面不是全黑/全白/花屏。

归档清单（全部放在 `k230/camera_lcd/` 下，文件名带 `board_20261124`）：

- `samples/board_20261124/`：10 张 JPEG + 两份 manifest + verify_report.json；
- `logs/board_20261124/preview_*`：CSV + summary JSON；
- `logs/board_20261124/capture_*`：CSV + summary JSON；
- `logs/canmv_serial_preview.log`：PC 端带墙钟的串口日志；
- `k230/docs/evidence/host_env_probe_20261124_board.txt`：接板后的探测；
- 实物照片：板卡+摄像头+LCD 接线、LCD 预览画面、烧录工具版本（各 1 张）。

然后回填任务报告第 3 节表格，并把结论改为实测；未测项继续标 `UNVERIFIED`。

## 7. 故障排查（按现象，不猜）

| 现象 | 优先检查 | 处理 |
|---|---|---|
| 无 `CanMV` U 盘/COM | USB 线、驱动、是否进系统 | 换数据线；重插；看设备管理器未知设备；不要用蓝牙口 |
| `Sensor` 初始化失败 | 板载 OV5647/CSI2/I2C4 | 不要热插拔板载摄像头；确认供电/固件支持 OV5647；`--no-display` 单独试采集并记录异常 |
| LCD 黑屏/花屏 | FFC 针序/方向、面板模式 | 断电核对；确认 800×480；换官方示例排除脚本问题 |
| `show_image` 报尺寸错误 | `--width/--height` 与面板不符 | 2.4" 屏改 640×480，不要拉伸 |
| 预览 FPS 很低 | `--to-ide`、JPEG 保存、叠加 | 关 `--to-ide`；FPS 以纯预览段为准；`save_ms` 单独看 |
| 曝光字段为空 | 固件/传感器不支持读数 | 保留 `null`；用 `--manual-exposure-us` 做固定曝光对比 |
| 5 分钟中断 | 供电、SD 卡、串口断开 | 换 5V/1A+ 电源与卡；看串口最后一行；重跑并保留失败日志 |

同一现象连续 2 次修复无效：停止，保留日志/照片，按熔断规则向 Lead 报告，不无限试错。

## 8. 验收勾选表（实机执行后填写）

| 验收项 | 目标 | 实测 | 结论 |
|---|---|---|---|
| LCD 连续预览 | ≥ 300 s，`completed=true` | 待填 | `UNVERIFIED` |
| 平均 FPS | 记录，不设虚假下限 | 待填 | `UNVERIFIED` |
| 分辨率/像素格式 | 800×480 / RGB565 | 待填 | `UNVERIFIED` |
| 曝光/增益 | 自动或手动，记录原始值 | 待填 | `UNVERIFIED` |
| 样张数量 | 10 张（计划口径 30 张另跑） | 待填 | `UNVERIFIED` |
| 样张可打开 | Pillow 10/10，尺寸/哈希一致 | 待填 | `UNVERIFIED` |
| 接线与 T02 基线 | 板载 CSI2 + J1 + USB-C，无外部 GPIO | 待填 | `UNVERIFIED` |
| 工具链可复现 | 固定 v1.0 + 脚本 + 哈希回填 | 待填 | `UNVERIFIED` |

只有表中全部有实测值、且第 6 节校验通过，才可向 Lead 申请把 T04 从 `BLOCKED`
改为实测通过；`k230_agent` 不自批 `VERIFIED`。