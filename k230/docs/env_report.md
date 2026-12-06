# T04 环境、摄像头采集与 LCD 实时显示报告

- 任务：T04（`k230_agent`；attempt 1 `261780be…`、attempt 2 `4734bc82-208d-4c9b-9194-fff323f0e4d6` 均已收口；attempt 3 `52cedfb5-b4d5-41a1-ae4c-fedd00950371` 实机摄像头复核）
- 日期：2026-11-24（初版）；2026-11-25（attempt 2 实机 bring-up）；2026-11-26（attempt 3 摄像头 PASS）
- 板卡目标：01Studio CanMV-K230-LP4-V3.0（K230，1 GB LPDDR4，板载 OV5647）
- 结论：**camera PASS；LCD UNVERIFIED (no FFC)**。OV5647 在 CSI2 被识别，
  800×480 RGB565 单帧抓取成功（`ok=True`，`sensor_id=2`）；运行固件自报 CanMV v1.8-85。
  LCD 未接 FFC，没有 5 分钟预览、10 张实机样张或实机 FPS/曝光数据。
  **本报告不声称 `VERIFIED`；LCD 与持续采集项保持 `UNVERIFIED`。**

## 1. 结论摘要

| 项目 | 状态 | 说明 |
|---|---|---|
| CanMV 固件/烧录/串口资料核对 | `DOCUMENTED` | 固定 v1.0 镜像已下载并记录 SHA-256；板卡实际运行 v1.8-85（见 §4.1/§4.2） |
| 摄像头 + LCD 板端脚本 | `CAMERA PASS` / `LCD UNVERIFIED` | 800×480 RGB565 摄像头单帧实机通过；LCD 未接 FFC，未执行显示 |
| 摄像头 OV5647 CSI2 探测 | `PASS`（实机） | `find sensor ov5647_csi2, type 13`；`ok=True`，`sensor_id=2` |
| PC 端样张校验、串口日志、环境探测 | `IMPLEMENTED` + 本机执行 | Pillow/哈希/尺寸/数量；CH342K 枚举与 IDE 证据已留档 |
| 逻辑单测 | `PASS` | 10/10，CPython 3.11.15（2026-11-25 复跑） |
| stub 离线端到端仿真 | `SIM_PASSED` | 预览/抓图/校验全链路；合成 JPEG，**非实机证据** |
| 5 分钟 LCD 连续预览 | `UNVERIFIED` | LCD 未接 FFC；0 秒实机预览 |
| 10 张实机样张可打开 | `UNVERIFIED` | 0 张实机样张；禁止用仿真图冒充 |
| 实机 FPS / 曝光记录 | `UNVERIFIED` | 探测仅单帧；仅定义并测试了记录格式 |
| 工具链可复现 | `PARTIAL` | 镜像/工具/文档齐全；未在本机执行烧录或 Linux 构建 |
| 接线与硬件基线一致 | `DOCUMENT-CONSISTENT` | 板载 OV5647（CSI2/I2C4）已实机识别；LCD FFC 未接、针序未核对 |

实机结论（2026-11-26）：CanMV IDE 经 USB CDC 连接板卡，运行
`k230/camera_lcd/ide_probe_camera.py`，摄像头链路 PASS。原始输出见
`k230/docs/evidence/t04_camera_probe_20261126.txt`：驱动识别 `ov5647_csi2`（type 13，
1920×1080@30 输出能力），脚本以 `sensor_id=2` 绑定并抓帧成功，图像 800×480 RGB565，
`ok=True`。运行固件自报 **CanMV v1.8-85**，与仓库下载的 v1.0 镜像不是同一版本，
不能把 v1.0 写成已实机验证（见 §4.2）。

历史阻塞（attempt 1/2，保留）：2026-11-24 工作站无板，串口只有 Bluetooth
COM3/4/8/9/10/14，无 CanMV 卷；2026-11-25 板卡接入并枚举 CH342K `VID_1A86&PID_55D2`
→ COM15/COM13，但 115200 8N1 下被动监听、Ctrl-C、DTR/RTS 脉冲均 0 字节，
无 K230 CDC、无 CanMV 虚拟 U 盘，镜像当时仅下载 109/240 MB，无法烧录。
Attempt 1/2 均以 `BLOCKED` 失败收口，硬件项保持 `UNVERIFIED`。

LCD 未接 FFC，因此本报告没有 5 分钟预览、LCD 花屏/方向/背光证据；也没有
10 张实机样张和实机 FPS/曝光。摄像头 PASS 不能外推为 LCD PASS。

## 2. Preflight（AGENTS §1）

1. **任务板**：t1（骨架）、t2（硬件基线）已完成；t4 由 `k230_agent` claim；t13
   （K230 KPU 实机推理）依赖 t4。`k230/**` 无其他进行中任务的写入者。
2. **现有成果**：`k230/` 在本任务前只有 0 字节 `.gitkeep`；全仓检索无既有 K230
   摄像头/LCD 代码。`docs/hardware/reports/2026-11-24_T02_hardware_baseline.md`
   给出板卡、摄像头、LCD、USB-UART 基线，但实物项全部 `UNVERIFIED`。
3. **复用判断**：复用官方 CanMV MicroPython 媒体 API（`media.sensor`、
   `media.display`、`media.media`）、官方烧录工具链与固定 release 镜像；没有引入
   新框架、没有重写 ISP/显示驱动。脚本只做“初始化顺序 + 统计 + 落盘 + 校验”的薄封装。
   重写理由不成立，故未申请重写。
4. **范围**：只写 `k230/**`；根文档、`hardware/**`、`tests/**` 均未改。合同要求
   `k230/docs/env_report.md`、`k230/camera_lcd/`、10 张样张、日志；样张/日志因板未启动为空，
   已在 `samples/README.md`、`LOGS.md` 说明。
5. **发现的问题**：板卡已接但无启动镜像（阻塞）；T02 实物项未核验；`PROJECT_PLAN.md`
   写 30 张样张而任务合同写 10 张（冲突已记录，默认 10，`--count 30` 可满足计划口径）。

## 3. 主机环境（实测，2026-11-24 12:02 +08:00）

证据：`k230/docs/evidence/host_env_probe_20261124.txt`（由
`k230/camera_lcd/host/probe_host.ps1` 生成，UTF-8 无 BOM，154 行）。

| 项 | 实测值 |
|---|---|
| OS | Microsoft Windows 11 Home China，10.0.26200，64-bit |
| 主机 | LENOVO 83JJ，约 24 GB RAM |
| Python | `C:\Espressif\tools\python\python.exe`，3.11.15；Pillow 12.2.0 |
| `py` 默认 | 3.13（`D:\Python\python.exe`）；另有 uv 3.12.13 / 3.14.3 |
| Git | 2.48.1.windows.1 |
| curl | 8.22.0（Windows，Schannel） |
| Docker | **未安装**（`docker` 不是可识别命令） |
| WSL | `wsl -l -v` / `--status` 退出码 1；未配置可用发行版 |
| 串口 | COM3/4/8/9/10/14，全部为 Bluetooth 虚拟串口；无 CH342K、无 K230 CDC |
| 卷 | C/D/E；**无** `CanMV` 虚拟 U 盘 |
| 仓库 | `main`，探测时 HEAD `60ae78d`；`k230/camera_lcd/`、`k230/docs/` 未跟踪 |

`pwsh`（PowerShell 7）未安装，脚本用 Windows PowerShell 5.1 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File k230/camera_lcd/host/probe_host.ps1
```

探测脚本不推断“板子一定不存在”，只记录“当前没有对应设备节点/卷”。接板后重跑即可
对比 COM 口与卷的变化。

## 4. 固件、烧录与串口

### 4.1 仓库固定镜像（已下载，未证明已烧录）

| 项 | 值 |
|---|---|
| 代码仓库 | <https://github.com/kendryte/k230_canmv> |
| Release | `v1.0`（2024-08-02 正式发布） |
| 资产 | `k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz` |
| 压缩包大小 | 240,399,459 B（`content-length` 实测一致） |
| 解压镜像 | `E:\k230_tools\k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img` |
| 镜像大小 | 1,157,644,800 B |
| 镜像 SHA-256 | `93E9DB530DF7B1BEA05A7F2244349F12CF320C54F85F5D8AF70C17B0F1F974C0` |
| URL | <https://github.com/kendryte/k230_canmv/releases/download/v1.0/k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz> |
| 内含 | CanMV MicroPython，K230 SDK v1.6，nncase v2.8.3 |

2026-11-24 的 HEAD 复核（`fetch_firmware.ps1 -CheckOnly`）：

```text
STATUS=HTTP/1.1 200 OK
CONTENT_LENGTH=240399459
LAST_LOCATION=https://release-assets.githubusercontent.com/...
EXPECTED_BYTES=240399459
```

镜像已于 2026-11-26 完整下载并解压，SHA-256 由本机计算后记录在上表。
压缩包 `.gz` 的 SHA-256 未单独计算，保持 `UNVERIFIED`；GitHub Release API 的
asset `digest` 返回 `null`，没有官方哈希可对照。**已记录哈希不等于已烧录**：
本轮没有执行 K230BurningTool，也没有证据表明该 v1.0 镜像就是板卡当前运行版本。

### 4.2 板卡实际运行版本（重要差异）

2026-11-26 摄像头探测时，板卡自报：

```text
CanMV v1.8-85-g80daa49(based on Micropython e00a144) on 2026-11-26; k230_canmv_v3p0 with K230
```

因此：

- 摄像头 PASS 证据归属 **v1.8-85 运行环境**，不归属仓库下载的 v1.0 镜像。
- 不能写“v1.0 镜像已实机验证”，也不能写“v1.8-85 由本仓库烧录”。
- 若项目要固定 v1.0：重新烧录后必须复跑 `ide_probe_camera.py` 和 5 min/10 张验收。
- 若项目接受 v1.8-85：把本报告和 `config.FIRMWARE_TARGET` 的目标版本改为 v1.8-85，
  并重新核对 `Sensor`/`Display` API（本次日志已出现 `deprecated function` 警告）。

### 4.3 烧录（本轮未执行）

官方指南：<https://www.kendryte.com/k230_rtos/zh/main/userguide/how_to_flash.html>

1. 解压 `.img.gz` 得到 `.img`（仓库已提供完整 `.img`）。
2. 打开 **K230BurningTool v2.2.8**
   （`E:\k230_tools\K230BurningTool_v2.2.8\bin\K230BurningTool.exe`），选择该 `.img`。
3. 目标介质选 **SDCARD**（TF 卡启动；不要选 eMMC/NOR）。
4. 插入 MicroSD，按住/短接 BOOT（以 01Studio 板卡丝印为准），上电，开始烧录。
5. 烧录完成后断电、拔卡、重新插卡上电。
6. 上电后按 §4.4 确认 CDC/REPL，再运行 `ide_probe_camera.py` 复核摄像头。

也可用命令行 `k230_flash`（C++）或 `k230_flash_py`（Python）；参数以工具 `--help`
为准，本文不复制未核对的参数。**本轮没有执行上述任何烧录步骤。**

### 4.4 启动后的接口（2026-11-26 实测更新）

- **CanMV IDE 经 USB CDC 可连接板卡 REPL**：2026-11-26 已用其运行
  `ide_probe_camera.py` 并取得摄像头 PASS 输出。CDC 的具体 COM 号从略；
  不能把 CH342K 的 COM15/COM13 直接当成 CDC 口号。
- 板载 **CH342K 双 UART** 仍枚举为 COM15/COM13（`VID_1A86&PID_55D2`）；
  2026-11-25 在 115200 8N1 下两端口均 0 字节，未确认其与 UART0/UART3 的映射。
- **CanMV 虚拟 U 盘**：官方资料称会暴露 FAT 卷；2026-11-25 未观察到 `CanMV` 卷，
  2026-11-26 也未把“U 盘可用”作为证据。若需要拷贝脚本，优先用 IDE 打开文件运行。
- 开发入口：**CanMV IDE**（本次实际使用）或 VS Code + CanMV 扩展；串口统一记录为
  **115200 8N1**（CDC 下波特率不敏感，仅作记录口径）。
- 本次日志出现两次 `deprecated function`，随后仍成功抓帧；说明运行固件对旧 API
  有弃用提示。升级/换镜像后必须复跑，不能把警告当永久兼容。

## 5. Linux-only 工具链（定制固件时才需要）

T04 直接使用官方镜像，**不需要**编译 SDK。若 T13 之后要加自定义算子/驱动，官方推荐
Docker 编译；CanMV 固件构建官方文档：
<https://www.kendryte.com/k230_canmv/zh/main/userguide/how_to_build.html>。

### 5.1 Docker（官方推荐，Linux 宿主）

```bash
# 前提：Docker 可用；Gitee 已配置 SSH 公钥；git user.name/email 已配置
curl -fsSL https://www.kendryte.com/misc/install.sh | bash
source ~/.bashrc

mkdir -p ~/canmv_k230 && cd ~/canmv_k230
k230 pull                                  # 拉取 k230-builder 镜像（约 1 GB+）
k230 download-toolchains TC1 TC3           # 仅首次
k230 repo init -u git@gitee.com:canmv-k230/manifest.git \
    --repo-url=git@gitee.com:canmv-k230/git-repo.git
k230 repo sync -j$(nproc)
k230 make k230_canmv_01studio_defconfig
k230 make
ls -lh output/k230_canmv_01studio_defconfig/images/
```

GitHub 替代：

```bash
k230 repo init -u https://github.com/canmv-k230/manifest \
    --repo-url=https://github.com/canmv-k230/git-repo.git --repo-branch stable
```

国内 ghcr.io 不可达时，`k230` 会自动切 `registry.kendryte.com`；也可用
`K230_BUILDER_TAG=dev k230 make` 指定镜像 tag。

### 5.2 WSL2 方案（本机当前未配置）

本机 `wsl -l -v` 退出码 1，未安装发行版；以下为**待执行**方案，不是已通过的本机结果：

```powershell
wsl --install -d Ubuntu-22.04
wsl --update
# 进入 Ubuntu 后安装 Docker Engine（或安装 Docker Desktop 并启用 WSL integration）
```

```bash
sudo apt update && sudo apt install -y docker.io
sudo usermod -aG docker $USER && newgrp docker
# 然后按 5.1 执行 k230 pull / repo init / make
```

注意：`k230` 脚本假定 Linux 宿主并把当前目录挂进容器；WSL2 的 `/mnt/e/...` 跨文件系统
构建很慢，建议在 WSL 的 `~/canmv_k230` 内构建，产物再复制回 Windows。Docker Desktop
路径需在 Settings → Resources → WSL integration 中启用对应发行版。两条路径在本机
均未验证。

### 5.3 无 Docker 的 Ubuntu 20.04 直编

官方要求 Ubuntu 20.04 LTS x86_64、≥ 2 GB RAM、≥ 10 GB 磁盘；依赖含
`build-essential/cmake/bison/flex/python3/pip/libsdl` 等一长串包，装 repo 工具后
`repo init/sync` 再 `make k230_canmv_01studio_defconfig && make`。完整命令以官方
`how_to_build.md` 为准；T04 不复制整套依赖，避免把未执行的安装写成已验证。

## 6. 摄像头/LCD 设计与 API 依据

### 6.1 参数选择

| 项 | 选择 | 原因 |
|---|---|---|
| 分辨率 | 800×480 | 与 3.5" ST7701 面板模式一致，`show_image` 不需要缩放 |
| 像素格式 | RGB565 | 官方示例主路径；单通道 800×480 帧可放入 OSD |
| 显示层 | `Display.LAYER_OSD0` | 只用 OSD 层；`osd_num` 默认 1 足够 |
| 摄像头通道 | `CAM_CHN_ID_0` | 单路预览/抓图，不绑 VIDEO 层 |
| 曝光 | 默认自动；可选手动 | `auto_exposure()` 必须在 `run()` 前设置 |
| JPEG 质量 | 95 | 样张可读性与体积折中；保存耗时单独统计 |
| 预览时长 | 300 s | 满足 ≥ 5 分钟验收 |

### 6.2 初始化/清理顺序

```text
sensor = Sensor(id=2)   # 板载 OV5647 走 CSI2；实机确认 sensor_id=2
sensor.reset()
sensor.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
sensor.set_pixformat(Sensor.RGB565)
[可选] set_hmirror / set_vflip
[手动曝光] auto_exposure(False); exposure(us); again(gain)
[自动曝光] auto_exposure(True)
Display.init(Display.ST7701, width=800, height=480, to_ide=False)
MediaManager.init()
sensor.run()
loop: img = sensor.snapshot(); [draw_status]; Display.show_image(img, 0, 0, layer=LAYER_OSD0)
cleanup: sensor.stop(); Display.deinit(); os.exitpoint(os.EXITPOINT_SLEEP)
         sleep_ms(100); MediaManager.deinit()
```

依据：官方 CanMV K230 媒体示例与 API 文档（`Sensor`、`Display`、`MediaManager`、
`image`）。关键约束已写进代码注释：

- `Display.show_image()` 的图像不能超过屏幕；800×480 正好等于面板。
- 只有 OSD 层可叠加；`osd_num` 必须覆盖所用层。
- `auto_exposure()` 不支持 `run()` 后动态切换，故在 `open_sensor()` 内一次设定。
- `get_exposure_time_range()` 只在 `run()` 后有效；脚本在 `start_media()` 之后读取。
- `to_ide=True` 会增加内存/带宽开销并可能闪烁，验收默认关闭。

### 6.3 曝光与 FPS 口径

- 自动曝光：`exposure_us`/`gain_db` 每秒采样一次写入 CSV；拿不到就写 `null`/空，
  不用 0 或猜测值填充。
- 手动曝光：`--manual-exposure-us`，可选 `--manual-gain-db`；只影响本次运行。
- FPS：`time.ticks_ms()` 记录每次 `snapshot → 叠加 → show_image` 完成后的时刻，
  端到端统计；`fps_avg=(frames-1)/elapsed`，`frame_ms_p50/p95` 为相邻记账间隔，
  `fps_min_window/max_window` 为 1 s 窗口的极值。JPEG `save_ms` 单独记录。
- 5 分钟验收看 `summary.completed == true` 且 `elapsed_s >= 285`，而不是只看最后一行
  FPS；同时要求无异常退出、LCD 无持续花屏。

## 7. 离线验证证据（本机实际执行）

### 7.1 单元测试

```powershell
python -m unittest discover -s k230/camera_lcd/tests -p "test_*.py" -v
```

结果：`Ran 10 tests in 0.000s` / `OK`，退出码 0（2026-11-24 12:03 +08:00）。覆盖文件名、
时间格式、nearest-rank 百分位、恒定/抖动 FPS、空统计、CLI 解析与错误。

### 7.2 stub 端到端仿真

```powershell
python k230/camera_lcd/tests/offline_sim/run_sim.py
```

结果（`SIM_EXIT=0`，2026-11-24 12:08 +08:00，修正 `--no-display` 与 CSV 空值后复跑）：

```text
preview frames=43 elapsed=1.28s fps_avg=32.8 csv_rows=1
capture files=3 manifest_rows=3 fps_avg=32.0
RESULT: PASS (3/3 samples, 0 failure(s), 0 warning(s))
SIM_RESULT {"passed": true, ..., "note": "stubbed media, synthetic JPEGs; not board evidence"}
```

仿真用 `tests/offline_sim/stubs/media/*` 替换 `media.sensor/display/media`，用 Pillow
合成 800×480 JPEG，跑 1.3 s 预览 + 3 张抓图，再调用 PC 校验器。它证明的是**控制流、
CLI、统计、manifest、校验器**可工作，不证明 K230 摄像头/LCD 实际可用。

### 7.3 PC 校验器的负向检查

在仿真产物上复制三份，分别构造缺文件、改 1 字节、加一张未登记 JPEG，均以
`--manifest manifest.csv --expect 3` 执行；三例全部 `RESULT: FAIL`、退出码 1：

```text
missing : FAIL: ..._02_....jpg: missing from sample directory
tampered: FAIL: ..._01_....jpg: sha256 mismatch (disk 174b09d3..., manifest 9c7fe6d4...)
extra   : FAIL: unlisted JPEGs in sample dir: zz_extra_20261124.jpg
```

正常仿真目录返回 `RESULT: PASS`、退出码 0。注意清单必须用 CSV（`manifest.csv`）；
把 `manifest.jsonl` 误传给 `--manifest` 会因缺列而失败，不会被误判为通过。

### 7.4 固件 URL/大小与镜像哈希

见 4.1 的 HEAD 输出：HTTP 200、240,399,459 B。完整镜像已下载：
1,157,644,800 B，SHA-256 `93E9DB530DF7B1BEA05A7F2244349F12CF320C54F85F5D8AF70C17B0F1F974C0`。
压缩包 `.gz` 的 SHA-256 仍未计算；且该镜像未被证明已烧录（运行版本是 v1.8-85）。

## 8. 实机执行缺口（未执行项，逐条）

以下项目**没有**执行，不能写成通过：

1. 5 分钟 LCD 连续预览；没有真实帧、没有实测 FPS、没有花屏/崩溃观察。
2. 10 张实机 JPEG；`samples/` 为 0 张。
3. 实机曝光/增益读数、曝光范围、自动曝光收敛。
4. 实机 `Display.ST7701` 面板方向、色彩、是否需 `hmirror/vflip`。
5. 烧录执行与烧录后的版本确认（v1.0 镜像未烧录；当前运行 v1.8-85）、U 盘卷标。
6. 5V/1A+ 供电余量、LCD FFC 针序/方向、背光/触摸（如有）的实物核对。
7. 自定义固件 Docker/WSL2 构建（本机无 Docker，未执行）。
8. 若要固定 v1.0：重新烧录并在 v1.0 上复跑摄像头/预览/抓图。

## 9. 与 T02 硬件基线的一致性

T04 不扩展外部接线，全部走板载/官方接口：

| 基线项（T02） | T04 使用方式 | 一致性 |
|---|---|---|
| 板卡 01Studio CanMV-K230-LP4-V3.0 | `config.BOARD` | 一致（资料级 + 实机启动） |
| 板载 OV5647（CSI2/I2C4，用户原理图确认） | `Sensor(id=2)`（CSI2），不接外接 FFC | **一致（实机识别 ov5647_csi2，ok=True）** |
| LCD J1 31P MIPI-DSI，3.5" 800×480 ST7701S | `Display.ST7701` 800×480 | 资料一致；LCD 未接，FFC 针序/面板 `UNVERIFIED` |
| USB-C 5V/1A+ | 只用官方 USB-C 供电/数据 | 一致；不接外部 5V |
| USB-UART CH342K（UART0 GPIO38/39，UART3 GPIO50/51） | 板载 CH342K（COM15/COM13）；另经 USB CDC 使用 IDE | 不冲突；未接 GPIO；CDC 口号未记录 |
| MicroSD 启动 | 烧录目标 SDCARD | 一致；本轮未烧录 |

仍需实物确认：LCD FFC 针序/方向、面板型号、电源余量、长时间稳定性。
T02 的“不得正式接线”结论对 LCD/外部接线仍然有效；T04 的摄像头 PASS 只覆盖板载 CSI2。

## 10. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 运行 v1.8-85 与仓库 v1.0 镜像不一致 | 复现性/API 差异 | 明确证据归属；固定版本需重烧复跑；接受 v1.8-85 则更新目标版本 |
| 板载 OV5647 初始化失败/型号不符 | `Sensor` 初始化失败或花屏 | 已用 `ide_probe_camera.py` 单帧验证；持续采集仍需 5 min 测试；不热插拔 |
| LCD 针序/方向错 | 黑屏/花屏/损坏 | 断电核对 FFC 金手指方向；先用官方示例确认面板 |
| 自动曝光读数不可用 | 曝光字段为空 | 记录 `null`；用 `--manual-exposure-us` 做固定曝光对比 |
| JPEG 保存拖慢预览 | FPS 下降 | `save_ms` 单独统计；验收 FPS 以预览段为准 |
| 板端时间无 RTC | 文件名时间戳失真 | 文件名含 ticks 后缀；以 PC 串口日志墙钟为准 |
| LCD 未接/未烧录导致验收不完整 | T13 不能把显示链路视为已验证 | 保持 LCD `UNVERIFIED`；接 FFC + 5 min/10 张后再回填 |

## 11. 交付物与复现入口

| 交付物 | 路径 |
|---|---|
| 本报告 | `k230/docs/env_report.md` |
| 实机执行手册/验收表 | `k230/docs/runbook_camera_lcd.md` |
| 摄像头实机证据 | `k230/docs/evidence/t04_camera_probe_20261126.txt` |
| IDE 摄像头的独立探测脚本 | `k230/camera_lcd/ide_probe_camera.py` |
| 板端脚本 | `k230/camera_lcd/{preview_lcd,capture_samples,probe_camera,app_common,config,fps_stats,cli_utils}.py` |
| PC 工具 | `k230/camera_lcd/host/{verify_samples.py,canmv_serial_log.py,capture_boot.py,fetch_firmware.ps1,probe_host.ps1}` |
| 离线测试 | `k230/camera_lcd/tests/` |
| 主机探测证据 | `k230/docs/evidence/host_env_probe_20261124.txt`、`host_env_probe_20261125.txt` |
| 串口/启动证据 | `k230/docs/evidence/serial_enum_20261125.txt`、`uart_boot_capture_20261125.log`、`pmu_loop_capture_20261125.log` |
| attempt 2 收口报告 | `k230/docs/reports/2026-11-25_T04_attempt2_bringup_BLOCKED.md` |
| T04 总报告（camera PASS / LCD UNVERIFIED） | `k230/docs/reports/2026-11-24_T04_k230_env_camera_lcd.md` |

复现顺序：`probe_host.ps1` → `fetch_firmware.ps1 -CheckOnly` →
`unittest` → `run_sim.py` → 接板/CanMV IDE → `ide_probe_camera.py`（camera）
→ 接 LCD FFC → `runbook_camera_lcd.md` → `verify_samples.py`。