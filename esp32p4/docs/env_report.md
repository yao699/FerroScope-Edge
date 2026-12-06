# T03 ESP32-P4 开发环境、工程骨架与 PSRAM 测试报告

- 日期：2026-11-24
- 负责人：`p4_agent`
- 任务：`t3 [T03] ESP32-P4 开发环境、工程骨架与 PSRAM 测试`
- attempt：`a87f9af8-2b18-4473-9d6d-e42591a98663`
- 文件范围：`esp32p4/**`、`docs/esp32p4/**`（其余目录只读）
- **总状态：`BUILD_PASSED; BLOCKED: no P4 board`**
- 说明：本报告不把任何未执行的硬件测试写成通过；全文不使用 `VERIFIED` 描述本任务。
- 约定：除特别注明外，本报告中的文件路径均相对仓库根 `E:\Industrial monitoring`。

## 1. 结论摘要

| 验收项 | 结果 | 依据 |
|---|---|---|
| ESP-IDF + `esp32p4` target 可用 | **通过** | 官方 `hello_world` clean build，exit 0 |
| `idf.py build` 成功 | **通过** | `psram_test` clean build，962 targets，exit 0 |
| 工程可 clean build | **通过** | `fullclean` + 全量构建 88.7 s，exit 0 |
| PSRAM 容量与板卡标称一致/解释差异 | **BLOCKED** | 固件会打印并比对 16/32 MiB，但无板卡，未获得运行时值 |
| 10 分钟 PSRAM 压力测试无错误 | **BLOCKED** | 600 s 压力测试已实现并编译进固件，未在硬件上执行 |
| 启动日志 | **BLOCKED** | 主机无 P4 板卡，`idf.py flash` exit 2；无任何串口启动日志 |
| 引脚依据硬件资料 | **通过（资料级）** | UART0 GPIO37/38 有 IDF 与硬件文档双重依据；固件不驱动 GPIO；PSRAM 无外部引脚 |

**因此 T03 只能以构建/台架证据收口，硬件验收项保持 `BLOCKED/UNVERIFIED`，等待用户接入
P4 板卡后补测。** 这一点已由 Lead 在 2026-11-24 治理裁决中确认（D-005/AGENTS §2）。

## 2. Preflight（AGENTS §1）

| 检查项 | 结果 |
|---|---|
| 任务板 | `t3` 由本 attempt 认领；依赖 `t1`（仓库骨架）、`t2`（硬件基线）均已完成 |
| 已有成果 | 仓库内无既有 `esp32p4` 固件工程；`esp32p4/hello_world` 为本次从 IDF 官方示例复制；无重复的 PSRAM 测试实现 |
| 复用判断 | 复用 IDF 官方 `hello_world` 验证工具链；PSRAM 测试没有可直接复用的官方 10 分钟压力+带宽示例，故基于 IDF 公共 API（`esp_psram`、`esp_heap_caps`、`esp_cache`、`esp_timer`）编写薄封装，未引入第三方库 |
| 范围确认 | 只写 `esp32p4/**` 与 `docs/esp32p4/**`；`hardware/**` 只读引用引脚资料；不启动 T06 |
| 冲突检查 | 认领时无其他任务声明 `esp32p4/**` 写入；`git status` 中其他 Agent 的未跟踪文件未触碰；本任务未提交 git，避免与并行工作冲突 |
| 文档依据 | `hardware/docs/baseline.md`、`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md`（均标注 DRAFT/UNVERIFIED）、`PROJECT_PLAN.md`、`AGENTS.md`、`AI_Agent_Constitution.md` |

## 3. 主机与工具链环境

原始采集：`esp32p4/docs/evidence/03_env_facts.txt`（2026-11-24 12:10:27 +08:00）。

| 项目 | 实测值 |
|---|---|
| 主机 | Windows 11 Home China build 26200，AMD64 |
| Shell | Windows PowerShell 5.1.26100.9818（不是 PowerShell 7） |
| `IDF_PATH` | `D:\espidf\Espressif\frameworks\esp-idf-v5.3.1` |
| IDF 版本 | ESP-IDF v5.3.1（`idf.py` 报 `v5.3.1-dirty`）；项目仓库 git HEAD `7b6d3f2553a65786849b0dea3d63c4b1c07cf8d7`，branch `main` |
| `IDF_TOOLS_PATH` | `D:\espidf\Espressif5.4` |
| `IDF_PYTHON_ENV_PATH` | `D:\espidf\Espressif5.4\python_env\idf5.3_py3.11_env` |
| Python | 3.11.15 |
| 交叉编译器 | `riscv32-esp-elf-gcc` 13.2.0（crosstool-NG `esp-13.2.0_20240530`） |
| CMake / Ninja | 3.24.0 / 1.11.1 |
| esptool | 4.11.0 |

### 3.1 为什么用 v5.3.1 而不是 v5.4

主机上另有一套 `D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4`。其 `export.ps1` 退出码 1：

```
ERROR: ESP-IDF Python virtual environment not found. Please run the install script to set it up before proceeding.
```

且 `D:\espidf\Espressif5.4\python_env\idf5.4_py3.11_env` 不存在（`python_env_present=False`）。
因此 5.4 **不可用**；本机 `IDF_TOOLS_PATH` 指向 `Espressif5.4` 只是工具/Python 环境的安装根，
实际使用的框架与 Python 环境分别是 `esp-idf-v5.3.1` 和 `idf5.3_py3.11_env`（见上表）。
证据：`esp32p4/docs/evidence/02_idf54_unavailable.txt`。

### 3.2 本机特有坑与规避

1. **ccache 路径乱码**：Windows 用户名含非 ASCII 字符，ccache 把
   `C:\Users\小妖\AppData\Local\ccache` 按 GBK 解码成 `C:\Users\Ð¡Ñý\...`，报
   `ccache: error: Failed to create directory ... Permission denied`。
   `-DCCACHE_ENABLE=OFF` 无效（CMakeCache 仍为 `UNINITIALIZED=1`）；统一使用
   `idf.py --no-ccache`。
2. **控制台编码**：idf.py 的 Python stdout 默认 GBK，遇非 GBK 字符报
   `UnicodeEncodeError: 'gbk' codec can't encode character '\xd0'`；构建脚本先
   `chcp 65001` 并设置 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8`。
3. **路径含空格**：仓库路径 `E:\Industrial monitoring` 含空格，`idf.py -C <含空格路径>`
   会被 PowerShell 拆参数并报 `Project directory E:\Industrial does not exist`；必须先
   `Set-Location` 进工程目录再执行 idf.py。
4. **PowerShell 5.1 兼容**：`$PSScriptRoot` 在 param 默认值求值阶段为空；
   `Split-Path -LeafBase` 是 PS7 专有。脚本均已改为 body 内解析与
   `[System.IO.Path]::GetFileNameWithoutExtension()`，并统一用 .NET UTF-8（无 BOM）写日志，
   避免 `Tee-Object`（UTF-16LE）与 `Set-Content`（ANSI）混用产生含 NUL 的“二进制”日志。

## 4. 工程骨架

```
esp32p4/
├── README.md
├── hello_world/                 IDF 官方示例（target esp32p4，验证工具链）
├── psram_test/
│   ├── CMakeLists.txt
│   ├── sdkconfig.defaults
│   ├── README.md
│   └── main/
│       ├── CMakeLists.txt
│       ├── Kconfig.projbuild    PSRAM_TEST_* 三个选项
│       └── psram_test.c         577 行
├── scripts/
│   ├── build.ps1
│   ├── flash_and_capture.ps1
│   └── capture_serial.py
└── docs/
    ├── env_report.md            本文件
    └── evidence/                原始证据（全部 UTF-8 无 BOM、NUL=0）
```

### 4.1 配置（`psram_test/sdkconfig.defaults` + 生成的 `sdkconfig`）

| 配置 | 值 | 说明 |
|---|---|---|
| `CONFIG_IDF_TARGET` | `esp32p4` | RISC-V 32-bit，双核 |
| `CONFIG_ESPTOOLPY_FLASHSIZE` | `16MB` | 两种核心板均为 16 MB Flash |
| `CONFIG_SPIRAM` | `y` | 启用 PSRAM |
| `CONFIG_SPIRAM_MODE_HEX` | `y` | 封装内 16-line HEX PSRAM |
| `CONFIG_IDF_EXPERIMENTAL_FEATURES` | `y` | 200 MHz 选项的前置条件 |
| `CONFIG_SPIRAM_SPEED` | `200` MHz | P4 上仍属 experimental；失败时回退 20 MHz 复测 |
| `CONFIG_SPIRAM_BOOT_INIT` | `y` | 启动阶段初始化并做 ROM memtest |
| `CONFIG_SPIRAM_USE_MALLOC` | `y` | PSRAM 纳入 heap_caps |
| `CONFIG_SPIRAM_MEMTEST` | `y` | bootloader 阶段先做一次全量内存测试 |
| `CONFIG_ESP_CONSOLE_UART_DEFAULT` / `UART_NUM` | `y` / `0` | UART0 控制台 |
| `CONFIG_ESP_CONSOLE_UART_BAUDRATE` | `115200` | 8N1 |
| `CONFIG_COMPILER_OPTIMIZATION_PERF` | `y` | -O2，带宽数据更有意义 |
| `CONFIG_ESP_MAIN_TASK_STACK_SIZE` | `8192` | 日志与测试调用余量 |
| `CONFIG_PSRAM_TEST_STRESS_SECONDS` | `600` | 10 分钟压力测试 |
| `CONFIG_PSRAM_TEST_BLOCK_KB` | `256` | 压力测试块大小 |
| `CONFIG_PSRAM_TEST_BANDWIDTH_KB` | `4096` | 带宽测试单缓冲区 4 MiB |

说明：ESP32-P4 的 C 头文件不提供 `CONFIG_SPIRAM_ECC_ENABLE`，源码中原有的引用已删除；
`sdkconfig.defaults` 中的同名行也已清理。清理后执行 `idf.py --no-ccache reconfigure`
（exit 0），`sdkconfig` SHA256 前后均为
`A483501FE5D05D8DB037F356CA502D8305B03750FB2E26413B542088486BEA76`，未改变配置与镜像。

## 5. 测试固件设计

`main/psram_test.c` 的流程与判定：

1. **环境报告** `log_environment()`
   - 芯片：`esp_chip_info()` 打印 model/revision/cores/features；
   - Flash：`esp_flash_get_size(NULL, &size)`；
   - PSRAM：`esp_psram_is_initialized()`、`esp_psram_get_size()` 物理容量，
     `heap_caps_get_total_size/free_size/largest_free_block(MALLOC_CAP_SPIRAM)`；
   - 板型匹配：16 MiB → `WT01P4C5-S1-N16R16`，32 MiB → `-N16R32`，其他值告警；
   - 机器可读行：`PSRAM_INFO:initialized=...;physical_bytes=...;...`。
2. **容量与寻址** `test_capacity_and_addressing()`
   - 取最大连续 PSRAM 块，按 4 KiB 页写 `0x5A5A0000 ^ page`，逐页回读；
   - 目的：发现地址镜像、死页、容量虚标；失败会打印前 8 个不匹配页。
3. **数据模式** `test_data_patterns()`
   - 1 MiB 缓冲区（不足时缩小）依次写/读 `0x00`、`0xFF`、`0x55`、`0xAA`、
     递增字节、地址相关模式；另做 64 KiB walking-one；
   - 写后 `esp_cache_msync(C2M | INVALIDATE)`，读前 `M2C`，避免 cache 掩盖物理错误。
4. **带宽** `test_bandwidth()`
   - 两个 4 MiB 缓冲区（按最大空闲块自动缩小），memset、checksum 读、memcpy 各 3 轮；
   - 计时含 cache 同步开销；`bytes / µs` 即十进制 MB/s；输出平均值与最好值。
5. **稳定性** `test_stability()`
   - 默认 256 KiB 块，持续写 address-xor 模式并全量校验 600 s；
   - 每 10 s 打印 `elapsed / iterations / verified MiB / errors / cache_errors`；
   - 结束前暂停 100 ms 并 invalidate 后复验最后一轮数据（retention）；
   - 输出 `PSRAM_STRESS_RESULT:...;status=PASS|FAIL`。
6. **总判定**：`capacity_ok && patterns_ok && bandwidth_ok && stability_ok` 才输出
   `PSRAM_SUMMARY:...;status=PASS` 与 `PSRAM_TEST_DONE status=PASS`；否则 `FAIL`。

固件不使用任何硬编码 GPIO；控制台由 IDF 的 UART0 默认引脚驱动。PSRAM 为封装内
16-line HEX，无外部引脚可接。

## 6. 构建证据

### 6.1 hello_world（工具链/target 验证）

命令（工程目录内）：

```powershell
. D:\espidf\Espressif\frameworks\esp-idf-v5.3.1\export.ps1
cd esp32p4\hello_world
idf.py --no-ccache fullclean
idf.py --no-ccache build
```

结果：`FULLCLEAN_EXIT=0`，`BUILD_EXIT=0`，959 targets，88.8 s，
`hello_world.bin` = 196224 B（0x2fe80），SHA256
`DA89D994B2940C35CB6C9A7FFCF686E9EBF01663D006E0646BACB68406711B64`。
该示例默认 2 MB Flash 分区，仅用于验证 target，不作为最终固件。

证据：`esp32p4/docs/evidence/01_hello_world_clean_build.txt`。

### 6.2 psram_test clean build

命令（仓库根目录）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/build.ps1 -Clean
```

脚本内部执行 `idf.py --no-ccache fullclean` 与 `idf.py --no-ccache build`，日志 UTF-8。

结果：

- `FULLCLEAN_EXIT=0`，`BUILD_EXIT=0`，962 targets，88.7 s；
- `psram_test.bin` = 211872 B（0x33ba0），SHA256
  `4A5D1987122564064577DDBF12A894FED772C45553E95E717564085F1426A23D`；
- app 版本 `7b6d3f2-dirty`，构建时 git HEAD
  `7b6d3f2553a65786849b0dea3d63c4b1c07cf8d7`。

证据：`esp32p4/docs/evidence/04_psram_clean_build.txt`。

### 6.3 尺寸与产物哈希

命令：`idf.py --no-ccache size`，`SIZE_EXIT=0`。

| 项目 | 数值 |
|---|---|
| Flash 总用量 | 142906 B（.text 97762 / .rodata 44648 / .appdesc 256 / .init_array 240） |
| DIRAM | 74803 B = 12.98%（余 501661 / 576464） |
| HP core RAM | 90 B（余 8102 / 8192） |
| LP RAM | 24 B（余 32744 / 32768） |
| bootloader | 21584 B（0x5450），分区余 0xbb0（12%） |
| partition-table | 3072 B |
| app 分区 | 0x100000，已用 0x33ba0，余 0xcc460（80%） |

产物：

| 文件 | 大小 | SHA256 |
|---|---|---|
| `psram_test.bin` | 211872 B | `4A5D1987122564064577DDBF12A894FED772C45553E95E717564085F1426A23D` |
| `psram_test.elf` | 4131016 B | `4C771CD64F34D080F6AC8D7BD91F0799323A8A796DA3B9E02807CA89E8242F01` |
| `bootloader.bin` | 21584 B | `AA3FFB3EECF14D02F6139B36D2AB10DE25798E76390EDD2278A2AEA7F1189997` |
| `partition-table.bin` | 3072 B | `7F00B6C042A89B15B0CAC534F82ED988CAF29278FF5700B0C511EB1B5BB7C820` |

证据：`esp32p4/docs/evidence/05_size_and_hash.txt`。

## 7. 烧录与串口探测（BLOCKED）

### 7.1 烧录尝试

首次执行 `idf.py --no-ccache flash`（未指定 `-p`）返回 `FLASH_EXIT=2`。idf.py 自动尝试
主机上所有串口（COM9/COM8/COM4/COM3/COM14/COM10），全部失败，最终 stderr：

```
No serial ports found. Connect a device, or use '-p PORT' option to set a specific port.
```

证据：`esp32p4/docs/evidence/06_flash_attempt_no_board.txt`。

### 7.2 串口枚举

`python capture_serial.py --list` 与 Windows PnP 枚举结果：

- pyserial 只列出 6 个蓝牙串口：COM10、COM14、COM3、COM4、COM8、COM9；
- `Win32_SerialPort` 六项 `Status=OK`，PNP 均为 `BTHENUM`；
- `Win32_PnPEntity` 中无 `VID_303A`（Espressif USB-JTAG/serial）或 `VID_1A86`（CH340）；
- 此前设备管理器中的 COM7/COM11（VID_303A&PID_1001）与 COM5/COM6（CH340）均为
  `CM_PROB_PHANTOM`（Code 45，当前未连接）。

结论：**主机没有可用的 ESP32-P4 板卡**，无法烧录、无法取得启动日志、无法执行
600 s 压力测试。证据：`esp32p4/docs/evidence/07_serial_probe.txt`。

### 7.3 防误烧保护

`flash_and_capture.ps1` 在调用 esptool 前检查端口存在性。用不存在的 COM99 验证：

```
Serial port COM99 does not exist on this host; refusing to flash.
GUARD_EXIT=1
```

证据：`esp32p4/docs/evidence/08_guarded_flash_refusal.txt`。该保护用于避免在无板卡时误判为
“烧录成功”，也避免对错误端口写入。

## 8. 上板复现步骤（待用户接入硬件）

1. 接入 WTDKP4C5-S1；记录核心板丝印（N16R16/N16R32）、供电方式、J8 接线；
2. J8 UART0：3.3 V TTL，TX/RX 交叉、共地，115200 8N1；**禁止 5 V 电平**；
3. `python esp32p4\scripts\capture_serial.py --list` 确认出现 Espressif/CH340 端口；
4. `powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/flash_and_capture.ps1 -Port COMx`；
5. 等待 660 s，确认日志含 `PSRAM_TEST_DONE status=PASS`；
6. 保存 `psram_run_*.txt` 与 `*_flash.txt`，在 `docs/esp32p4/reports/` 追加实机报告；
7. 若 200 MHz 下无法启动：改用 `CONFIG_SPIRAM_SPEED_20M` 复测并记录，不得直接判硬件损坏。

### 8.1 预期串口输出形态（示意，尚未采集）

以下只是代码会打印的字段示例，**不是实测日志**，不得作为证据引用：

```
I (xxx) psram_test:  chip         : ESP32-P4 (model=18, rev=..., cores=..., features=0x...)
I (xxx) psram_test:  flash        : 16777216 bytes (16 MiB)
I (xxx) psram_test:  psram init   : yes
I (xxx) psram_test:  psram size   : 16777216 bytes (16 MiB) [physical, from bootloader]
I (xxx) psram_test:  board match  : 16 MiB PSRAM -> WT01P4C5-S1-N16R16
I (xxx) psram_test:PSRAM_INFO:initialized=1;physical_bytes=16777216;...
I (xxx) psram_test:PSRAM_TEST:capacity;...;status=PASS
I (xxx) psram_test:PSRAM_TEST:patterns;...;status=PASS
I (xxx) psram_test:PSRAM_TEST:bandwidth;...;status=PASS
I (xxx) psram_test:PSRAM_STRESS_RESULT:...;status=PASS
I (xxx) psram_test:PSRAM_SUMMARY:capacity_ok=1;patterns_ok=1;bandwidth_ok=1;stability_ok=1;status=PASS
I (xxx) psram_test:PSRAM_TEST_DONE status=PASS
```

## 9. 引脚与接口依据

| 项目 | 依据 | 结论 |
|---|---|---|
| P4 UART0 TX | IDF 5.3.1 `components/soc/esp32p4/include/soc/uart_pins.h:15-16`：`U0RXD_GPIO_NUM 38`、`U0TXD_GPIO_NUM 37`；`hardware/docs/baseline.md:129/141/199`；`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md:19` | GPIO37 TX / GPIO38 RX，控制台 115200 |
| P4 J8 调试口 | `hardware/docs/baseline.md:129`（J8 = P4 UART0 调试/烧录，GPIO37 TX/GPIO38 RX） | 可用 J8 接 3.3 V USB-UART |
| BOOT | `hardware/docs/baseline.md:199`（GPIO35=BOOT） | 固件不驱动；上电勿拉低 |
| 摄像头 I2C / CAM_IO | `hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md:18/31-34`（GPIO6/7、GPIO50/51） | 固件不占用 |
| PSRAM | 封装内 16-line HEX PSRAM | 无外部引脚，无需接线 |
| 禁止项 | `hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md:20`（J2-23 PWR_CTRL） | 固件不涉及；接线时禁止当 GPIO |

注意：`hardware/docs/baseline.md:79` 的 `GPIO38/39=UART0` 属于 K230 章节，不是 P4；
P4 的 UART0 为 GPIO37/38。两者不要混用。硬件资料本身仍为 `DRAFT/UNVERIFIED`，实物接线
前需万用表/丝印核验。

## 10. 验收对照与遗留

| 验收标准 | 判定 | 说明 |
|---|---|---|
| `idf.py build` 成功且有启动日志 | **部分通过 / BLOCKED** | 构建 exit 0；启动日志因无板卡未获取 |
| PSRAM 容量与板卡标称一致或解释差异 | **BLOCKED** | 固件会在运行时打印物理容量并匹配 16/32 MiB；无运行时值 |
| 10 分钟压力测试无错误 | **BLOCKED** | 600 s 测试代码已编译；未执行 |
| 工程可 clean build | **通过** | fullclean + 全量构建，exit 0，88.7 s |
| 引脚依据硬件资料 | **通过（资料级）** | 见 §9；固件不硬编码 GPIO |

遗留工作（需用户/Lead 提供硬件后执行）：

1. 连接 P4 板卡，确认串口枚举；
2. 烧录并采集 660 s 日志，确认 `PSRAM_TEST_DONE status=PASS`；
3. 记录实际 PSRAM 容量（16 或 32 MiB）与核心板型号，回填本报告；
4. 若 200 MHz 不稳定，按 §8 回退 20 MHz 复测；
5. 完成后再考虑 T06（摄像头/推理链路），当前不启动。

## 11. 证据索引

| 文件 | 内容 | 关键结果 |
|---|---|---|
| `esp32p4/docs/evidence/01_hello_world_clean_build.txt` | hello_world fullclean + build | exit 0，959 targets，bin 196224 B |
| `esp32p4/docs/evidence/02_idf54_unavailable.txt` | IDF 5.4 export 尝试 | exit 1，Python venv 缺失 |
| `esp32p4/docs/evidence/03_env_facts.txt` | 主机/工具链事实 | IDF 5.3.1、GCC 13.2.0、Python 3.11.15 |
| `esp32p4/docs/evidence/04_psram_clean_build.txt` | psram_test fullclean + build | exit 0，962 targets，bin 211872 B |
| `esp32p4/docs/evidence/05_size_and_hash.txt` | size + 产物哈希 | Flash 142906 B，DIRAM 12.98% |
| `esp32p4/docs/evidence/06_flash_attempt_no_board.txt` | 无端口烧录尝试 | exit 2，No serial ports found |
| `esp32p4/docs/evidence/07_serial_probe.txt` | 串口/PnP 枚举 | 仅蓝牙端口，无 P4 |
| `esp32p4/docs/evidence/08_guarded_flash_refusal.txt` | COM99 防误烧 | exit 1，拒绝烧录 |

所有证据文件均为 UTF-8 无 BOM、NUL=0，可直接被 `read`/`grep` 读取。

## 12. 变更与提交状态

- 新增：`esp32p4/psram_test/**`、`esp32p4/scripts/**`、`esp32p4/README.md`、
  `esp32p4/docs/env_report.md`、`esp32p4/docs/evidence/**`、
  `docs/esp32p4/reports/2026-11-24_T03_esp32p4_env_psram.md`；
- 复制：`esp32p4/hello_world/**`（IDF 官方示例）；
- 未修改：`hardware/**`、`algorithm/**`、`k230/**`、`pc_host/**`、根文档；
- 未提交 git：本轮改动保留在工作区，交由 Lead 审阅/统一提交，避免与并行任务冲突。