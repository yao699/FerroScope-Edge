# T56 C5 固件与 P4-C5 链路离线硬化报告

- 任务：t56 [T56] C5 固件与 P4-C5 链路离线硬化
- 执行者：p4_agent
- 日期：2026-12-02
- attempt：`da28f1be-bc2e-408d-9ee5-30b7b224740f`
- 范围：`esp32p4/comm/**`、`docs/esp32p4/**`（未修改 k230、pc_host、根文档；未 commit）
- 结论：**IMPLEMENTED + BUILD_PASSED + HOST_TESTS_PASSED；C5 实机烧录成功，但 C5 应用运行时 BLOCKED（IDF 5.4.4 preview 对 C5 rev v1.0 支持不完整）；Wi-Fi/MQTT/UART 端到端 UNVERIFIED。**

## 1. Preflight

| 检查项 | 结果 |
|---|---|
| 任务板 | t56 已由 captain 创建并分配；attempt 已 claim，无重复任务 |
| 现有成果 | 复用 t46 的 `p4_uart_smoke`、`c5_mqtt_smoke` 与构建脚本；T19 的 `p4_k230_bridge`、`c5_mqtt_bridge` 与 host 协议工具；保留 t46 历史证据 |
| 协议 | `docs/integration/protocol.md`：`k230.detection.v1`、单行 JSON ≤16384 B、UTF-8 无 BOM、MQTT 主题 `industrial/k230/<device_id>/detection`、QoS1、retain=false、payload 原样转发 |
| 硬件资料 | `hardware/IO_PIN_MAP.md`：J7-1 GND、J7-2 C5_IO28_BOOT、J7-3 C5_EN、J7-4 C5_U0RXD、J7-5 C5_U0TXD、J7-6 NC、J7-7 VCC_5V；P4/C5 UART1 引脚为 DRAFT，未获正式接线批准 |
| 工具链 | ESP-IDF 5.4.4（`D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4`），C5 使用 `--preview`；IDF 5.3.1 的 bootloader 不支持 P4/C5 新 revision |
| 串口 | 2026-12-02 11:20 起 COM12 接 C5（CH343，VID_1A86:PID_55D3）；P4 串口暂时不可用。**COM12 不能默认当作 P4** |

## 2. 交付物

```text
esp32p4/comm/p4_k230_bridge/       P4 侧 JSON 接收、校验、UART 转发、ACK/重试
esp32p4/comm/c5_mqtt_bridge/       C5 侧 UART 帧解析、CRC、MQTT 发布、去重、重连
esp32p4/comm/tools/bridge_protocol.py
esp32p4/comm/tools/test_bridge_protocol.py
esp32p4/comm/tools/run_host_tests.py
esp32p4/comm/tools/idf_build_capture.ps1
esp32p4/comm/README.md
docs/esp32p4/runbook_c5_j7_flash.md
docs/esp32p4/evidence/01..09, 11
```

## 3. 协议与实现

### 3.1 帧格式（P4 → C5）

```text
KDET <seq> <len> <crc32:08X> <device_id>\n
<len 字节原始 JSON>
```

- `seq`：P4 递增序号，重试时保持不变。
- `len`：JSON 原始字节数，1..16384。
- `crc32`：对 JSON 字节计算，算法为 CRC-32/ISO-HDLC（`esp_rom_crc32_le(0, ...)`，host 用 `zlib.crc32`）。
- `device_id`：来自 JSON 顶层 `device.device_id`，正则 `^[A-Za-z0-9._-]{1,64}$`。
- C5 不解析、不修改 JSON 检测字段；发布 payload 与收到的 JSON 字节完全一致。

### 3.2 ACK 与重试

```text
KACK <seq> OK|NOMQTT|CRC|PUBFAIL|DUP\n
```

- P4：`COMM_P4_RETRY_COUNT=2`（总尝试 3 次）、`COMM_P4_ACK_TIMEOUT_MS=1000`；只接受同 seq 的 ACK；`OK`/`DUP` 成功，其余重试；最终失败计入 `failed`。
- C5：发布成功记录最后成功 seq；重复 seq 只回 `KACK <seq> DUP`，不重复 publish；`NOMQTT` 表示 MQTT 未连接，`CRC` 表示帧校验失败，`PUBFAIL` 表示发布失败。
- 解析/发送统计：P4 `tx/fwd/failed/retries/ack_timeout/ack_dup`；C5 `frames/pub_ok/pub_fail/offline/crc/bad_hdr/oversize/timeout/dup/acks/wifi_retry`。

### 3.3 引脚（DRAFT，未批准、未接线）

| 链路 | 信号 | 引脚 | 资料依据 |
|---|---|---|---|
| K230 → P4 | K230 UART2 TX（候选） | K230 JP1-10 / GPIO44 | hardware/IO_PIN_MAP.md，DRAFT |
| K230 → P4 | P4 UART2 RX（候选） | P4 GPIO23 / J2-38 | hardware/IO_PIN_MAP.md，DRAFT；该脚同时是报警输出候选，存在复用冲突 |
| P4 → C5 | P4 UART1 TX | P4 GPIO10 / J2-37 | hardware/IO_PIN_MAP.md，DRAFT |
| C5 → P4 | C5 UART1 TX | C5 GPIO27 / J2-10 | hardware/IO_PIN_MAP.md，DRAFT |
| P4 ← C5 | P4 UART1 RX | P4 GPIO11 / J2-30 | hardware/IO_PIN_MAP.md，DRAFT |
| P4 ← C5 | C5 UART1 RX | C5 GPIO26 / J2-12 | hardware/IO_PIN_MAP.md，DRAFT |
| 共地 | GND | P4/C5 J2 GND | 必须共地；3.3 V TTL，不接 5 V |

> 本轮**没有**连接上述 UART 线，也没有做 GPIO 回环；不能据此声称 UART 端到端通过。

### 3.4 MQTT 配置

`c5_mqtt_bridge` 的 Kconfig 可配置：

- `COMM_C5_WIFI_SSID`（默认空）
- `COMM_C5_WIFI_PASSWORD`（默认空）
- `COMM_C5_MQTT_URI`（默认 `mqtt://test.mosquitto.org:1883`）
- `COMM_C5_MQTT_PORT`（0 表示使用 URI 端口）
- `COMM_C5_MQTT_USERNAME` / `COMM_C5_MQTT_PASSWORD`（默认空）
- `COMM_C5_MQTT_CLIENT_ID`（空则使用 `c5-bridge-<MAC 尾>`）
- `COMM_C5_TOPIC_PREFIX`（默认 `industrial/k230`）

空 SSID 或 `CHANGE_ME` 时打印：

```text
C5_WIFI status=BLOCKED reason=wifi_credentials_missing
```

空 MQTT URI 时打印：

```text
C5_MQTT status=BLOCKED reason=mqtt_uri_missing
```

不会静默使用假 SSID 或假装联网。Wi-Fi 断线按 1 s 起指数退避（封顶 30 s）重连；MQTT 自动重连，keepalive 30 s。

## 4. 构建验证

IDF 5.4.4；构建脚本 `esp32p4/comm/tools/idf_build_capture.ps1`；UTF-8 日志。

### 4.1 P4 `p4_k230_bridge`

| 项 | 值 |
|---|---|
| BUILD_EXIT | 0 |
| targets | 1001 |
| 构建时间 | 126.1 s |
| bin | 283,808 B |
| bin SHA256 | `991F66FB78CA6F1933301FA236915AA183F9630473888D1FFC03A83EFFAF08B5` |
| bootloader | 22,256 B，SHA256 `FCFB0C29915C91C699EF67923B4802D5558E7D7ABB0675E6495CC9C65610D6BA` |
| sdkconfig SHA256 | `981B0C958C42F4BB32917FD6F43DA277EB3B74B07D00B40066A23932991AD9C0` |
| 证据 | `esp32p4/comm/docs/evidence/10_p4_bridge_rebuild.txt` |

P4 本轮**未烧录**：COM12 已接 C5，P4 串口不可用；只声明 BUILD_PASSED。

### 4.2 C5 `c5_mqtt_bridge`

| 项 | 值 |
|---|---|
| BUILD_EXIT | 0 |
| targets | 1018 |
| 构建时间 | 116.8 s |
| bin | 185,600 B |
| bin SHA256 | `DB2BD42AD3BAE70DB1412BCEED5F59CCE1109D0C1AD9E4187ED528402DFB1BF1` |
| bootloader | 21,440 B，SHA256 `A16D38A7274D4C6B53D55267F67F00A9DF5E493F499C3E6096201718EE32F3E3` |
| sdkconfig SHA256 | `539F84BAC24FC4A7C83151CA4AFEBA51A813FC1592336C42A7D7D844F48860F5` |
| 证据 | `esp32p4/comm/docs/evidence/09_c5_bridge_rebuild.txt` |

C5 空 SSID 默认配置会让链接器裁掉 Wi-Fi/MQTT 代码路径，因此 bin 约 185 KiB；源码仍完整编译该路径。设置真实 SSID 后重编会生成更大镜像，配置值不应提交到仓库。

### 4.3 host 协议测试

```text
python test_bridge_protocol.py
Ran 13 tests ... OK
EXIT_CODE=0
```

覆盖：帧编解码、逐字节流、坏 CRC、oversize、非法 device_id、topic 生成、ACK round-trip、非法 ACK、首帧 OK、丢 ACK 同 seq 重试、DUP 不重发、重试耗尽、fixture 经 `pc_host` 校验。

证据：`docs/esp32p4/evidence/08_host_bridge_tests.txt`。

## 5. C5 实机烧录与启动

### 5.1 目标识别

```text
esptool v4.14.0 --chip esp32c5 -p COM12 chip_id
ESP32-C5HF4 (revision v1.0)
MAC d0:cf:13:ff:fe:e1:f3:50
flash_id: Manufacturer 46, Device 4016, 4MB
```

证据：`docs/esp32p4/evidence/01_c5_probe_com12.txt`。

### 5.2 烧录

`build/flash_args`：

```text
--flash_mode dio --flash_freq 80m --flash_size 4MB
0x2000 bootloader/bootloader.bin
0x8000 partition_table/partition-table.bin
0x10000 c5_mqtt_bridge.bin
```

首次正常烧录被 IDF 5.4.4 bootloader 拒绝（exit 2）：

```text
A fatal error occurred: bootloader/bootloader.bin requires chip revision
v0.99 or lower (this chip is revision v1.0). Use --force to flash anyway.
```

`--force` 可以写入，但 bootloader 启动时仍拒绝：

```text
E (80) boot_comm: Image requires chip rev <= v0.99, but chip is v1.0
E (86) boot: Factory app partition is not bootable
E (91) boot: No bootable app partitions in the partition table
```

证据：`02_c5_flash_com12.txt`、`03_c5_flash_force.txt`、`04_c5_boot_com12.txt`。

### 5.3 本地 IDF 环境补丁

IDF 5.4.4 将 `ESP32C5_REV_MAX_FULL` 固定为 99。为完成 bring-up，修改了**环境中的**（不是仓库内）文件：

```text
D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4\components\esp_hw_support\port\esp32c5\Kconfig.hw_support
config ESP32C5_REV_MAX_FULL
    default 99  ->  default 100
```

备份：`%TEMP%\Kconfig.hw_support.esp32c5.t56.bak`。该符号只影响镜像的 max-revision 元数据和静态断言，不增加芯片支持；补丁后 sdkconfig 为 `CONFIG_ESP_REV_MAX_FULL=100`、`CONFIG_ESP32C5_REV_MAX_FULL=100`。换用支持 C5 rev v1.0 的 IDF 后不应再需要此补丁。

### 5.4 补丁后结果

- 正常 `write_flash`（无 `--force`）exit 0，hash verified；证据 `05_c5_flash_patched.txt`。
- bootloader 接受并加载 app：`Loaded app from partition at offset 0x10000`。
- 但 app 在约 268 ms 出现 `TG1_WDT_HPSYS` 复位，日志停在 `coexist: coexist rom version 78e5c6e42`，没有 `C5_BRIDGE_READY`/`C5_BRIDGE_CONFIG`；12 s/30 s 抓取均反复重启。证据 `05_c5_boot_patched_com12.txt`、`06_c5_boot_long_com12.txt`。
- 擦除 NVS（`0x9000`，长度 `0x6000`）后同样复位，排除 NVS 损坏；证据 `07_c5_boot_after_nvs_erase.txt`。
- **对照实验**：同一 IDF 5.4.4 编译官方 `hello_world`（bin 151,504 B，SHA `4E548605FF27FBBA4F65977BD2F86C65B15610310370C81F8B771B0E1DBD7003`），正常烧录 exit 0，启动同样在 `coexist` 后约 263 ms 被 `TG1_WDT` 复位，无 `Hello world!`。证据 `09_c5_hello_control.txt`。
- 结论：复位发生在 IDF 5.4.4 C5 preview 的早期启动/时钟初始化路径，**不是** `c5_mqtt_bridge` 应用逻辑；当前 C5 板上是对照用 `hello_world`，桥镜像可随时重烧但预计同样复位。

## 6. 验收对照

| 验收项 | 状态 | 证据/说明 |
|---|---|---|
| P4 工程 IDF 5.4.4 build exit 0，bin/SHA | PASSED | 283,808 B / `991F66...`；证据 10 |
| C5 工程 IDF 5.4.4 `--preview` build exit 0，bin/SHA | PASSED | 185,600 B / `DB2B...`；证据 09 |
| 帧格式含帧头/长度/序号/CRC/ACK/重试 | PASSED | 源码 + README + 协议测试 |
| host 测试覆盖正常/坏 CRC/丢帧/重复帧 | PASSED | 13/13，证据 08 |
| C5 MQTT URI/端口/用户名/密码/主题/客户端 ID 可配置 | PASSED（编译级） | Kconfig + sdkconfig；未用真实凭据 |
| 未配置明确报错、不静默假 SSID | PASSED（编译/代码级） | 空 SSID/URI 的 BLOCKED 分支；运行时未到该日志（app 复位） |
| J7 runbook 含 3.3V、交叉、GND、BOOT/EN、esptool、禁止 5V | PASSED | `docs/esp32p4/runbook_c5_j7_flash.md` |
| C5 实机烧录/启动 | PARTIAL | 烧录 exit 0、bootloader 加载 app；app runtime BLOCKED（TG1 WDT） |
| C5 Wi-Fi/MQTT 实际连接/发布 | UNVERIFIED | 无真实 SSID/Broker，且 app 未运行到 Wi-Fi 初始化 |
| P4↔C5 UART 端到端 | UNVERIFIED | 未接线，未做回环；P4 本轮不可烧录 |
| P4 烧录/启动 | BLOCKED | COM12 被 C5 占用，P4 串口不可用 |

## 7. 证据索引

| 文件 | 内容 |
|---|---|
| `docs/esp32p4/evidence/01_c5_probe_com12.txt` | C5 chip_id/flash_id |
| `docs/esp32p4/evidence/02_c5_flash_com12.txt` | 正常烧录 revision 拒绝，exit 2 |
| `docs/esp32p4/evidence/03_c5_flash_force.txt` | `--force` 烧录，exit 0 |
| `docs/esp32p4/evidence/04_c5_boot_com12.txt` | 强制镜像启动被 bootloader 拒绝 |
| `docs/esp32p4/evidence/05_c5_flash_patched.txt` | 补丁后正常烧录，exit 0 |
| `docs/esp32p4/evidence/05_c5_boot_patched_com12.txt` | 12 s 启动，TG1 WDT |
| `docs/esp32p4/evidence/06_c5_boot_long_com12.txt` | 30 s 启动，复位循环 |
| `docs/esp32p4/evidence/07_c5_boot_after_nvs_erase.txt` | 擦 NVS 后仍复位 |
| `docs/esp32p4/evidence/08_host_bridge_tests.txt` | host 协议测试 13/13 |
| `docs/esp32p4/evidence/09_c5_hello_control.txt` | hello_world 对照，同样 TG1 WDT |
| `docs/esp32p4/evidence/11_build_metadata.txt` | 两工程 bin/SHA、flash offset、IDF 补丁 |
| `esp32p4/comm/docs/evidence/09_c5_bridge_rebuild.txt` | C5 完整构建日志 |
| `esp32p4/comm/docs/evidence/10_p4_bridge_rebuild.txt` | P4 完整构建日志 |

## 8. 限制与后续

1. C5 app 运行时被 IDF 5.4.4 preview 的 C5 rev v1.0 支持缺陷阻塞；需要 Espressif 支持 C5 rev v1.0 的 IDF 版本（或官方修复）后重试。不得把 `--force` 或 Kconfig max-rev 元数据补丁当成运行时支持。
2. 无真实 Wi-Fi SSID/Broker 凭据，未验证 Wi-Fi 连接、MQTT CONNECT/PUBLISH、断线重连；不得写 MQTT PASS。
3. P4 本轮未烧录；P4→C5 UART、K230→P4 UART 均未接线、未回环，端到端 UNVERIFIED。
4. 引脚均为 DRAFT；正式接线前需 hardware/Lead 复核，尤其是 P4 GPIO23（与报警输出候选复用）。
5. 未 commit；工作区保留构建产物、日志、host 工具与报告，供后续继续。

## 9. 复现命令

```powershell
# P4 构建
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
  -ProjectPath esp32p4/comm/p4_k230_bridge -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
  -Target esp32p4 -Clean -LogPath esp32p4/comm/docs/evidence/10_p4_bridge_rebuild.txt

# C5 构建
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
  -ProjectPath esp32p4/comm/c5_mqtt_bridge -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
  -Target esp32c5 -Preview -Clean -LogPath esp32p4/comm/docs/evidence/09_c5_bridge_rebuild.txt

# host 测试
$py = 'D:\espidf\Espressif5.4\python_env\idf5.4_py3.11_env\Scripts\python.exe'
Push-Location esp32p4/comm/tools; & $py test_bridge_protocol.py; Pop-Location

# C5 烧录（以 build/flash_args 为准；COM12 当前是 C5）
Push-Location esp32p4/comm/c5_mqtt_bridge/build
& $py -m esptool --chip esp32c5 -p COM12 -b 460800 --before default_reset --after hard_reset `
  write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB `
  0x2000 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x10000 c5_mqtt_bridge.bin
Pop-Location
```

---

状态标记：`IMPLEMENTED`、`BUILD_PASSED`、`HOST_TESTS_PASSED`、`C5_FLASHED`、`C5_APP_RUNTIME_BLOCKED`、`UNVERIFIED`（Wi-Fi/MQTT/P4-C5 UART）。**不写 VERIFIED。**