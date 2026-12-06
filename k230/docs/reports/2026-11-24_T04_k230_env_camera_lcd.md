# T04 收口报告：K230 开发环境、摄像头采集与 LCD 实时显示

- 任务：`t4` / T04，负责人 `k230_agent`
- Attempt 1：`261780be-652b-4eea-9e3f-e2034eaa3574`（2026-11-24，无硬件，failed/BLOCKED）
- Attempt 2：`4734bc82-208d-4c9b-9194-fff323f0e4d6`（2026-11-25，有板但无启动镜像/串口 0 字节，failed/BLOCKED）
- Attempt 3：`52cedfb5-b4d5-41a1-ae4c-fedd00950371`（2026-11-26，CanMV IDE 实机摄像头探测）
- Attempt 4：`f6e4b5e3-d621-418f-95bf-5a0116972d44`（2026-11-27，收口复核；camera PASS，LCD UNVERIFIED）
- 日期：2026-11-24 初版；2026-11-26 attempt 3 实机复核；2026-11-27 attempt 4 收口
- 结论：**camera PASS；LCD UNVERIFIED (no FFC)**。
  OV5647 在 CSI2 被识别，800×480 RGB565 抓帧成功（`ok=True`，`sensor_id=2`）。
  LCD 未接 FFC，因此没有 5 分钟连续预览、没有 LCD 花屏/方向/背光证据；10 张实机样张、
  实机 FPS/曝光也未采集。**T04 不声称 VERIFIED；LCD 与持续采集项保持 UNVERIFIED。**

## 1. 结果摘要

| 项 | 状态 | 证据 / 说明 |
|---|---|---|
| 板卡与 USB 枚举 | `PASS` | 01Studio CanMV-K230-LP4-V3.0；CH342K `VID_1A86&PID_55D2` → COM15/COM13；CanMV IDE 可经 USB CDC 连接 |
| 摄像头型号/链路 | `PASS`（实机） | 驱动打印 `find sensor ov5647_csi2, type 13, output 1920x1080@30` |
| 摄像头抓帧 | `PASS`（实机） | `T04_CAMERA_PROBE ... 'ok': True, 'sensor_id': 2` |
| 采集分辨率/格式 | `PASS`（实机） | 800×480，RGB565；`width=800`、`height=480`、`image_width=800`、`image_height=480` |
| 固件/运行环境 | `RECORDED` | CanMV v1.8-85-g80daa49 (Micropython e00a144)，2026-11-26，`k230_canmv_v3p0 with K230` |
| LCD 连续预览 ≥ 5 min | **`UNVERIFIED`** | LCD 未接 FFC；0 秒实机预览，无帧率/花屏证据 |
| 10 张实机样张可打开 | **`UNVERIFIED`** | 0 张实机样张；仅有离线合成 JPEG，明确非实机证据 |
| 实机 FPS / 曝光 / 增益 | **`UNVERIFIED`** | 探测只做单帧；未运行 5 min 统计，未读曝光/增益 |
| 工具链可复现 | `PARTIAL` | 镜像 v1.0（1,157,644,800 B，SHA-256 已记录）、K230BurningTool v2.2.8、WSL2/Docker 文档；未在本机复现构建/烧录 |
| 接线与 T02 基线一致 | `DOCUMENT-CONSISTENT` | 板载 OV5647 CSI2、官方 USB-C；LCD 未接，FFC 针序/方向未实物核对 |

**结论边界：** camera/environment 可以按队长 2026-11-26 的裁决收口；LCD 和持续采集
（5 min、10 张、FPS/曝光）仍未完成。不得把本报告写成“T04 全部通过”或“LCD 实机通过”。

## 2. Preflight（AGENTS §1）

1. **任务板**：t1（骨架）、t2（硬件基线）已完成；t4 由 `k230_agent` 持有 attempt 3；
   t13（K230 KPU 实机推理）依赖 t4。未 claim t7/t13，未改其他域。
2. **现有成果**：attempt 1 已交付 `k230/camera_lcd/` 脚本、PC 校验器、离线测试、
   `env_report.md`、runbook 与 BLOCKED 报告；attempt 2 已补 `probe_camera.py`、
   `capture_boot.py`、串口/主机证据与板载 OV5647 修正。本轮复用这些产物，不重写。
3. **复用判断**：复用官方 CanMV 媒体 API（`media.sensor`、`media.media`）与官方
   CanMV IDE；摄像头探测使用最小独立脚本 `ide_probe_camera.py`，不初始化 LCD、
   不引入项目内 import，避免 IDE 单文件运行失败。未重写 ISP/显示驱动。
4. **范围**：只写 `k230/**`；不 commit；不改根文档、`hardware/**`、`algorithm/**`、
   `esp32p4/**`、`pc_host/**`、`tests/**`。
5. **冲突/差异**：
   - `PROJECT_PLAN.md:92` 要求 30 张样张，任务合同要求 10 张；默认按 10 张，计划口径
     可用 `--count 30`，未在本轮执行。
   - 仓库固定下载的镜像是 **v1.0**，但板卡实际运行 **CanMV v1.8-85**。本轮不声称
     v1.0 镜像已烧录或与运行版本一致；摄像头证据归属实际运行的 v1.8-85。
   - LCD 未接 FFC，不能把“摄像头 PASS”外推为“LCD PASS”。

## 3. 实机证据

### 3.1 采集条件

| 项 | 值 |
|---|---|
| 日期 | 2026-11-26（Asia/Shanghai） |
| 板卡 | 01Studio CanMV-K230-LP4-V3.0（K230，1 GB LPDDR4） |
| 摄像头 | 板载 OV5647，CSI2/I2C4 |
| 连接方式 | CanMV IDE 经 USB CDC 连接板卡 REPL（COM 口号从略） |
| 运行文件 | `k230/camera_lcd/ide_probe_camera.py` |
| 运行固件（自报） | CanMV v1.8-85-g80daa49 (based on Micropython e00a144) on 2026-11-26; k230_canmv_v3p0 with K230 |
| 采集参数 | 800×480，RGB565，单帧 |
| LCD | 未接 FFC；探测脚本不初始化、不访问 LCD |

### 3.2 原始输出（逐字保存）

证据文件：[`k230/docs/evidence/t04_camera_probe_20261126.txt`](../evidence/t04_camera_probe_20261126.txt)
（UTF-8，原始输出未被改写）。

```text
find sensor ov5647_csi2, type 13, output 1920x1080@30
deprecated function
sensor(0), mode 0, buffer_num 4, buffer_size 0
deprecated function
T04_CAMERA_PROBE {'task': 'T04', 'sensor_id': 2, 'image_height': 480, 'ok': True, 'probe': 'camera_only', 'board': '01Studio CanMV-K230-LP4-V3.0', 'lcd_used': False, 'image_width': 800, 'pixformat': 'RGB565', 'expected_sensor': 'OV5647 onboard CSI2/I2C4', 'height': 480, 'width': 800}
CanMV v1.8-85-g80daa49(based on Micropython e00a144) on 2026-11-26; k230_canmv_v3p0 with K230
```

### 3.3 证据解释

**能证明：**

- 板卡已启动到 CanMV MicroPython，CanMV IDE 能通过 USB CDC 进入 REPL 并运行脚本。
- 摄像头驱动识别到 `ov5647_csi2`，传感器输出能力为 1920×1080@30。
- 脚本绑定 `sensor_id=2`，`snapshot()` 返回图像，`ok=True`。
- 实际采集帧为 800×480、RGB565，`width/height` 与 `image_width/image_height` 均为 800/480。

**不能证明：**

- LCD 的 5 分钟连续预览、面板方向/颜色/背光、FFC 针序；LCD 未接。
- 10 张实机 JPEG 的可打开性；本轮未执行 `capture_samples.py`。
- 实机 FPS、曝光/增益、曝光范围、自动曝光收敛、长时间丢帧/崩溃。
- v1.0 镜像已烧录或与板卡运行版本一致；运行版本实际是 v1.8-85。
- `probe_camera.py`/`ide_probe_camera.py` 的 `deprecated function` 警告不影响本次抓帧，
  但说明运行固件对旧 API 有弃用提示，升级/换镜像后需复跑。

### 3.4 历史阻塞证据（attempt 1/2）

- 2026-11-24：无板；主机只有 Bluetooth COM3/4/8/9/10/14，无 CanMV 卷；
  `k230/docs/evidence/host_env_probe_20261124.txt`。
- 2026-11-25：板卡接入后 CH342K COM15/COM13，但 115200 8N1 下两端口被动 6 s、
  Ctrl-C/CR、DTR/RTS、39 s 双口抓取均 0 字节；无 CDC、无 CanMV 虚拟 U 盘；
  `k230/docs/evidence/serial_enum_20261125.txt`、`uart_boot_capture_20261125.log`。
- 同日晚些时候 `pmu_loop_capture_20261125.log` 记录 COM15 连续
  `PMU Major Msg: FATAL ERROR`（15:55:15 起，40 行）。该现象与 2026-11-26 经
  CanMV IDE 成功抓帧的关系未查明；保留为开放观察，不据此推断硬件损坏。

## 4. 固件、烧录工具与版本差异

### 4.1 已下载镜像（未证明已烧录）

| 项 | 值 |
|---|---|
| 镜像 | `E:\k230_tools\k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img` |
| 大小 | 1,157,644,800 B |
| SHA-256 | `93E9DB530DF7B1BEA05A7F2244349F12CF320C54F85F5D8AF70C17B0F1F974C0` |
| 来源资产 | GitHub `kendryte/k230_canmv` release `v1.0`，`..._v1.6_nncase_v2.8.3.img.gz`，240,399,459 B |
| 烧录工具 | `E:\k230_tools\K230BurningTool_v2.2.8\bin\K230BurningTool.exe` |

### 4.2 运行版本差异（必须保留）

板卡实际自报 **CanMV v1.8-85-g80daa49**，不是上述 v1.0 镜像。
因此：

- 摄像头 PASS 证据归属 v1.8-85 运行环境，不归属 v1.0 镜像。
- 不能写“v1.0 镜像已实机验证”；也不能写“v1.8-85 已由本仓库烧录”。
- 若 T13 要固定 v1.0，需要重新烧录并在 v1.0 上复跑 `ide_probe_camera.py`；
  若接受 v1.8-85，则把 `env_report.md` 的固定版本改为 v1.8-85 并重新核对 API。

### 4.3 工具链可复现性

- 主机探测：`k230/docs/evidence/host_env_probe_20261124.txt`（Windows 11，
  Python 3.11.15/Pillow 12.2.0，Docker 未安装，WSL 退出码 1）。
- 烧录工具与镜像大小/哈希已记录；未在本轮执行烧录。
- Linux-only 定制构建的 Docker/WSL2 方案见 `k230/docs/env_report.md` §5；
  本机未执行，保持 `DOCUMENTED/PARTIAL`，不写成已验证。

## 5. 验收矩阵

| 合同验收项 | 结果 | 说明 |
|---|---|---|
| 摄像头可识别、可抓帧 | **PASS** | OV5647 CSI2，`ok=True`，800×480 RGB565 |
| LCD 连续预览 ≥ 5 分钟 | **UNVERIFIED** | LCD 未接 FFC；0 秒实机预览 |
| 10 张样张可打开 | **UNVERIFIED** | 0 张实机样张；未运行 `capture_samples.py` |
| 记录 FPS 与参数 | **PARTIAL / UNVERIFIED** | 已记录分辨率、像素格式、传感器、固件；未测 FPS/曝光/增益 |
| 工具链可复现（Linux-only 给 WSL2/Docker） | **PARTIAL** | 镜像/工具/文档齐全；烧录与构建未执行 |
| 接线与硬件基线一致 | **DOCUMENT-CONSISTENT** | 摄像头走板载 CSI2、USB-C；LCD 未接，FFC 未核对 |

按队长 2026-11-26 裁决，camera/environment 部分可 `completed` 收口；LCD/持续采集项
保持 `UNVERIFIED`，不得写成 `VERIFIED`。

## 6. 仍未完成 / 仍 UNVERIFIED

1. LCD FFC 实物连接：针数、方向、3.5" 800×480 ST7701S 面板确认。
2. `preview_lcd.py --preview-seconds 300`：连续预览、FPS、花屏/崩溃/丢帧观察。
3. `capture_samples.py --count 10`：10 张实机 JPEG、manifest、SHA256。
4. `verify_samples.py --expect 10`：PC 端可打开性/尺寸/哈希校验。
5. 实机曝光/增益、曝光范围、自动曝光收敛；手动曝光对比。
6. LCD 方向/颜色/背光/触摸（如有）；是否需要 `hmirror/vflip`。
7. 5V/1A+ 供电余量、长时间运行温度/稳定性。
8. v1.0 镜像与 v1.8-85 运行版本的取舍；若固定 v1.0，需重烧并复跑。
9. 自定义固件 Docker/WSL2 构建（本机未执行）。

## 7. 下一步（LCD 接好后一次跑完）

严格按 `k230/docs/runbook_camera_lcd.md`：

1. 断电核对 LCD FFC 针序/方向，接 J1 31P；先不热插拔。
2. 上电确认 CanMV IDE/USB CDC 可连接，运行 `ide_probe_camera.py` 复现 camera PASS。
3. 运行 `preview_lcd.py --preview-seconds 300`，保存 CSV/summary 与串口日志；
   确认 `completed=true`、`elapsed_s>=285`、无异常退出。
4. 运行 `capture_samples.py --count 10`，保存 `samples/`、`manifest.csv/jsonl`。
5. 运行 `host/verify_samples.py --dir <samples> --manifest <manifest.csv> --expect 10`。
6. 归档照片/日志/summary/verify_report，回填本报告验收矩阵与 `env_report.md`。
7. 只有以上实机证据齐全，才可把 T04 标为 `VERIFIED`；否则继续 `UNVERIFIED`。

## 8. 风险与开放观察

| 风险/观察 | 影响 | 处理 |
|---|---|---|
| LCD FFC 针序/方向不明 | 黑屏、花屏、损坏风险 | 断电核对；先官方示例；不热插拔 |
| 运行 v1.8-85 与仓库 v1.0 不一致 | 复现性/API 差异 | 明确版本归属；固定版本需重烧复跑 |
| `deprecated function` 警告 | 未来固件移除旧 API | 记录警告；升级前回归 |
| 单帧成功不等于持续采集稳定 | 5 min 预览/FPS 可能不达标 | 必须跑 300 s + 统计 + 日志 |
| 无 RTC，文件名时间戳可能失真 | 证据时间不可排序 | 以 PC 串口墙钟为准；文件名含 ticks |
| PMU FATAL ERROR 历史日志未解释 | 可能电源/启动异常 | 保留日志；长时间测试时监测复现 |
| 10 vs 30 张口径冲突 | 计划验收数量不一致 | 默认 10；计划口径 `--count 30` |

## 9. 交付物

| 交付物 | 路径 |
|---|---|
| 本报告 | `k230/docs/reports/2026-11-24_T04_k230_env_camera_lcd.md` |
| 环境/工具链/API 报告 | `k230/docs/env_report.md` |
| 实机执行手册 | `k230/docs/runbook_camera_lcd.md` |
| 摄像头实机证据 | `k230/docs/evidence/t04_camera_probe_20261126.txt` |
| IDE 探测脚本 | `k230/camera_lcd/ide_probe_camera.py` |
| 板端预览/抓图脚本 | `k230/camera_lcd/{preview_lcd,capture_samples,probe_camera}.py` |
| 公共模块 | `k230/camera_lcd/{config,app_common,fps_stats,cli_utils}.py` |
| PC 校验/串口工具 | `k230/camera_lcd/host/{verify_samples,canmv_serial_log,capture_boot}.py` |
| 主机/串口历史证据 | `k230/docs/evidence/host_env_probe_2026112{4,5}.txt`、`serial_enum_20261125.txt`、`uart_boot_capture_20261125.log`、`pmu_loop_capture_20261125.log` |
| attempt 2 收口报告 | `k230/docs/reports/2026-11-25_T04_attempt2_bringup_BLOCKED.md` |
| 离线测试 | `k230/camera_lcd/tests/`（单测 10/10、stub 仿真 PASS，均非实机） |