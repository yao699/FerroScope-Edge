# psram_test — ESP32-P4 PSRAM 上电自检与 10 分钟压力测试

状态：**BUILD_PASSED / 未上板（BLOCKED: no P4 board）**。本工程已通过 ESP-IDF v5.3.1
的 clean build，但没有在任何真实 ESP32-P4 板卡上烧录或运行过；不要引用本目录的预期输出
作为实测结果。

- 目标板：启明云端 WTDKP4C5-S1（核心板 WT01P4C5-S1-N16R16 或 -N16R32，16 MB Flash）
- PSRAM：封装内 16-line HEX PSRAM，**无外部引脚**；容量 16 MiB 或 32 MiB
- 控制台：UART0，115200 8N1，引脚依据 `hardware/docs/baseline.md:129/141/199` 与
  `hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md:19`（GPIO37 TX / GPIO38 RX）
- 测试时长：默认 600 s（10 分钟），可通过 `menuconfig` 调整

## 1. 构建

在仓库根目录执行（Windows PowerShell 5.1）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/build.ps1 -Clean
```

或手动：

```powershell
. D:\espidf\Espressif\frameworks\esp-idf-v5.3.1\export.ps1
cd esp32p4\psram_test
idf.py --no-ccache fullclean
idf.py --no-ccache build
```

`--no-ccache` 是本机的必要规避：Windows 用户名含非 ASCII 字符，ccache 会把缓存目录
解析成 GBK 乱码路径并报 `Permission denied`。CI/其他主机可去掉该参数。

构建产物：

| 文件 | 大小 | SHA256（2026-11-24 构建） |
|---|---|---|
| `build/psram_test.bin` | 211872 B (0x33ba0) | `4A5D1987122564064577DDBF12A894FED772C45553E95E717564085F1426A23D` |
| `build/bootloader/bootloader.bin` | 21584 B (0x5450) | `AA3FFB3EECF14D02F6139B36D2AB10DE25798E76390EDD2278A2AEA7F1189997` |
| `build/partition_table/partition-table.bin` | 3072 B | `7F00B6C042A89B15B0CAC534F82ED988CAF29278FF5700B0C511EB1B5BB7C820` |

## 2. 烧录与采集

要求 J8（P4 UART0 调试口）或 USB-C 已连接，且 `capture_serial.py --list` 能看到端口：

```powershell
python esp32p4\scripts\capture_serial.py --list
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/scripts/flash_and_capture.ps1 -Port COM7
```

脚本会先校验端口存在（不存在时在调用 esptool 前直接拒绝），再执行
`idf.py -p COMx flash`，随后采集 660 s UART 输出到
`esp32p4/docs/evidence/psram_run_<时间戳>.txt`，并检查
`PSRAM_INFO`、`PSRAM_STRESS_RESULT`、`PSRAM_SUMMARY`、`PSRAM_TEST_DONE` 是否出现。

只采集、不烧录：

```powershell
python esp32p4\scripts\capture_serial.py --port COM7 --seconds 660 --reset --output run.txt
```

## 3. 测试内容与判定

`main/psram_test.c` 依次执行：

1. **环境报告**：芯片型号/版本/核数/features、Flash 容量、PSRAM 物理容量与 heap 容量、
   16/32 MiB 板型匹配判断；输出一行机器可读的 `PSRAM_INFO:`。
2. **容量与寻址**：在 PSRAM heap 的最大连续块上按 4 KiB 页写入 `0x5A5A0000 ^ page`，
   逐页回读，验证 16/32 MiB 全范围没有地址镜像或死页；输出 `PSRAM_TEST:capacity`。
3. **数据模式**：1 MiB 缓冲区（容量不足时自动缩小）依次写/读
   `0x00`、`0xFF`、`0x55`、`0xAA`、递增字节、地址相关模式，另做 64 KiB walking-one；
   每次写后 `esp_cache_msync(C2M|INVALIDATE)`，读前 `M2C`，防止 cache 掩盖错误；
   输出 `PSRAM_TEST:patterns`。
4. **带宽**：默认 4 MiB × 2 缓冲区，memset / checksum 读 / memcpy 各 3 轮，
   计入 `esp_cache_msync` 开销；输出 `PSRAM_TEST:bandwidth`（十进制 MB/s，
   即 bytes/µs）。
5. **稳定性**：默认 256 KiB 块连续写 address-xor 模式并全量校验 600 s，
   每 10 s 打印 `elapsed / iterations / verified MiB / errors / cache_errors`；
   结束前暂停 100 ms 做保留性复验；输出 `PSRAM_STRESS_RESULT`。

总判定为四项全部通过：

```
PSRAM_SUMMARY:capacity_ok=1;patterns_ok=1;bandwidth_ok=1;stability_ok=1;status=PASS
PSRAM_TEST_DONE status=PASS
```

任一错误（数据错误、cache 同步失败、容量/寻址失败、带宽缓冲区分配失败）都会使
`status=FAIL`；固件不会把失败包装成通过。

## 4. 配置项

`idf.py menuconfig` → `PSRAM validation configuration`：

| 选项 | 默认 | 范围 | 说明 |
|---|---|---|---|
| `PSRAM_TEST_STRESS_SECONDS` | 600 | 10–86400 | 稳定性测试时长，T03 验收要求 600 s |
| `PSRAM_TEST_BLOCK_KB` | 256 | 16–4096 | 稳定性测试块大小 |
| `PSRAM_TEST_BANDWIDTH_KB` | 4096 | 256–16384 | 带宽测试单缓冲区大小，会自动缩小 |

`sdkconfig.defaults` 固定：`esp32p4`、16 MB Flash、`SPIRAM=y`、HEX 模式、
200 MHz（依赖 `CONFIG_IDF_EXPERIMENTAL_FEATURES=y`）、boot init、memtest、malloc、
-O2、UART0 115200。**若实物在 200 MHz 下无法启动，先把 `CONFIG_SPIRAM_SPEED_200M`
改为 `CONFIG_SPIRAM_SPEED_20M` 复测，并在报告中记录，不得直接把失败归因于硬件。**

## 5. 已知限制

- 从未上板：所有运行时输出、容量、带宽和 10 分钟结果均为**未获取**，状态 `BLOCKED`。
- 板卡容量型号（N16R16 / N16R32）在硬件资料中仍为 `UNVERIFIED`；固件会打印实际
  `psram size`，与 16/32 MiB 比对，不预设型号。
- `esp_cache_msync` 的地址/长度按 128 B 对齐；该对齐值来自 P4 cache line 约束的保守
  取值，若后续 IDF 版本要求变化需同步调整。
- 固件不驱动任何 GPIO；UART0 使用 IDF 默认引脚（GPIO37/38）。摄像头 I2C
  GPIO6/7、CAM_IO GPIO50/51、BOOT GPIO35 均未占用。
- 证据与报告：`../docs/env_report.md`、`../../docs/esp32p4/reports/2026-11-24_T03_esp32p4_env_psram.md`。