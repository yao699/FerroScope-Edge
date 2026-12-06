# ESP32-P4 camera capture / JPEG-over-UART harness

状态：**BUILD_PASSED / HARDWARE UNVERIFIED（BLOCKED: no P4 board/camera）**。

本工程是 WTDKP4C5-S1（WT01P4C5-S1，ESP32-P4 + ESP32-C5）上 OV5645 MIPI-CSI
摄像头的 bring-up harness。它初始化 CSI 控制器、PSRAM 帧缓冲与硬件 JPEG 编码器，
把 1280×960 RGB565 帧编码为 JPEG，经 UART0 以带 CRC 的二进制帧发给主机；
发送 10 张样张后继续采集 300 s，统计真实 FPS、丢帧与 PSRAM/内部 RAM 占用。

> 重要：本工程创建与构建时，主机没有连接 P4 板卡，也没有确认摄像头模块已插在
> J4 上。`hardware/docs/baseline.md` §4.3/§6.2 明确 J4 的 22P 针序、MCLK 来源、
> RESET/PWDN 对应关系以及 ATK-MC5645 兼容性均 **UNVERIFIED**。因此：
> - 本仓库没有 10 张实机样张、没有 5 分钟实机 FPS/丢帧数据；
> - 不要把本工程的构建成功写成“摄像头实机通过”；
> - 首次上板必须先按 §5 核对针序/供电，再烧录。

## 1. 目录

| 路径 | 内容 |
|---|---|
| `main/camera_capture.c` | CSI + OV5645 + JPEG + UART 固件（519 行） |
| `main/Kconfig.projbuild` | 样张数、soak 时长、JPEG 质量、帧缓冲数、SCCB 引脚 |
| `sdkconfig.defaults` | P4 / 16 MB flash / HEX PSRAM 200M / OV5645 配置 |
| `main/idf_component.yml` | `espressif/esp_cam_sensor: 2.7.0` |
| `tools/capture_serial.py` | 主机抓图工具（pyserial，921600） |
| `tools/test_capture_serial.py` | 离线协议单测（不依赖板卡） |
| `docs/evidence/01..06` | 5.3.1 / 5.4.4 clean build、size/hash、烧录探测、主机单测 |

## 2. 构建

### 2.1 ESP-IDF 版本

本工程最终使用 **ESP-IDF 5.4.4** 构建。5.3.1 也能编译，但其 bootloader 对
ESP32-P4 rev v1.3 有芯片版本检查，烧录会被拒绝：

```text
bootloader/bootloader.bin requires chip revision in range [v0.1 - v0.99]
(this chip is revision v1.3). Use --force to flash anyway.
```

不要用 `--force` 绕过；请使用 5.4.4。

### 2.2 激活 5.4.4（本机 ccache 路径问题的规避）

本机 `USERPROFILE` 含非 ASCII 字符，ccache 4.10.2 在 `export.ps1` 中会崩溃
（`Cannot convert character sequence: Illegal byte sequence`）。把 HOME 指到
ASCII 目录，并显式保留 `IDF_TOOLS_PATH`：

```powershell
$env:USERPROFILE = 'D:\ccache_home'
$env:HOME        = 'D:\ccache_home'
$env:CCACHE_DIR  = 'D:\ccache_home\cache'
$env:IDF_TOOLS_PATH = 'D:\espidf\Espressif5.4'
. 'D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4\export.ps1'
```

验证：`idf.py --version` 输出 `ESP-IDF v5.4-dirty`（5.4.4 的版本串）；
`IDF_PATH` 应为 `D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4`。

### 2.3 clean build

```powershell
cd 'E:\Industrial monitoring\esp32p4\camera'
idf.py --no-ccache fullclean
idf.py --no-ccache build
```

也可以使用仓库脚本（日志为 UTF-8）：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass `
  -File 'E:\Industrial monitoring\esp32p4\scripts\build.ps1' `
  -ProjectPath 'E:\Industrial monitoring\esp32p4\camera' `
  -Clean `
  -LogPath 'E:\Industrial monitoring\esp32p4\camera\docs\evidence\01_clean_build.txt'
```

构建产物：`build/esp32p4_camera_capture.bin`。本仓库最后一次 5.4.4 clean build：

| 项 | 值 |
|---|---|
| targets | 1017 |
| bin | 315,344 B（0x4CFD0） |
| bin SHA-256 | `BF5882491FC43DCD90EDBF9AF68419A7D68527F1D3BE3247C0963A0CB4E21FBE` |
| total image | 315,121 B |
| used flash (non-RAM) | 234,074 B |
| DIRAM | 87,266 / 576,464 B（15.14%） |
| bootloader | 22,256 B |
| app 分区剩余 | 0xB3030（70%） |

证据：[`docs/evidence/05_clean_build_idf5.4.4.txt`](docs/evidence/05_clean_build_idf5.4.4.txt)、
[`docs/evidence/06_size_and_hash_idf5.4.4.txt`](docs/evidence/06_size_and_hash_idf5.4.4.txt)。

## 3. 运行配置

`sdkconfig.defaults` 的关键项：

| 配置 | 值 | 说明 |
|---|---|---|
| `CONFIG_IDF_TARGET` | `esp32p4` | |
| `CONFIG_ESPTOOLPY_FLASHSIZE` | `16MB` | WT01P4C5-S1-N16R32 |
| `CONFIG_SPIRAM` | `y` | 16-line HEX PSRAM |
| `CONFIG_SPIRAM_MODE_HEX` | `y` | |
| `CONFIG_SPIRAM_SPEED_200M` | `y` | 需 `IDF_EXPERIMENTAL_FEATURES` |
| `CONFIG_CAMERA_OV5645` | `y` | esp_cam_sensor 2.7.0 |
| `CONFIG_CAMERA_OV5645_MIPI_RGB565_1280X960_30FPS` | `y` | 2-lane，896 Mbps |
| `CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT` | `10` | 串口发送样张数 |
| `CONFIG_CAMERA_CAPTURE_SOAK_SECONDS` | `300` | 样张后的连续采集时长 |
| `CONFIG_CAMERA_CAPTURE_JPEG_QUALITY` | `80` | |
| `CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS` | `3` | 3 × 2,457,600 B ≈ 7.4 MB PSRAM |
| `CONFIG_CAMERA_CAPTURE_SCCB_SDA` | `6` | J2-24，ESP_I2C_SDA |
| `CONFIG_CAMERA_CAPTURE_SCCL_SCL` | `7` | J2-26，ESP_I2C_SCL |
| `CONFIG_CAM_CTRL_SPI_ENABLE` | `n` | 2.7.0 的 SPI 源需要 IDF 5.4+；本工程只用 CSI |

> 修改 `sdkconfig.defaults` 后，如果已有 `sdkconfig`，`idf.py reconfigure`
> **不会**重新应用 defaults。请删除 `sdkconfig` 后重新 `set-target`/`build`，
> 否则旧值（例如 `CONFIG_CAM_CTRL_SPI_ENABLE=y`）会继续生效。

控制台波特率：bootloader/早期日志固定 115200；`app_main` 在
`uart_output_init()` 里把 UART0 改为 **921600 8N1** 后再发送 JPEG。
串口工具应先以 115200 看启动日志，再以 921600 抓图；或者直接用
`capture_serial.py --baud 921600`（它只解析二进制帧，启动日志会以
`[device] ...` 文本行显示）。

## 4. 串口帧协议

UART0，921600 8N1，little-endian。每帧：

```text
struct camera_frame_header {   // packed, 28 bytes
    uint32_t magic;            // 0x314D4143 "CAM1"
    uint16_t version;          // 1
    uint16_t index;            // 0-based sample index
    uint16_t width;            // 1280
    uint16_t height;           // 960
    uint32_t jpeg_size;
    uint32_t crc32;            // zlib CRC-32 of JPEG payload
    uint32_t rgb_size;         // 1280*960*2 = 2,457,600
    uint32_t timestamp_ms;     // esp_timer_get_time()/1000
};
<jpeg_size bytes JPEG, SOI 0xFFD8 .. EOI 0xFFD9>
uint32_t end_magic;            // 0x31444E45 "END1"
```

主机工具会校验 magic/version、JPEG 尺寸上限、CRC32、SOI/EOI，并按
`sample_00.jpg ... sample_09.jpg` 保存。固件同时在 UART 上打印
`CAMERA_MEMORY`、`CAMERA_SAMPLE`、`CAMERA_SOAK_PROGRESS`、
`CAMERA_SOAK_DONE`、`CAMERA_RESULT status=PASS/FAIL` 文本行；抓图工具会把
非二进制文本按 `[device] ...` 打印。

## 5. 上板前置检查（必须先做）

参考 `hardware/docs/baseline.md` §4.3/§6.2 与
`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md`：

1. 确认 P4 板卡为 WT01P4C5-S1-N16R32（16 MB flash / 32 MB PSRAM），
   USB 口为 Espressif USB-JTAG/serial 或 CH343；`Get-PnpDevice` 应出现
   `VID_303A` 或 `VID_1A86`。
2. 确认摄像头模块型号与 J4 的 22P FPC 针序、pin1 方向、2-lane 差分对极性；
   **不要**在未核对前把 GPIO50/51 猜成 RESET/PWDN/MCLK。
3. 确认模块供电 3.3 V、MCLK 来源（模块自带 24 MHz 晶振或 P4 输出）、
   RESET/PWDN 有效电平；必要时先用示波器/万用表测 J4。
4. 确认 I2C：GPIO6=SDA、GPIO7=SCL，SCCB 地址 0x3C；总线上应有上拉。
5. 确认 UART0：GPIO37 TX、GPIO38 RX，3.3 V TTL；不要占用 J2-23 PWR_CTRL。

本工程当前把 `reset_pin/pwdn_pin/xclk_pin` 都设为 `-1`，这是**故意**的：
在 J4 映射未确认时不猜引脚。若模块需要 P4 提供 MCLK 或复位，必须先完成
针序核对并修改 `camera_start_stream()`，否则 `ov5645_detect()` 会失败并打印
`CAMERA_RESULT status=FAIL stage=sensor_start`。

## 6. 烧录与抓图

```powershell
# 先确认端口，例如 COM12
python -m serial.tools.list_ports -v

cd 'E:\Industrial monitoring\esp32p4\camera'
idf.py --no-ccache -p COM12 flash monitor
```

如果只需要抓图，不要开 `monitor`（它会占用端口）：

```powershell
python 'E:\Industrial monitoring\esp32p4\camera\tools\capture_serial.py' `
  --port COM12 --baud 921600 --out 'E:\Industrial monitoring\esp32p4\camera\samples' --count 10 --timeout 180
```

退出码：`0` 成功保存并 CRC 校验 10 张；`2` 设备报告 `CAMERA_RESULT status=FAIL`；
`3` 超时/不足 10 张；`4` 串口错误。系统 Python 若没有 pyserial，先
`python -m pip install pyserial`，或使用 IDF 的 Python。

## 7. 验收口径

| 验收项 | 本仓库状态 | 证据 |
|---|---|---|
| 固件可 clean build | **通过** | `05_clean_build_idf5.4.4.txt` |
| 主机工具协议单测 | **通过**（3/3） | `04_host_tool_tests.txt` |
| 连续采集 10 张可用 JPEG | **BLOCKED**（无板/无摄像头） | 无实机样张 |
| 5 分钟无丢帧/崩溃 | **BLOCKED** | 无实机串口日志 |
| 实际 FPS / 内存占用 | **BLOCKED** | 固件会打印，但未上板 |
| 与硬件接口资料一致 | **资料级核对**；J4/OV5645 兼容性 UNVERIFIED | `hardware/docs/baseline.md` |

只有在上板后拿到 `CAMERA_RESULT status=PASS samples=10 soak_frames>0
fps=... dropped=0` 与 10 个 CRC 正确的 JPEG，才能把后三项改为通过。
本仓库不会预置伪造样张或伪造 FPS。

## 8. 已知限制

- `CONFIG_ESP_CONSOLE_UART_BAUDRATE` 在 5.3.1 不是 prompt 符号，defaults 里
  设置无效；bootloader 仍 115200，app 运行时改 921600。
- 5.3.1 的 bootloader 拒绝 rev v1.3，必须 5.4.4。
- `esp_cam_sensor` 2.7.0 的 `driver_spi/spi_slave.c` 使用 IDF 5.4+ HAL 符号；
  在 5.3.1 上必须关闭 `CONFIG_CAM_CTRL_SPI_ENABLE`。
- 样张阶段 UART 发送会阻塞主任务，CSI 继续 DMA；若 3 个帧缓冲都被占满，
  驱动会使用内部 backup buffer，该帧不会触发完成回调，会计入
  `s_no_free_buffer`（soak 结果中的 `dropped`）。这是真实丢帧，不应隐藏。