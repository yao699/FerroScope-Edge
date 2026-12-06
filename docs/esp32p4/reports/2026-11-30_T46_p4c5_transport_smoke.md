# T46 — P4/C5 UART 与 Wi-Fi/MQTT 传输链路预研

- 日期：2026-11-30
- 负责人：p4_agent
- 任务/attempt：t46 / `31c568c2-0a15-4cb5-a933-8d1fb7ad73e1`
- 结论：**BUILD_PASSED；硬件链路 UNVERIFIED；BLOCKED: C5 not accessible**
- 明确未做：P4↔C5 UART 端到端、C5 Wi-Fi 关联、C5 MQTT publish/subscribe、P4 串口回环。
- 明确不是：VERIFIED、HARDWARE_TESTED、端到端通过。

## 1. Preflight

- 任务板：t46 依赖 t14/t16 的通信预研；未 claim t19，未触碰光电/其他域。
- 现有成果：`esp32p4/` 已有 T03 PSRAM 与已取消的 camera 工程；`esp32p4/comm/` 为本任务新建。
- 文件范围：仅 `esp32p4/comm/**`、`docs/esp32p4/**`；未改根文档、K230、hardware、algorithm。
- 复用：ESP-IDF 官方 UART/event/Wi-Fi/MQTT API；未引入第三方协议库。
- 硬件事实（资料级，DRAFT）：P4 UART0 GPIO37/38 保留；P4 UART1 候选 GPIO10/11；C5 UART0 GPIO11/12 为 J7 调试口，C5 UART1 用 GPIO matrix 映射到 GPIO27/26；P4/C5 之间无文档化板内 UART。J2 接线未批准、未连接。

## 2. 交付物

| 交付物 | 说明 |
|---|---|
| `esp32p4/comm/p4_uart_smoke/` | P4 UART1 发送/回复校验、超时与 RTT 统计 |
| `esp32p4/comm/c5_mqtt_smoke/` | C5 UART1 回复 + Wi-Fi + MQTT telemetry/cmd 转发 |
| `esp32p4/comm/tools/idf_build_capture.ps1` | IDF 5.4.4 构建与 SHA 证据脚本 |
| `esp32p4/comm/tools/capture_serial.py` | 带时间戳的 UTF-8 串口日志 |
| `esp32p4/comm/README.md` | 构建/接线/协议/限制 |
| `esp32p4/comm/docs/evidence/01–05` | 构建、P4 烧录、P4 启动日志 |
| 本报告 | `docs/esp32p4/reports/2026-11-30_T46_p4c5_transport_smoke.md` |

## 3. 构建证据（ESP-IDF 5.4.4，`--no-ccache`）

P4 `p4_uart_smoke`：

- 命令：`idf_build_capture.ps1 -ProjectPath p4_uart_smoke -Target esp32p4`（仓库内项目目录为工作目录）
- `BUILD_EXIT=0`，998 targets
- `p4_uart_smoke.bin` = 267,920 B，SHA-256 `E626CED2D977F740D6F5B4D49E478A29F8EE017BE1BF6FA106B84E244798D7D7`
- bootloader = 22,256 B，SHA-256 `7BD359C47BF8EE35B1CACA67AB098C1A3AEAF4D32DD1A683C27C4953482EF3B4`
- sdkconfig SHA-256 `FEF29B97A6645419137E64B55607FDA8B881198ED66B38009F9630E5D904E8A2`
- 证据：`esp32p4/comm/docs/evidence/01_p4_build.txt`（140,408 B）

C5 `c5_mqtt_smoke`：

- 命令：`idf_build_capture.ps1 -ProjectPath c5_mqtt_smoke -Target esp32c5 -Preview -Clean`
- `BUILD_EXIT=0`，1018 targets；CMake 行确认 `-DIDF_TARGET=esp32c5`
- `c5_mqtt_smoke.bin` = 948,112 B，SHA-256 `E1388F9E8BAA5CBA038F4E3BF33642E4C18393F40EC27BF0160C04880928436F`
- bootloader = 21,440 B，SHA-256 `5DC538E0DC586FE131B7729F61AD1A211354DF162C8A5FB617D12F4CB5ACE3B3`
- sdkconfig SHA-256 `1F1D898581FEDA42E79CFDA89853EEC4BEC437ED27C1906B423A9B4C245FA12E`
- 链接检查：`esp_mqtt_client_init`、`esp_mqtt_client_publish`、`esp_wifi_init` 均在 `build/c5_mqtt_smoke.map` 中出现。
- 证据：`esp32p4/comm/docs/evidence/02_c5_build.txt`（142,946 B，非 0 B）

### 3.1 C5 构建中的一次真实回归（已修正）

首次 C5 构建使用空 SSID 默认值，`app_main` 中的
`if (strlen(CONFIG_COMM_C5_WIFI_SSID) == 0) return;` 在编译期恒真，导致
`wifi_start()`/`mqtt_start()` 整条路径被优化掉：当时 bin 仅 189,600 B，
map 中没有 MQTT 符号。**这不是可交付的 Wi-Fi/MQTT 固件。**

修正：Kconfig 默认 SSID 改为占位符 `CHANGE_ME`（不是凭据），MQTT URI 默认
`mqtt://test.mosquitto.org:1883`，密码默认空；删除旧 `sdkconfig` 后 clean
build。最终 bin 948,112 B 且 MQTT 符号存在。部署时必须在本机 sdkconfig 中
覆盖 SSID/密码，禁止提交真实凭据。

## 4. P4 烧录与运行证据

- 端口：COM12（CH343，VID_1A86:PID_55D3），P4 rev v1.3。
- 命令（项目目录内）：`idf.py --no-ccache -p COM12 flash`
- `FLASH_EXIT=0`，esptool 写入 267,920 B 并 `Hash of data verified`。
- 证据：`esp32p4/comm/docs/evidence/04_p4_flash_com12.txt`（3,912 B，UTF-8）
- 启动日志：`esp32p4/comm/docs/evidence/05_p4_uart_run.txt`（4,830 B，UTF-8）
  - `ESP-ROM:esp32p4-eco2-20240710`、`chip revision: v1.3`、`SPI Flash Size : 16MB`
  - `Project name: p4_uart_smoke`、`P4_UART_SMOKE config tx_gpio=10 rx_gpio=11 baud=115200`
  - `P4_TX seq=1..12`，`tx=12 rx=0 crc_err=0 timeout=0 link=NO_RESPONSE`
  - 运行 12.172 s，未崩溃，未复位。

**串口回环结论：未执行。** 没有把 GPIO10/GPIO11 短接做本机回环，也没有
C5 对端；因此不能把 `NO_RESPONSE` 解释为链路失败或成功。本次只证明了 P4
固件可烧录、可启动、能周期性驱动 UART1 TX；P4↔C5 双向链路仍是 UNVERIFIED。

## 5. 接线（DRAFT，未获批准）

| 信号 | P4 | C5 | 备注 |
|---|---|---|---|
| UART TX | GPIO10 / J2-37 | GPIO26 / J2-12 | 交叉接 RX |
| UART RX | GPIO11 / J2-30 | GPIO27 / J2-10 | 交叉接 TX |
| GND | J2 GND | J2 GND | 必须共地 |
| 电平 | 3.3 V TTL | 3.3 V TTL | 禁止 5V |

P4 UART0 GPIO37/38 保留 console/烧录；C5 UART0 GPIO11/12（J7）保留调试。
在 hardware/Lead 按 D-004 书面批准前不得正式接线。

## 6. 未执行项 / 验收对照

| 验收项 | 状态 | 说明 |
|---|---|---|
| P4 固件构建 | PASSED | 证据 01 |
| C5 固件构建 | PASSED | 证据 02；preview target |
| P4 烧录/启动 | PASSED（本任务范围内） | 证据 04/05 |
| P4↔C5 UART 端到端 | BLOCKED / UNVERIFIED | 无 C5 串口/模块，未接线 |
| P4 串口回环 | NOT RUN | 无回环跳线；仅有 P4 TX 日志 |
| C5 Wi-Fi 关联 | BLOCKED / UNVERIFIED | C5 未烧录，无凭据 |
| C5 MQTT pub/sub | BLOCKED / UNVERIFIED | 只验证 broker TCP 可达与符号链接，无客户端运行 |
| 10 张图片 / 5 分钟采集 | N/A（D-006 已取消摄像头） | 不应在 T46 声称 |

## 7. 解除阻塞步骤

1. 按 D-004 批准并核对 J2 针序/电平后，接 P4 GPIO10/11 ↔ C5 GPIO27/26 + GND。
2. 用 J7 USB-TTL（3.3V）给 C5 烧录 `c5_mqtt_smoke`；在本机 `sdkconfig` 填真实
   SSID/密码（不提交），确认 `C5_WIFI status=CONNECTED`。
3. 同时抓 P4 COM12 与 C5 J7 日志，确认 P4 `rx>0`、`link=UP`，并在 broker 上
   订阅 `ivdp/c5/smoke/telemetry` 看到 JSON。
4. 再把该最小链路并入 t19 正式 MQTT 上传；T46 不启动 t19。

## 8. 证据清单

| 文件 | 字节 | 内容 |
|---|---:|---|
| `esp32p4/comm/docs/evidence/01_p4_build.txt` | 140,408 | P4 构建、target/version/hash |
| `esp32p4/comm/docs/evidence/02_c5_build.txt` | 142,946 | C5 构建、target/version/hash |
| `esp32p4/comm/docs/evidence/03_p4_rebuild.txt` | 138,594 | 去除 `LINE_MAX` 重定义后的 P4 重建 |
| `esp32p4/comm/docs/evidence/04_p4_flash_com12.txt` | 3,912 | COM12 烧录，exit 0，hash verified |
| `esp32p4/comm/docs/evidence/05_p4_uart_run.txt` | 4,830 | P4 启动 + 12 s TX 日志 |

所有日志为 UTF-8（无 BOM），未包含 Wi-Fi 密码、Token 或私钥。工作区未 commit。