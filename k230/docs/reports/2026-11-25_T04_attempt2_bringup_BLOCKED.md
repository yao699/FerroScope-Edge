# T04 Attempt 2 — K230 板载摄像头/串口 bring-up 报告（BLOCKED）

- 任务：T04（`k230_agent`）
- Attempt：2，`attempt_id=4734bc82-208d-4c9b-9194-fff323f0e4d6`
- 日期：2026-11-25
- 板卡：01Studio CanMV-K230-LP4-V3.0（K230，1 GB LPDDR4）
- 用户确认硬件：摄像头为**板载 OV5647（CSI2/I2C4）**；LCD **非板载**，需单独 FFC。
- 结论：**`failed / BLOCKED: no K230 boot image/hardware bring-up`**。
  板卡 USB-C 已枚举 CH342K（COM15/COM13），但无 CanMV 启动日志、无虚拟 U 盘、无 CDC；
  镜像下载未完成，未进入烧录模式，因此未执行任何摄像头/LCD 实机验收。
  **不声称 VERIFIED，没有实机样张/FPS/曝光数据。**

## 1. Preflight（AGENTS §1）

1. **任务板**：t4 由 `k230_agent` claim（attempt 2）；t1（骨架）、t2（硬件基线）已完成；
   t13（K230 KPU 实机推理）依赖 t4，本轮不 claim、不启动下游。`k230/**` 无其他进行中
   任务的写入者；本轮只改 `k230/**`，未改根文档/P4/算法/上位机，未 commit。
2. **现有成果**：复用 attempt 1 的 `k230/camera_lcd/`、`k230/docs/env_report.md`、
   `runbook_camera_lcd.md`、主机探测与离线测试，不重写。本轮只做硬件 bring-up 所需的
   传感器事实修正与 camera-only probe。
3. **治理**：已读 `AGENTS.md` 与 `AI_Agent_Constitution.md`（V1.0 + 2026-11-24 K230 修正，
   528 行）。t4 是 `kind=work`，不是原生 review 门；本报告的 BLOCKED 不是 Review verdict，
   仍需 Lead/独立 verification 才能进入下游。
4. **范围**：仅使用板载 OV5647、官方 USB-C/CH342K、J1 LCD FFC；不接 P4、不做双平台联调、
   不热插拔板载摄像头、不尝试烧录（等镜像就绪）。

## 2. 板卡与串口实测

### 2.1 枚举

- 14:14 首次枚举：无 K230；仅 Bluetooth COM3/4/8/9/10/14，无 CanMV 卷。
- 14:20 复测出现 CH342K：
  - `USB\VID_1A86&PID_55D2&MI_00` → `USB-Enhanced-SERIAL-A CH342 (COM15)`
  - `USB\VID_1A86&PID_55D2&MI_02` → `USB-Enhanced-SERIAL-B CH342 (COM13)`
  - 两端口 Status 均 `OK`；无 K230 CDC；无 `CanMV` 虚拟 U 盘（卷只有 C/D/E）。
- 证据：`k230/docs/evidence/serial_enum_20261125.txt`（3299 B，14:22:55）。

### 2.2 串口读取（115200 8N1，8 数据位/无校验/1 停止位）

| 测试 | COM15（A） | COM13（B） |
|---|---|---|
| 被动监听 6 s | 0 字节 | 0 字节 |
| 发送 `\r\n` / `\x03` / `\x03\r\n` 后读 3 s | 0 字节 | 0 字节 |
| DTR/RTS 脉冲后读 8 s | 0 字节 | 0 字节 |
| 双口同时抓取约 39 s（14:22:46–14:23:25） | 0 字节 | 0 字节 |

- 抓取工具：`k230/camera_lcd/host/capture_boot.py`（只读，不向板子写数据）。
- 日志：`k230/docs/evidence/uart_boot_capture_20261125.log`（218 B，只有 start 标记）。
- 用户随后用 PuTTY 自行查看；应队长要求，14:23 已释放两个 COM 口并终止抓取进程，
  复查无 `capture_boot.py`/`canmv_serial_log.py` 残留。
- 14:30 后 CH342 从设备管理器消失（板子断电/拔线），未再枚举；未再打开 COM。
- 未枚举到 `K230 USB Boot Device`（VID `29F1`/PID `0230`），说明未进入烧录模式。

结论：当前**无法确认 CH342 A/B 与 UART0/UART3 的对应关系**（没有数据可判断），也
不能把“0 字节”解释为某个口一定是 UART0 或 UART3；现象是板端没有启动输出/REPL。

### 2.3 烧录工具与镜像

- `K230BurningTool_v2.2.8`：`E:\k230_tools\K230BurningTool_v2.2.8\bin\K230BurningTool.exe`
  （2,264,576 B，2026-10-28）。
- 镜像下载中：`%TEMP%\k230_firmware\k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz`
  在 14:57（时间盒截止）约 142,487,552 B / 240,399,459 B（59.3%），未完成。
- 因此**未烧录**，也没有启动日志；这不是脚本/串口工具失败。

## 3. 本轮代码/文档改动（仅 `k230/**`）

- `k230/camera_lcd/config.py`：`SENSOR_EXPECTED` 改为
  `OV5647 (onboard, CSI2/I2C4; user-confirmed schematic, not yet probed)`；
  不再要求外接 ATK-MC5645/CSI FFC。
- 新增 `k230/camera_lcd/probe_camera.py`：不初始化 LCD，`Sensor.reset()` 后抓 1 帧，
  输出 `T04_CAMERA_PROBE {...}`（分辨率、曝光/增益、曝光范围、可用的 ident 方法）。
  对 `img.width` 同时兼容“属性 int”和“方法”两种实现。
- `env_report.md`、`runbook_camera_lcd.md`、`camera_lcd/README.md`、T04 报告：
  删除 GC2093/24P/22P 与外接 FFC 表述；注明板载 OV5647、不热插拔；LCD 未接时单列
  `UNVERIFIED/BLOCKED`，不影响摄像头/启动/串口主项。
- 未改 `hardware/**`、`algorithm/**`、`esp32p4/**`、`pc_host/**`、根文档；未 commit。

## 4. 本轮实际执行的验证

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s k230/camera_lcd/tests -p test_*.py` | `Ran 10 tests ... OK`，exit 0 |
| `python -m py_compile k230/camera_lcd/probe_camera.py ...` | exit 0 |
| 离线 stub 运行 `probe_camera.py` | `T04_CAMERA_PROBE {... "width": 800, "height": 480, "exposure_us": 5000, "exposure_range_us": [10000, 100] ...}`，exit 0 |
| `verify_samples.py` 负向测试（截断 1 张） | `RESULT: FAIL`（4 个 failure），exit 1，证明校验器不会放过坏图 |
| 串口被动/主动读取 | 全部 0 字节；见 2.2 |
| `Get-CimInstance Win32_SerialPort` | CH342 COM15/COM13 枚举；见证据文件 |

说明：probe 的离线输出是 stub + 合成图，**不是实机证据**，不能复制到 `samples/`。

## 5. 验收矩阵

| 验收项 | 状态 | 证据/原因 |
|---|---|---|
| 启动/串口主项 | `BLOCKED` | CH342 枚举但 0 字节；无 CanMV U 盘/CDC；镜像未完成、未烧录 |
| 板载 OV5647 探测 | `BLOCKED` | 未启动 CanMV，`probe_camera.py` 未在板上执行 |
| LCD 连续预览 ≥ 5 分钟 | `UNVERIFIED / BLOCKED` | LCD 非板载且未确认已接；板未启动；实机 0 秒 |
| 10 张实机样张可打开 | `BLOCKED` | 0 张实机样张；禁止用仿真图冒充 |
| FPS/分辨率/曝光记录 | `BLOCKED` | 仅离线验证记录格式；无板端数据 |
| 工具链可复现 | `PARTIAL` | 固件 URL/尺寸、BurningTool 路径可复现；镜像未完成、未烧录 |
| 接线与基线一致 | `DOCUMENT-CONSISTENT` | 板载 OV5647/CSI2/I2C4、J1 LCD、USB-C/CH342K；无外接 GPIO |

## 6. 阻塞根因与未验证项

根因：**没有可启动的 CanMV 镜像/未完成烧录**，因此板端没有 UART/REPL/文件系统。
次要未验证项：

1. CH342 A/B 与 UART0/UART3 的实际映射（需要一次成功启动日志）。
2. 板载 OV5647 的 `Sensor(id=0)` 探测结果与实际分辨率/像素格式。
3. LCD 是否已接、FFC 针序/方向、ST7701 面板模式。
4. 实机 FPS、曝光/增益、丢帧、5 分钟稳定性。
5. 镜像 SHA256（下载完成后计算，不伪造）。

## 7. 下一次（attempt 3）最小执行顺序

1. 镜像下载完成 → 校验字节数/SHA256 → 用 K230BurningTool 写 MicroSD（SDCARD）。
2. 插入 SD、上电，先只开 COM15（A）@115200 抓启动日志；无输出再试 COM13（B）。
3. 确认 CanMV REPL/版本后，运行 `probe_camera.py --width 800 --height 480`，记录
   `T04_CAMERA_PROBE`。
4. 用户确认 LCD 已接后，运行 `preview_lcd.py --preview-seconds 300`；否则 LCD 单列
   `BLOCKED`，不否定摄像头主项。
5. 运行 `capture_samples.py --count 10`，PC 端 `verify_samples.py --expect 10`；
   记录 FPS/曝光/分辨率与串口日志，再更新本报告。

## 8. 产物索引

- 脚本：`k230/camera_lcd/`（含 `probe_camera.py`、`capture_boot.py`）
- 日志说明：`k230/camera_lcd/LOGS.md`（实际 `logs/` 被根 `.gitignore` 忽略，当前 0 文件）
- 环境报告：`k230/docs/env_report.md`
- 上板手册：`k230/docs/runbook_camera_lcd.md`
- 证据：`k230/docs/evidence/serial_enum_20261125.txt`、
  `uart_boot_capture_20261125.log`、`host_env_probe_20261125.txt`
- 本报告：`k230/docs/reports/2026-11-25_T04_attempt2_bringup_BLOCKED.md`