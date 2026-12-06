# WTDKP4C5-S1 统一 IO 引脚参考（ESP32-P4 + ESP32-C5）

| 项目 | 内容 |
|---|---|
| 板卡型号 | 启明云端 WTDKP4C5-S1 开发板（核心板 WT01P4C5-S1，ESP32-P4 + ESP32-C5） |
| 资料版本 | 用户指南 V1.0（2025-08-25）；核心板规格书 V1.0（2025-09-02）；载板原理图 `WTDKP4C5-S1-1V3_SCH_V1.1` |
| 来源 | [`WTDKP4C5-S1使用指南_V1.0.pdf`](../../../qiansaixuanti/ESP32-P4/WTDKP4C5-S1使用指南_V1.0.pdf)（仓库外参考）、[`WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx`](./wtdk/WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx)、[`IO_PIN_MAP_WTDKP4C5-S1.md`](./wtdk/IO_PIN_MAP_WTDKP4C5-S1.md) |
| 核对人 | hardware_agent |
| 核对日期 | 2026-11-24 |
| 状态 | **DRAFT / UNVERIFIED**：表内引脚来自用户指南表格与 xlsx；未上电实测，未核对 SDK PinMux |
| 适用 | 仅 WTDKP4C5-S1；**不得与 K230 同名 GPIO 混用** |

> 命名规则：`GPIOxx` 默认指 **ESP32-P4** 的 GPIO；C5 引脚一律写 `C5_IOxx` 或 `C5_GPIOxx`。K230 的 GPIO 编号体系完全不同，跨平台文档必须带平台前缀。

## 1. 板卡接口总览

| 接口 | 类型/规格 | 用途 | 依据 |
|---|---|---|---|
| J2 | 2.54mm 2×20P（40-pin） | C5 GPIO + 部分 P4 GPIO + 3.3V/GND | 用户指南表 1 |
| J3 | 2.54mm 2×20P（40-pin） | P4 GPIO + 5V/GND + LDO 输出 | 用户指南表 2 |
| J4 | MIPI-CSI，22P FPC，0.5mm 间距，0.3mm 厚度 | 摄像头 | 用户指南第 7 页；xlsx“摄像头与电源” |
| U4 | MIPI-DSI，15P FPC，1mm 间距，0.3mm 厚度 | LCD | 用户指南第 7 页 |
| J7 | 1.25mm 1×7P | C5 UART0 调试/烧录 | 用户指南 |
| J8 | 1.25mm 1×7P | P4 UART0 调试/烧录 | 用户指南 |
| J1 | USB 2.0 Type-C | P4 USB2.0 OTG HS；可供电 | 用户指南 |
| D5 | DC 12V 输入 | 板卡供电 | 用户指南 |

电源入口：
- **J2-1/3 = VCC_3V3**，J2-39/40 = GND。
- **J3-1/3 = DC_5V**，J3-39/40 = GND。
- **J2-23 = PWR_CTRL**：默认高电平，拉低关闭核心板电源；**严禁当 GPIO**，禁止外部模块直接拉低。
- **J3-38 = ESP_LDO_VO4**：输出 0.5–2.7V 或 3.3V，最大 0.2A；**不是 5V**，不能给大电流外设供电。
- 板载 3.3V 电源的电流预算、LDO 型号、12V→5V→3.3V 电源树：`UNVERIFIED`（用户指南未给）。

## 2. J2 40-pin（C5 + 部分 P4）

| Pin | 丝印/网络 | 芯片/类型 | 手册功能 | 项目状态 |
|---:|---|---|---|---|
| 1 | VCC_3V3 | 电源 | 3.3V | 电源；不作为默认传感器电源 |
| 2 | C5_IO1 | C5 GPIO1 | GPIO1/LP_GPIO1/XTAL_32K_N | 待核；C5 侧可用性需 SDK 确认 |
| 3 | VCC_3V3 | 电源 | 3.3V | 电源 |
| 4 | C5_IO2 | C5 | 手册描述与 pin 2 重复（GPIO1/LP_GPIO1/XTAL_32K_N） | **疑似笔误，保留原文，待厂商确认**；不得自行改写为 GPIO2 |
| 5 | C5_EN | C5 EN | 使能，核心板内部 10k 上拉 | 复位/使能，不作 GPIO |
| 6 | GND | 地 | GND | 地 |
| 7 | C5_IO28_BOOT | C5 GPIO28 | 启动模式 | **BOOT**；外设不得改变上电电平 |
| 8 | GND | 地 | GND | 地 |
| 9 | C5_U0TXD | C5 GPIO11 | UART0 TX | 调试/烧录，保留 |
| 10 | C5_IO27 | C5 GPIO27 | GPIO27 | 可用性待核 |
| 11 | C5_U0RXD | C5 GPIO12 | UART0 RX | 调试/烧录，保留 |
| 12 | C5_IO26 | C5 GPIO26 | GPIO26 | 可用性待核 |
| 13 | C5_IO3 | C5 GPIO3 | GPIO3/MTDI/LP_GPIO3/LP_UART_CTSN/ADC1_CH2 | 首版不分配 |
| 14 | C5_IO25 | C5 GPIO25 | GPIO25 | 可用性待核 |
| 15 | C5_IO4 | C5 GPIO4 | GPIO4/LP_GPIO4/LP_UART_RXD/MTCK/ADC1_CH3/FSPIHD | 首版不分配 |
| 16 | C5_IO24 | C5 GPIO24 | GPIO24 | 可用性待核 |
| 17 | C5_IO5 | C5 GPIO5 | GPIO5/LP_GPIO5/LP_UART_TXD/MTDO/ADC1_CH4/FSPIWP | 首版不分配 |
| 18 | C5_IO23 | C5 GPIO23 | GPIO23 | 可用性待核 |
| 19 | C5_IO6 | C5 GPIO6 | GPIO6/LP_GPIO6/LP_I2C_SDA/ADC1_CH5/FSPICLK | 首版不分配 |
| 20 | NC | — | 未连接 | 不可用 |
| 21 | NC | — | 未连接 | 不可用 |
| 22 | NC | — | 未连接 | 不可用 |
| 23 | PWR_CTRL | 电源控制 | 默认高，拉低关核心板 | **严禁 GPIO/外部拉低** |
| 24 | GPIO6 | P4 GPIO6 | GPIO6/SPI2_HOLD/LP_GPIO6/TOUCH_CH4 | **板载 I2C SDA（ESP_I2C_SDA）**，保留 |
| 25 | GPIO0 | P4 GPIO0 | GPIO0/LP_GPIO0/XTAL_32K_N | 暂不分配 |
| 26 | GPIO7 | P4 GPIO7 | GPIO7/SPI2_CS/LP_GPIO7/TOUCH_CH5 | **板载 I2C SCL（ESP_I2C_SCL）**，保留 |
| 27 | GPIO1 | P4 GPIO1 | GPIO1/LP_GPIO1/XTAL_32K_P | 暂不分配 |
| 28 | GPIO8 | P4 GPIO8 | GPIO8/UART0_RTS/SPI2_D/LP_GPIO8/TOUCH_CH6 | 候选，需查复用 |
| 29 | GPIO2 | P4 GPIO2 | GPIO2/MTCK/LP_GPIO2/TOUCH_CH0 | 暂不分配 |
| 30 | GPIO11 | P4 GPIO11 | GPIO11/UART1_RXD/SPI2_WP/LP_GPIO11/TOUCH_CH9 | 候选，需查复用 |
| 31 | GPIO3 | P4 GPIO3 | GPIO3/MTDI/LP_GPIO3/TOUCH_CH1 | 暂不分配 |
| 32 | GPIO20 | P4 GPIO20 | GPIO20/ADC1_CH4 | 候选数字输入/ADC |
| 33 | GPIO4 | P4 GPIO4 | GPIO4/MTMS/LP_GPIO4/TOUCH_CH2 | 暂不分配 |
| 34 | GPIO21 | P4 GPIO21 | GPIO21/ADC1_CH5 | **光电输入候选** |
| 35 | GPIO9 | P4 GPIO9 | GPIO9/UART0_CTS/SPI2_CK/LP_GPIO9/TOUCH_CH7 | 候选，需查复用 |
| 36 | GPIO22 | P4 GPIO22 | GPIO22/ADC1_CH6 | **MOSFET/执行器输出候选** |
| 37 | GPIO10 | P4 GPIO10 | GPIO10/UART1_TXD/SPI2_Q/LP_GPIO10/TOUCH_CH8 | 候选，需查复用 |
| 38 | GPIO23 | P4 GPIO23 | GPIO23/ADC1_CH7/REF_50M_CLK | **报警/状态输出候选（暂不启用）** |
| 39 | GND | 地 | GND | 地 |
| 40 | GND | 地 | GND | 地 |

## 3. J3 40-pin（P4）

| Pin | 丝印/网络 | 芯片/类型 | 手册功能 | 项目状态 |
|---:|---|---|---|---|
| 1 | DC_5V | 电源 | 5V | 电源；不是 GPIO |
| 2 | GPIO54 | P4 GPIO54 | GMAC_PHY_RXER/ADC2_CH5/ANA_COMP1 | 首版不分配 |
| 3 | DC_5V | 电源 | 5V | 电源 |
| 4 | GPIO53 | P4 GPIO53 | GMAC_PHY_RXD1/ADC2_CH4/ANA_COMP1 | 首版不分配 |
| 5 | P4_EN | P4 EN | 使能，内部 10k 上拉 | 复位/使能，不作 GPIO |
| 6 | GND | 地 | GND | 地 |
| 7 | GPIO35_BOOT | P4 GPIO35 | GPIO35/SPI2_IO5/GMAC_TXD1；内部 10k 上拉 | **BOOT**，避免外设影响启动 |
| 8 | GND | 地 | GND | 地 |
| 9 | IO38_U0_RXD | P4 GPIO38 | UART0 RX；烧录 | 调试/烧录，保留 |
| 10 | GPIO52 | P4 GPIO52 | GMAC_RXD0/ADC2_CH3/ANA_COMP0 | 首版不分配 |
| 11 | IO37_U0_TXD | P4 GPIO37 | UART0 TX；烧录 | 调试/烧录，保留 |
| 12 | GPIO51 | P4 GPIO51 | GMAC_RXDV/ADC2_CH2/ANA_COMP0 | **CAM_IO1**，保留 |
| 13 | GND | 地 | GND | 地 |
| 14 | GPIO50 | P4 GPIO50 | GMAC_RMII_CLK/ADC2_CH1 | **CAM_IO0**，保留 |
| 15 | GPIO36 | P4 GPIO36 | SPI2_IO6/GMAC_TXER；内部 10k 上拉 | 首版不分配 |
| 16 | GPIO49 | P4 GPIO49 | GMAC_TXEN/ADC2_CH0 | 首版不分配 |
| 17 | GPIO34 | P4 GPIO34 | SPI2_IO4/GMAC_TXD0 | 首版不分配 |
| 18 | GPIO48 | P4 GPIO48 | SD1_CDATA7/GMAC_RXER | 首版不分配 |
| 19 | GPIO33 | P4 GPIO33 | SPI2_WP/GMAC_TXEN | 首版不分配 |
| 20 | GPIO47 | P4 GPIO47 | SD1_CDATA6/GMAC_RXD1 | 首版不分配 |
| 21 | GPIO32 | P4 GPIO32 | SPI2_HOLD/GMAC_RMII_CLK | 首版不分配 |
| 22 | GPIO46 | P4 GPIO46 | SD1_CDATA5/GMAC_RXD0 | 首版不分配 |
| 23 | GPIO31 | P4 GPIO31 | SPI2_Q/GMAC_RXER | 首版不分配 |
| 24 | GPIO45 | P4 GPIO45 | SD1_CDATA4/GMAC_RXDV | 首版不分配 |
| 25 | GPIO30 | P4 GPIO30 | SPI2_CK/GMAC_RXD1 | 首版不分配 |
| 26 | GPIO44 | P4 GPIO44 | SD1_CCMD/GMAC_RMII_CLK | 首版不分配 |
| 27 | GPIO29 | P4 GPIO29 | SPI2_D/GMAC_RXD0 | 首版不分配 |
| 28 | GPIO43 | P4 GPIO43 | SD1_CCLK/GMAC_TXER | 首版不分配 |
| 29 | GPIO28 | P4 GPIO28 | SPI2_CS/GMAC_RXDV | 首版不分配 |
| 30 | GPIO42 | P4 GPIO42 | SD1_CDATA3/GMAC_TXD1 | 首版不分配 |
| 31 | GPIO27 | P4 GPIO27 | USB1P1_P1 | **USB 复用，避免占用** |
| 32 | GPIO41 | P4 GPIO41 | SD1_CDATA2/GMAC_TXD0 | 首版不分配 |
| 33 | GPIO26 | P4 GPIO26 | USB1P1_N1 | **USB 复用，避免占用** |
| 34 | GPIO40 | P4 GPIO40 | SD1_CDATA1/GMAC_TXEN | 首版不分配 |
| 35 | GPIO25 | P4 GPIO25 | USB1P1_P0 | **USB 复用，避免占用** |
| 36 | GPIO39 | P4 GPIO39 | SD1_CDATA0/REF_50M_CLK | 首版不分配 |
| 37 | GPIO24 | P4 GPIO24 | USB1P1_N0 | **USB 复用，避免占用** |
| 38 | ESP_LDO_VO4 | 板载 LDO 输出 | 0.5–2.7V 或 3.3V，最大 0.2A | **不是 GPIO/5V**；负载 ≤0.2A |
| 39 | GND | 地 | GND | 地 |
| 40 | GND | 地 | GND | 地 |

## 4. 调试/烧录接口

### J7（C5 UART Debug，1.25mm 1×7P）

| Pin | 信号 | 说明 |
|---:|---|---|
| 1 | GND | 地 |
| 2 | C5_IO28_BOOT | C5 BOOT |
| 3 | C5_EN | C5 使能/复位 |
| 4 | C5_U0RXD | C5 GPIO12，调试/烧录 RX |
| 5 | C5_U0TXD | C5 GPIO11，调试/烧录 TX |
| 6 | NC | 不连接 |
| 7 | VCC_5V | 供电端；接线前核对调试器供电方向 |

### J8（P4 UART Debug，1.25mm 1×7P）

| Pin | 信号 | 说明 |
|---:|---|---|
| 1 | GND | 地 |
| 2 | GPIO35_BOOT | P4 BOOT |
| 3 | P4_EN | P4 使能/复位 |
| 4 | IO38_U0_RXD | P4 GPIO38，调试/烧录 RX |
| 5 | IO37_U0_TXD | P4 GPIO37，调试/烧录 TX |
| 6 | NC | 不连接 |
| 7 | VCC_5V | 供电端；接线前核对调试器供电方向 |

烧录方式：
- P4：J8 + 启明云端烧录工具；或 USB-C（J1）+ 按住 BOOT(SW2) 再按 EN(SW1) 进入下载。
- C5：J7 + 烧录工具。
- 其他 USB-TTL：上电前将 BOOT 接地，再上电进入下载。

## 5. 关键板载信号与占用

| 信号 | 引脚 | 用途 | 结论 |
|---|---|---|---|
| ESP_I2C_SDA | P4 GPIO6 / J2-24 | 板载 I2C 数据 | 保留，不重复分配 |
| ESP_I2C_SCL | P4 GPIO7 / J2-26 | 板载 I2C 时钟 | 保留，不重复分配 |
| CAM_IO0 | P4 GPIO50 / J3-14 | 摄像头控制 | 保留 |
| CAM_IO1 | P4 GPIO51 / J3-12 | 摄像头控制 | 保留 |
| UART0 RX/TX | P4 GPIO38/37 / J3-9/11 | 调试/烧录 | 保留 |
| UART0 RX/TX | C5 GPIO12/11 / J2-11/9 | 调试/烧录 | 保留 |
| P4 BOOT | P4 GPIO35 / J3-7、J8-2 | 启动 strap，内部 10k 上拉 | 不得接强下拉/驱动 |
| C5 BOOT | C5 GPIO28 / J2-7、J7-2 | 启动 strap | 不得接强下拉/驱动 |
| P4 EN | J3-5、J8-3 | 复位 | 不作 GPIO |
| C5 EN | J2-5、J7-3 | 复位 | 不作 GPIO |
| PWR_CTRL | J2-23 | 核心板电源 | 严禁 GPIO/外部拉低 |

## 6. 候选分配与检查

| 用途 | 候选 | 排针 | 方向 | 检查项 | 结论 |
|---|---|---|---|---|---|
| 调试输入（不参与触发） | P4 GPIO21 | J2-34 | 输入 | 非 boot strap；ADC1_CH5；3.3V 逻辑；上电默认高阻 | 历史候选；D-006 后 P4 仅为通信桥，不接触发输入；5/12/24V 必须光耦/电平转换 |
| MOSFET/执行器输出 | P4 GPIO22 | J2-36 | 输出 | 非 boot strap；ADC1_CH6；上电默认高阻 | 候选；栅极 10k 下拉，只驱动模块逻辑输入 |
| 报警/状态 | P4 GPIO23 | J2-38 | 输出 | 非 boot strap；ADC1_CH7/REF_50M_CLK | 候选，暂不启用；避免与 50MHz 参考时钟复用 |
| 备用 | P4 GPIO20 | J2-32 | 双向 | ADC1_CH4 | 可用性待核 |

逐项检查：
1. **启动 strap**：P4 GPIO35（J3-7）是 BOOT，不能作为普通输出；GPIO21/22/23 不在 strap 列表。
2. **上电默认**：P4 复位后 GPIO 高阻；MOSFET 栅极必须 10k 下拉，确保上电不误动作。
3. **调试口冲突**：GPIO37/38 是 UART0，GPIO6/7 是板载 I2C，GPIO50/51 是 CAM_IO0/1，均不得占用。
4. **USB 复用**：J3-31/33/35/37（GPIO27/26/25/24）标 USB1P1，避免使用。
5. **电压**：P4 GPIO 为 3.3V；外部 5V/12V/24V 信号不得直连。
6. **ADC**：GPIO21/22/23 可作 ADC1，但量程/校准未验证；工业 4–20mA/0–10V 需前端调理。
7. **P4/C5 边界**：P4 GPIO12→C5 GPIO0（唤醒）、P4 GPIO13→C5 CHIP_PU（复位）、P4 GPIO14–19↔C5 GPIO8/7/14/13/9/10（SDIO）为板内连接，不得外接。

### 6.1 接线建议（正式接线前需硬件 Review + 用户批准）

**光电传感器（NPN 开集电极，24V 供电）——D-006 后仅调试用，不接入正式触发链路**
```
传感器 +V(24V) ── 传感器
传感器 OUT ──┬── 10k 上拉到 3.3V
             ├── 1k 串联 ── P4 GPIO21 (J2-34)
             └── 3.3V TVS 到 GND
传感器 GND ── 24V 地 ── 光耦/隔离模块 ── P4 GND
```
- PNP/推挽输出必须分压+钳位或光耦；不得直连。
- 长线加 100nF 低通/施密特整形。

**MOSFET/执行器（低边）**
```
P4 GPIO22 (J2-36) ── 100Ω ── MOSFET 模块 IN
P4 GPIO22 ── 10k 下拉 ── GND
模块 V+ ── 执行器电源（12/24V 独立）
模块 OUT ── 执行器 ── 电源+
执行器两端并联续流二极管
模块 GND ── 执行器电源地 ── P4 GND（共地）
```
- GPIO 只驱动模块逻辑输入；负载电流由外部电源承担。
- 高边驱动需 P-MOSFET/高边开关与电平转换。

**报警/状态**
- NPN/MOSFET 驱动 LED/蜂鸣器，基极串 1k；负载独立供电，共地。
- GPIO 绝对最大电流未在本表确认，按 ≤8mA 设计并查 ESP32-P4 数据手册。

## 7. 摄像头与显示

### J4 MIPI-CSI（22P，0.5mm，0.3mm）

从用户指南/xlsx 可确认：
- 22P FPC，0.5mm 间距，0.3mm 厚度。
- 原理图含 CSI 差分数据/时钟、CAM_IO0/1（P4 GPIO50/51）、ESP_I2C_SCL/SDA（P4 GPIO6/7）、3.3V 与 GND。

**ATK-MC5645 兼容性核对（逐项）**

> 下表第 2 列是 **ATK-MC5645 模块侧 J2-FPC 针序**，来源：《ATK-MCOV5645-MIPI 规格书 V1.0》第 9 页“四、引脚定义”表（`J2-FPC 接口号`列），**不是 WTDK J4 的针序**。J4 侧目前只有网络名，没有 22P 针号表；两者不能按编号直接对应。

| 项 | ATK-MC5645（模块侧） | WTDK J4（板侧） | 结论 |
|---|---|---|---|
| 连接器 | 22P FPC 0.5mm + 2×11P 2.0mm 排针 | 22P FPC 0.5mm | 机械形式相同，**针序未确认** |
| FPC 针序（J2-FPC，模块侧） | 1–6 悬空、7 GND、8 CSI_CLK_P、9 CSI_CLK_N、10 GND、11 CSI_D0_P、12 CSI_D0_N、13 GND、14 CSI_D1_P、15 CSI_D1_N、16 GND、17 CSI_CLK、18 CSI_RST、19 CSI_PWDN、20 I2C_SCL、21 I2C_SDA、22 VCC_3V3 | 原理图仅给网络名，**未给 22P 针号表** | **不通过（资料不足）** |
| Lane 数/极性 | 2-lane（D0/D1） | 未确认 | `UNVERIFIED` |
| MCLK | 外部时钟输入 pin 17 | 未确认 | `UNVERIFIED` |
| I2C 地址 | 0x3C | ESP_I2C 可用 | 地址可能兼容，需扫描确认 |
| RESET/PWDN | pin 18/19，RESET 低有效、PWDN 高有效 | CAM_IO0/1 用途未确认 | `UNVERIFIED` |
| 供电 | 3.3V（模块自带 LDO） | J4 有 3.3V | 电压形式可能兼容，电流/上电时序未测 |
| ESD/保护 | 模块无 | 板端未确认 | 需外加 |

结论：**仅接口名称/尺寸相同，不能判定兼容**；在取得 J4 针号定义或实测导通前，不得插入 ATK-MC5645。替代方案：① 采购 WTDK 官方/已验证的 P4 CSI 摄像头；② 用示波器/万用表逐针核 J4 后做转接板；③ 改用 USB 摄像头（P4 USB Host）做算法验证，硬件对比阶段再回到 MIPI。

### U4 MIPI-DSI（15P，1mm，0.3mm）

- 15P FPC，1mm 间距，0.3mm 厚度；LCD 扩展板针序/电压未确认。
- 需确认：DSI lane 数、背光 5V/12V、触摸 I2C 地址、复位/使能极性。
- 在拿到 LCD 规格书前，显示方案标 `UNVERIFIED`；替代：HDMI（如板卡支持）或串口屏做调试显示。

## 8. 版本与资料风险

| ID | 风险 | 说明 | 处置 |
|---|---|---|---|
| W-01 | 用户指南 V1.0 vs 原理图 S1-1V3 V1.1 | 文件名版本不一致；引脚表可能随版本变化 | 核对 PCB 丝印；以实物导通为准 |
| W-02 | C5_IO2 手册描述重复 | J2-4 功能描述与 C5_IO1 相同，疑似笔误 | 保留原文；向厂商确认；不自行改写 |
| W-03 | 3.3V/5V 电源能力未知 | 用户指南未给 LDO/电流预算 | 实测；外设独立供电 |
| W-04 | P4 GPIO 上电默认/驱动能力未测 | 仅有 strap 说明 | 上电示波器测；查数据手册 |
| W-05 | J4 针序缺失 | 无法与 ATK-MC5645 对针 | 不接线；取得针号表或实测 |
| W-06 | SDK PinMux 未核对 | GPIO6/7、50/51 可能被摄像头驱动占用 | 读 ESP-IDF dts/Kconfig；跑回环 |
| W-07 | P4/C5 内部 SDIO 连接 | GPIO14–19 与 C5 相连 | 不外接；不用作普通 IO |

## 9. 未能确认项

| ID | 项目 | 状态 |
|---|---|---|
| W-08 | J2-1/3 VCC_3V3 是输入还是输出、可提供电流 | `UNVERIFIED` |
| W-09 | J3-1/3 DC_5V 是否直接来自 D5/Type-C、是否防反接 | `UNVERIFIED` |
| W-10 | J3-38 LDO_VO4 默认电压与配置方式 | `UNVERIFIED` |
| W-11 | P4 GPIO21/22/23 的 ADC 校准与量程 | `UNVERIFIED` |
| W-12 | J4/U4 的完整针号与 lane 映射 | `UNVERIFIED` |
| W-13 | 板载 12V→5V→3.3V 电源树与总电流 | `UNVERIFIED` |
| W-14 | C5 与 P4 的 Wi-Fi/蓝牙共存与天线 | `UNVERIFIED` |

## 10. 参考来源

- 用户指南（仓库外）：`E:\qiansaixuanti\ESP32-P4\WTDKP4C5-S1使用指南_V1.0.pdf`
- 核心板规格书（仓库外）：`E:\qiansaixuanti\ESP32-P4\WT01P4C5-S1规格书_V1.0.pdf`
- 载板原理图（仓库外）：`E:\qiansaixuanti\ESP32-P4\WTDKP4C5-S1-1V3_SCH_V1.1.pdf`
- 引脚分配表：[`WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx`](./wtdk/WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx)
- 早期整理：[`IO_PIN_MAP_WTDKP4C5-S1.md`](./wtdk/IO_PIN_MAP_WTDKP4C5-S1.md)
- 官方 GitHub：<https://github.com/wireless-tag-com/WTDKP4C5-S1>
- 官网：<https://www.wireless-tag.com>