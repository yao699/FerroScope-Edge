# CanMV-K230-LP4-V3.0 IO 引脚表（JP1 40-pin）

| 项目 | 内容 |
|---|---|
| 板卡型号 | 01Studio CanMV-K230-LP4-V3.0 |
| 原理图版本/日期 | `SCH_CanMV-K230-LP4-V3.0`，7 页，2024-05-09（嘉立创 EDA） |
| 来源 | [`SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf`](./SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf) 页 2（K230/JP1）、页 4（Video）、页 6（Peripheral）、页 7（HDMI+ETH）；01Studio 官方 wiki |
| 核对人 | hardware_agent |
| 核对日期 | 2026-11-24 |
| 状态 | **DRAFT / UNVERIFIED**：引脚号与网络名由 PDF 文本坐标还原；电源脚对应、板载占用、SDK PinMux 均需实物/软件复核 |
| 适用 | 仅 K230；**禁止套用 K210/K230 mini/CM-K230 的引脚表** |

> 重要更正：本表 **JP1-35 = GPIO43、JP1-36 = GPIO47**。早期草稿曾把 35/36 写反，以本表为准（依据页 2 文本坐标：pin 35 行对应 `BANK3_GPIO43`，pin 36 行对应 `BANK3_GPIO47`）。

## 1. 电压域与电平

| 域 | 原理图网络 | 电压 | 依据 | 实测 |
|---|---|---|---|---|
| Bank0 VDDIO | `VDDIO_BANK0`（R13） | 3.3V | 页 2 电源符号接 `VDD_3V3` | `UNVERIFIED` |
| Bank1 VDDIO | `VDDIO_BANK1`（K7） | 3.3V | 页 2 | `UNVERIFIED` |
| Bank2 VDDIO | `VDDIO_BANK2`（R11） | 3.3V | 页 2 | `UNVERIFIED` |
| Bank3 VDDIO | `VDDIO_BANK3`（H6） | 3.3V | 页 2 | `UNVERIFIED` |
| Bank4 VDDIO | `VDDIO_BANK4`（M7） | 3.3V | 页 2 | `UNVERIFIED` |
| Bank5 VDDIO | `VDDIO_BANK5`（R15） | 3.3V | 页 2 | `UNVERIFIED` |
| ADC | JP1-38/39/40 | **1.8V 满量程** | 原理图页 2；CM-K230 核心板引脚表 | `UNVERIFIED` |

结论：JP1 的 GPIO 为 **3.3V 逻辑**，不是 5V 容忍；ADC 输入不得超过 1.8V。外部 5V/12V/24V 信号必须分压/隔离。

## 2. JP1 完整 40-pin 表

“可用性”定义：
- **已占用**：原理图有明确板载网络，不能作普通 IO。
- **保留/待核**：可能被板载功能（WiFi SDIO、QSPI 启动介质、摄像头 I2C）占用，未实测前不得使用。
- **候选**：原理图仅以普通 GPIO 引出，且不属于启动 strap；仍需 SDK PinMux 复核。
- **电源/地/ADC**：非 GPIO。

| Pin | Bank | GPIO/类型 | 原理图网络名 | 可复用功能（页 2 / 核心板表） | 板载占用 | 可用性 | 备注 |
|---:|---|---|---|---|---|---|---|
| 1 | — | VDD_5V | `VDD_5V` | 5V 电源 | 电源输入 | 电源 | 官方图称“红色排针为 5V”；与 pin 3 的对应需万用表核验 |
| 2 | — | GND | `GND` | 地 | 地 | 电源 |  |
| 3 | — | VDD_3V3 | `VDD_3V3` | 3.3V 电源 | 3.3V 电源 | 电源 | 方向/电流能力 `UNVERIFIED`；不要作为传感器默认电源 |
| 4 | — | GND | `GND` | 地 | 地 | 电源 | 原理图 pin 4 未单独标网络，按 GND 符号推断 |
| 5 | Bank1 | GPIO20 | `BANK1_GPIO20` | OSPI_D4 / QSPI1_CS0 / PULSE_CNTR0 | QSPI1 启动介质可能占用 | 保留/待核 | 若板载 SPI Nor/eMMC 使用 QSPI1，此脚不可用 |
| 6 | Bank1 | GPIO19 | `BANK1_GPIO19` | OSPI_D3 / QSPI1_CS1 / QSPI0_D3 | QSPI 启动介质可能占用 | 保留/待核 | 同上 |
| 7 | Bank1 | GPIO16 | `BANK1_GPIO16` | OSPI_D0 / QSPI1_CS4 / QSPI0_D0 | QSPI0 启动介质可能占用 | 保留/待核 | 同上 |
| 8 | Bank1 | GPIO15 | `BANK1_GPIO15` | OSPI_CLK / QSPI0_CLK | QSPI0 启动介质可能占用 | 保留/待核 | 同上 |
| 9 | Bank3 | GPIO42 | `BANK3_GPIO42` | UART1_RTS / PWM0 / QSPI1_D2 | QSPI1 启动介质可能占用 | 保留/待核 | 非 QSPI 时可作 GPIO/PWM |
| 10 | Bank3 | GPIO44 | `BANK3_GPIO44` | UART2_TXD / IIC3_SCL / SPI2AXI_CLK | 无板载网络 | 候选（有条件） | 可作 GPIO；若配置为 I2C3 会与板载 I2C3（GPIO36/37）换脚冲突 |
| 11 | Bank0 | GPIO2 | `BANK0_GPIO2` | JTAG_TCK / PULSE_CNTR0 | 无板载网络 | 候选 | JTAG 调试脚；量产后可作 GPIO |
| 12 | Bank3 | GPIO45 | `BANK3_GPIO45` | UART2_RXD / IIC3_SDA / SPI2AXI_CS | 无板载网络 | 候选（有条件） | 同 GPIO44 的 I2C3 换脚风险 |
| 13 | Bank0 | GPIO4 | `BANK0_GPIO4` | JTAG_TDO / PULSE_CNTR2 / UART1_RXD | 无板载网络 | 候选 |  |
| 14 | Bank2 | GPIO35 | `BANK2_GPIO35` | IIC1_SDA / IIS_D_OUT0 / PDM_IN1 / UART3_CTS | **板载 WS2812B 数据（页 6 网络 `LED`）** | **已占用** | **不可用**；不要当普通 GPIO |
| 15 | Bank2 | GPIO27 | `BANK2_GPIO27` | MMC1_CMD / PULSE_CNTR5 / PDM_IN0 | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 | 见第 5 节 WiFi 说明 |
| 16 | Bank5 | GPIO63 | `BANK5_GPIO63` | M_CLK3 / UART3_RE | 无板载网络 | 候选（有条件） | MCLK3 可能用于摄像头；用前确认 |
| 17 | Bank0 | GPIO5 | `BANK0_GPIO5` | JTAG_TMS / PULSE_CNTR3 / UART2_TXD | 无板载网络 | 候选 |  |
| 18 | Bank0 | GPIO3 | `BANK0_GPIO3` | JTAG_TDI / PULSE_CNTR1 / UART1_TXD | 无板载网络 | 候选 |  |
| 19 | Bank2 | GPIO26 | `BANK2_GPIO26` | MMC1_CLK / PDM_CLK | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 |  |
| 20 | Bank0 | GPIO6 | `BANK0_GPIO6` | SPI2_HOLD / LP_GPIO6 / TOUCH_CHANNEL4（核心板表另标 JTAG_TMS） | 无板载网络 | 候选 | 复用表两处不一致，以 SDK PinMux 为准 |
| 21 | Bank2 | GPIO30 | `BANK2_GPIO30` | MMC1_D2 / UART3_RTS / 3D_CTRL_OUT1 | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 |  |
| 22 | Bank2 | GPIO28 | `BANK2_GPIO28` | MMC1_D0 / UART3_TXD / PDM_IN1 | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 |  |
| 23 | Bank2 | GPIO31 | `BANK2_GPIO31` | MMC1_D3 / UART3_CTS / 3D_CTRL_OUT2 | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 |  |
| 24 | Bank2 | GPIO29 | `BANK2_GPIO29` | MMC1_D1 / UART3_RXD / 3D_CTRL_IN | 板载 WiFi SDIO（MMC1）可能占用 | 保留/待核 |  |
| 25 | Bank2 | GPIO32 | `BANK2_GPIO32` | IIC0_SCL / IIS_CLK / UART3_TXD | FPC1 CSI0 的 I2C0 可能占用 | 保留/待核 | 若 CSI0 摄像头使用 I2C0，此脚不可用 |
| 26 | Bank2 | GPIO34 | `BANK2_GPIO34` | IIC1_SCL / IIS_D_IN0 / PDM_IN3 / UART3_RTS | FPC2 CSI1 的 I2C1 可能占用 | 保留/待核 | 若 CSI1 摄像头使用 I2C1，此脚不可用 |
| 27 | Bank5 | GPIO62 | `BANK5_GPIO62` | M_CLK2 / UART3_DE | 无板载网络 | 候选（有条件） | MCLK2 可能用于摄像头；用前确认 |
| 28 | Bank2 | GPIO33 | `BANK2_GPIO33` | IIC0_SDA / IIS_WS / UART3_RXD | FPC1 CSI0 的 I2C0 可能占用 | 保留/待核 | 同 GPIO32 |
| 29 | Bank4 | GPIO52 | `BANK4_GPIO52` | UART3_RTS / PWM4 / IIC3_SCL | 无板载网络（板载 I2C3 实为 GPIO36/37） | **候选（首选）** | 光电输入候选；非 boot strap |
| 30 | Bank4 | GPIO53 | `BANK4_GPIO53` | UART3_CTS / PWM5 / IIC3_SDA | 无板载网络（板载 I2C3 实为 GPIO36/37） | **候选（首选）** | MOSFET/执行器输出候选；非 boot strap |
| 31 | Bank1 | GPIO18 | `BANK1_GPIO18` | OSPI_D2 / QSPI1_CS2 / QSPI0_D2 | QSPI 启动介质可能占用 | 保留/待核 |  |
| 32 | Bank1 | GPIO17 | `BANK1_GPIO17` | OSPI_D1 / QSPI1_CS3 / QSPI0_D1 | QSPI 启动介质可能占用 | 保留/待核 |  |
| 33 | Bank3 | GPIO46 | `BANK3_GPIO46` | UART2_RTS / PWM2 / IIC4_SCL | 无板载网络（板载 I2C4 实为 GPIO7/8） | **候选（首选）** | 报警/状态输出候选；非 boot strap |
| 34 | Bank1 | GPIO14 | `BANK1_GPIO14` | OSPI_CS / QSPI0_CS0 | QSPI0 启动介质可能占用 | 保留/待核 | 若板载 SPI Nor 使用 QSPI0，此脚是片选，绝不可用 |
| 35 | Bank3 | GPIO43 | `BANK3_GPIO43` | UART1_CTS / PWM1 / QSPI1_D3 | QSPI1 启动介质可能占用 | 保留/待核 | 非 QSPI1 时可作 GPIO |
| 36 | Bank3 | GPIO47 | `BANK3_GPIO47` | UART2_CTS / PWM3 / IIC4_SDA | 无板载网络（板载 I2C4 实为 GPIO7/8） | **候选（首选）** | 备用输入/输出；非 boot strap |
| 37 | — | GND | `GND` | 地 | 地 | 电源 |  |
| 38 | — | ADC1 | `ADC1` | ADC1（1.8V 满量程） | ADC 输入 | ADC | **不是 GPIO**；输入不得超过 1.8V |
| 39 | — | ADC2 | `ADC2` | ADC2（1.8V 满量程） | ADC 输入 | ADC | 同上 |
| 40 | — | ADC0 | `ADC0` | ADC0（1.8V 满量程） | ADC 输入 | ADC | 同上 |

## 3. 关键复用功能说明

| GPIO | 复用 | 板载实际网络 | 结论 |
|---|---|---|---|
| GPIO52 | UART3_RTS / PWM4 / **IIC3_SCL** | 板载 I2C3 实际为 GPIO36/37 | 作 GPIO 时无硬冲突；**SDK 若把 I2C3 配到 52 会冲突** |
| GPIO53 | UART3_CTS / PWM5 / **IIC3_SDA** | 板载 I2C3 实际为 GPIO36/37 | 同上 |
| GPIO46 | UART2_RTS / PWM2 / **IIC4_SCL** | 板载 I2C4 实际为 GPIO7/8 | 作 GPIO 时无硬冲突；SDK 若把 I2C4 配到 46 会冲突 |
| GPIO47 | UART2_CTS / PWM3 / **IIC4_SDA** | 板载 I2C4 实际为 GPIO7/8 | 同上 |
| GPIO50/51 | UART3_TXD/RXD、IIC2 | CH342K 第二通道 | **不可作普通 IO**；UART3 硬件流控未使用，但 SDK 若启用 RTS/CTS 会占 52/53 |
| GPIO38/39 | UART0_TXD/RXD | CH342K 第一通道 | **不可作普通 IO** |
| GPIO36/37 | IIC3_SCL/SDA | J1 LCD/TP、HDMI LT9611 | 板载 I2C3，不可重复分配 |
| GPIO7/8 | IIC4_SCL/SDA | CAMERA1 OV5647 | 板载 I2C4，不可重复分配 |
| GPIO35 | IIC1_SDA 等 | WS2812B | **已占用** |

> 复用功能来自原理图页 2 U22.5 与 CM-K230 核心板引脚表（同 SoC）。两处对个别 GPIO（如 GPIO42、GPIO6）描述不完全一致，以 K230 SDK 的 PinMux/dts 为准。

## 4. 板载网络与占用

| 功能 | 使用引脚/网络 | 电压 | 依据 |
|---|---|---|---|
| 板载摄像头（CSI2，24P） | GPIO7/8=I2C4_SCL/SDA；GPIO21=`CAM2_RST`；GPIO13=`MCLK1`；CSI2 D0/D1/CLK | 3.3V/1.8V | 页 2/4 |
| CSI0（FPC1，22P） | GPIO9/10/61、ADC4、CAM0 I2C0（GPIO32/33 或 48/49，待核） | 3.3V | 页 4 |
| CSI1（FPC2，22P） | GPIO11/12/60、ADC5、CAM1 I2C1（优先按页 2 的 GPIO40/41 核；GPIO34 仅待核；**GPIO35 已占用，不可用**） | 3.3V | 页 4 |
| LCD/触摸（J1，31P） | GPIO36/37=I2C3；GPIO22=`LCD_RST`；GPIO25=`LCD_EN`；DSI D0–D3/CLK | 3.3V/5V | 页 2/4 |
| HDMI（LT9611） | DSI + I2C3；GPIO24=`HDMI_RSTN`；GPIO23=`HDMI_INT` | 3.3V/1.8V | 页 2/7 |
| USB-UART（CH342K） | GPIO38/39=UART0；GPIO50/51=UART3 | 3.3V | 页 2/6 |
| TF 卡 | GPIO54–59（QSPI0/MMC1 复用） | 3.3V | 页 6 |
| WS2812B | GPIO35 | 5V 供电/3.3V 数据 | 页 6 |
| 按键 | SW1=`RSTN`、SW2=`INT0`、SW3=`BOOT0` | 3.3V | 页 2/6 |
| 启动 strap | GPIO0=`BOOT0`、GPIO1=`BOOT1`；**未引到 JP1** | — | 页 2 |

启动介质表（页 2）：

| BOOT0 | BOOT1 | 启动介质 |
|---:|---:|---|
| 0 | 0 | SPI Nor |
| 0 | 1 | eMMC |
| 1 | 0 | SPI Nand |
| 1 | 1 | SD Card |

> K230 的 `GPIO35` 是 WS2812B，不是 WTDK/P4 的 `GPIO35_BOOT`。不要混用命名。

## 5. 候选分配与检查

| 用途 | 候选 | 排针 | 方向 | 检查项 | 结论 |
|---|---|---|---|---|---|
| 光电/接近传感器输入 | GPIO52 | JP1-29 | 输入 | Bank4/3.3V；非 boot strap；复用 I2C3_SCL/UART3_RTS/PWM4；板载 I2C3 不在 52 | 候选（DRAFT）；默认 10k 上拉、低有效；1k 串联 + 钳位，详见 [`../docs/photoelectric_sensor.md`](../docs/photoelectric_sensor.md) |
| MOSFET/执行器输出 | GPIO53 | JP1-30 | 输出 | Bank4/3.3V；非 boot strap；复用 I2C3_SDA/UART3_CTS/PWM5；上电默认高阻 | 可用，需 10k 栅极下拉 + 100Ω 串联 |
| 报警/状态输出 | GPIO46 | JP1-33 | 输出 | Bank3/3.3V；非 boot strap；复用 I2C4_SCL/UART2_RTS/PWM2；板载 I2C4 不在 46 | 可用，经三极管/MOSFET 驱动负载 |
| 备用输入/输出 | GPIO47 | JP1-36 | 双向 | Bank3/3.3V；非 boot strap；复用 I2C4_SDA/UART2_CTS/PWM3 | 可用，按实际方向加保护 |

**逐项复核清单**：
1. **SDK PinMux**：确认 I2C3 不被配置到 GPIO52/53，I2C4 不被配置到 GPIO46/47，UART3 不启用 RTS/CTS（否则占用 52/53）。
2. **上电默认电平**：K230 复位后 GPIO 为高阻；MOSFET 栅极必须 10k 下拉，确保执行器默认关闭。
3. **电压**：所有外部信号 ≤3.3V；5V/12V/24V 传感器必须经光耦/电平转换/分压。
4. **启动**：GPIO52/53/46/47 不是 boot strap；但仍需确认没有外部电路在复位时强拉。
5. **I2C 地址/上拉**：若外设用 I2C，注意板载 I2C3（LCD/TP/HDMI）与 I2C4（摄像头）已有上拉，不要重复并联合适阻值。
6. **ADC**：若用 JP1-38/39/40，输入不得超过 1.8V；不能直接接 3.3V 传感器模拟输出。

### 5.1 接线建议（正式接线前需硬件 Review + 用户批准）

**光电传感器（NPN 开集电极）——二选一，不得混用**

**方案 A：直接共地（仅限台架/短距离，不推荐工业现场）**
```
传感器 +V(12/24V) ── 传感器
传感器 OUT(NPN) ──┬── 10k 上拉到 K230 3.3V
                  ├── 1k 串联 ── GPIO52
                  └── 3.3V TVS 到 GND
传感器 GND ── 24V 电源地 ── K230 GND（共地）
```
- 必须共地；信号与地同一参考。
- 仅限台架、短距离、无强干扰场景；不具备隔离，地环流/浪涌会直接进 K230。

**方案 B：光耦隔离（推荐，工业现场）**
```
24V+ ── 光耦板 IN+
传感器 OUT(NPN) ── 光耦板 IN-
传感器 GND ── 24V 0V（只进光耦输入侧，不与 K230 GND 相连）
光耦板 OUT ──┬── 10k 上拉到 K230 3.3V
             ├── 1k 串联 ── GPIO52
             └── 3.3V TVS 到 GND
光耦板 3.3V/GND ── K230 3.3V/GND（输出侧共地）
```
- 24V 侧与 3.3V 侧**不共地**；隔离电压按现场要求（≥1kV）。
- 光耦板输出极性（NPN/PNP）必须与软件逻辑一致。
- 若传感器为 PNP/推挽输出，需改用对应的光耦输入接法；**不得直接接 3.3V GPIO**。
- 长线（>1m）加 100nF + 10k 低通，或使用施密特触发器/光耦。

**MOSFET/执行器（低边）**
```
GPIO53 ── 100Ω ── MOSFET 模块 IN
GPIO53 ── 10k 下拉 ── GND
模块 V+ ── 执行器电源（独立 12/24V）
模块 OUT ── 执行器 ── 电源+
执行器两端并联续流二极管（感性负载）
模块 GND ── 执行器电源地 ── K230 GND（共地）
```
- GPIO 只驱动模块的逻辑输入/栅极，不直接承担负载电流。
- 高边驱动需 P-MOSFET/高边开关，注意栅极电平转换。
- 继电器/电磁阀必须加续流二极管；AC 负载用 SSR/继电器，并与控制地隔离。

**报警/状态**
- 用 NPN 三极管/MOSFET 驱动 LED/蜂鸣器，GPIO 串 1k 基极限流；负载电源独立，共地。
- 不得用 GPIO 直接灌/拉 >8mA（具体以 K230 数据手册为准；本文件未查 IO 驱动能力，`UNVERIFIED`）。

## 6. 未能确认项

| ID | 项目 | 状态 | 说明 |
|---|---|---|---|
| K-01 | JP1-1/3 与 2/4 的 5V/3.3V/GND 对应 | `UNVERIFIED` | 由页 2 符号位置推断；需万用表通断/电压 |
| K-02 | 板载 WiFi 是否占用 GPIO26–31 | `UNVERIFIED` | U14 TL8821/TL8189 走 SDIO/MMC1；原理图同时把 GPIO26–31 引到 JP1，是否 0Ω/NC 隔离未确认 |
| K-03 | QSPI0/QSPI1 启动介质是否占用 GPIO14–20/42/43/18/17 | `UNVERIFIED` | 原理图网络名为普通 GPIO，但启动表支持 SPI Nor/eMMC/Nand；需查 BOM/启动配置 |
| K-04 | CSI0/CSI1 的 I2C0/I2C1 到底落在 GPIO32/33/34 还是 40/41/48/49 | `UNVERIFIED` | 页 2 只给复用能力；页 4 给网络名，未给 GPIO 号；GPIO35 已占用，排除 |
| K-05 | 板载摄像头是 GC2093 还是 OV5647；OV5647 的 PWDN 接哪里 | `UNVERIFIED` | 原理图 CAMERA1 标 OV5647 脚序；官方标配 GC2093 |
| K-06 | K230 SDK 的 PinMux 实际配置 | `UNVERIFIED` | 需读 dts/驱动，跑 GPIO 回环测试 |
| K-07 | K230 boot strap 具体引脚/默认电平 | 部分确认 | GPIO0/1=BOOT0/1 已确认；未引到 JP1；板上默认配置未测 |
| K-08 | IO 驱动能力/绝对最大电流 | `UNVERIFIED` | 未查 K230 数据手册电气章节；不得按“树莓派兼容”想当然 |

## 7. 参考来源

- 原理图页 2（K230/JP1/电源域/启动表）：[`SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf`](./SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf)
- 原理图页 4（CSI/DSI/触摸）：同上
- 原理图页 6（USB/UART/CH342K/TF/WiFi/WS2812B）：同上
- 原理图页 7（HDMI LT9611/以太网 RTL8152B）：同上
- 01Studio 产品参数：<https://wiki.01studio.cc/docs/canmv_k230/intro/canmv_k230>
- 01Studio 摄像头：<https://wiki.01studio.cc/docs/canmv_k230/machine_vision/camera>
- 01Studio 供电：<https://wiki.01studio.cc/docs/canmv_k230/getting_start/power_supply>
- 01Studio 配件（LCD/摄像头）：<https://wiki.01studio.cc/docs/canmv_k230/intro/module>
- K230 CanMV 官方文档：<https://www.kendryte.com/k230_canmv/zh/main/index.html>