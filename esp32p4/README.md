# esp32p4 — ESP32-P4 固件工作区

本目录是双平台项目的 ESP32-P4 侧固件根目录，归属 `p4_agent`，文件范围为 `esp32p4/**`。
当前对应任务 **T03：ESP32-P4 开发环境、工程骨架与 PSRAM 测试**。

## 当前状态（2026-11-24）

| 项目 | 状态 | 证据 |
|---|---|---|
| ESP-IDF v5.3.1 + esp32p4 target 可用 | `BUILD_PASSED` | `docs/evidence/01_hello_world_clean_build.txt` |
| `hello_world` clean build | `BUILD_PASSED`，959 targets，88.8 s，bin 196224 B | 同上 |
| `psram_test` clean build | `BUILD_PASSED`，962 targets，88.7 s，bin 211872 B | `docs/evidence/04_psram_clean_build.txt` |
| 镜像尺寸 | Flash 142906 B，DIRAM 74803 B (12.98%) | `docs/evidence/05_size_and_hash.txt` |
| PSRAM 容量/寻址/模式/带宽自检 | 固件已实现，**未上板** | 代码 + 构建日志 |
| 600 s PSRAM 压力测试 | 固件已实现，**未上板** | 代码 + 构建日志 |
| 烧录 / 串口启动日志 | **BLOCKED：主机无 P4 板卡** | `docs/evidence/06_flash_attempt_no_board.txt`、`07_serial_probe.txt` |

**总状态：`BUILD_PASSED; BLOCKED: no P4 board`。** 不得把本目录任何内容写成
`VERIFIED` 或“已通过 10 分钟测试”；截至本报告没有任何实机运行数据。

## 目录

```
esp32p4/
├── README.md                 本文件
├── hello_world/              ESP-IDF 官方示例副本，用于验证 target/工具链
├── psram_test/               PSRAM 自检 + 10 分钟压力测试固件
│   ├── CMakeLists.txt
│   ├── sdkconfig.defaults
│   ├── README.md             构建、烧录、判定与限制
│   └── main/
│       ├── CMakeLists.txt
│       ├── Kconfig.projbuild
│       └── psram_test.c      （577 行，全部测试逻辑）
├── scripts/
│   ├── build.ps1             UTF-8 日志的 clean build 封装
│   ├── flash_and_capture.ps1 端口校验 + 烧录 + 660 s 串口采集
│   └── capture_serial.py     pyserial 定时采集/端口枚举
└── docs/
    ├── env_report.md         环境、构建、上板与验收报告
    └── evidence/             构建/探测/尺寸原始日志（UTF-8 无 BOM）
```

## 快速开始

```powershell
# 1. 构建（含 fullclean）
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/build.ps1 -Clean

# 2. 有板卡时：烧录并采集 660 s 串口日志
python esp32p4\scripts\capture_serial.py --list
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/flash_and_capture.ps1 -Port COM7
```

环境（本机实测）：

- `IDF_PATH=D:\espidf\Espressif\frameworks\esp-idf-v5.3.1`（v5.3.1）
- 工具/Python 环境：`D:\espidf\Espressif5.4` 下的 `idf5.3_py3.11_env`、RISC-V GCC 13.2.0
- 另一个 ESP-IDF 5.4 安装的 Python 环境缺失，`export.ps1` 直接失败，故不使用
- 本机必须 `idf.py --no-ccache`：用户名非 ASCII 导致 ccache 路径按 GBK 错解

详细说明见 [`docs/env_report.md`](docs/env_report.md) 与
[`psram_test/README.md`](psram_test/README.md)。

## 上板前置条件

1. 用户接入 WTDKP4C5-S1（或兼容的 ESP32-P4 + 16/32 MiB PSRAM 板卡），并通过
   `capture_serial.py --list` 确认出现 Espressif USB-JTAG/serial 或 CH340 端口；
2. 若走 J8 UART0：3.3 V TTL，TX/RX 交叉，共地，115200 8N1；**只用 3.3 V 电平**；
3. 记录实际核心板丝印型号（N16R16/N16R32）与供电方式，作为 PSRAM 容量比对依据；
4. 烧录后运行满 600 s，保存 `psram_run_*.txt` 原始日志，再按 `psram_test/README.md`
   的判定标准出具 `HARDWARE_TESTED` 结论。缺少该日志时不得标记验收通过。

## 边界与约定

- 只写 `esp32p4/**`；`hardware/**`、`algorithm/**`、`k230/**`、`pc_host/**` 只读引用。
- 引脚与接口只采用 `hardware/docs/baseline.md`、`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md`
  的结论；这些资料本身标注 `DRAFT/UNVERIFIED`，实物核验前不得当作最终接线依据。
- 不伪造上板结果：没有串口日志就没有运行时数据；构建成功只写 `BUILD_PASSED`。
- T03 未开始 T06（摄像头/MQTT 等）——T06 依赖 T03，且需要同一块 P4 实物。