# 硬件基线与接口核验（T02）

| 项目 | 内容 |
|---|---|
| 文档状态 | **DRAFT / UNVERIFIED**（资料级基线；无实物接入，未上电、未测量） |
| 版本 | V0.1 |
| 日期 | 2026-11-24 |
| 负责人 | hardware_agent（硬件工程师） |
| 适用范围 | K230 平台 + ESP32-P4/C5 平台，工业视觉缺陷检测演示系统 |
| 结论 | 资料级接口关系可支撑接线草案与 BOM；**实物身份、电平、电流、温度、时延均未验证**。正式接线前必须完成本文件“9. 未验证项”与 `wiring_draft.md` 的复核清单，并由用户批准。 |

> 本文只记录“资料能证明什么”和“资料不能证明什么”。所有未实测项均显式标注 `UNVERIFIED`，不得据此直接写驱动或上电接线。引脚级明细见：
> - [`hardware/k230/IO_PIN_MAP.md`](../k230/IO_PIN_MAP.md)
> - [`hardware/IO_PIN_MAP.md`](../IO_PIN_MAP.md)
> - [`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md`](../wtdk/IO_PIN_MAP_WTDKP4C5-S1.md)

## 1. 实物与资料清单

| 平台 | 板卡/器件 | 资料依据 | 实物状态 |
|---|---|---|---|
| K230 | 01Studio CanMV-K230-LP4-V3.0 | 原理图标题 `SCH_CanMV-K230-LP4-V3.0`，7 页，日期 2024-05-09；01Studio 官方 wiki | **未接入**；型号/版本来自图纸标题，PCB 丝印未拍照核对 → `UNVERIFIED` |
| K230 摄像头 | 板载 24P 摄像头（官方标配 GC2093；原理图 CAMERA1 按 OV5647 脚序标注） | 原理图页 4；官方 wiki 产品参数/配件页 | 实物型号、镜头、排线未核对 → `UNVERIFIED` |
| K230 显示屏 | 01Studio 3.5" MIPI（800×480，ST7701S，FT53xx 触摸）或 2.4"（640×480，ST7701S，CST128） | 官方 wiki 配件页 | 实物尺寸/型号未核对 → `UNVERIFIED` |
| P4/C5 | 启明云端 WTDKP4C5-S1（核心板 WT01P4C5-S1） | 《WTDKP4C5-S1 使用指南 V1.0》；《WT01P4C5-S1 规格书 V1.0》；`WTDKP4C5-S1-1V3_SCH_V1.1.pdf` | **未接入**；核心板容量型号（N16R16/N16R32）与 PCB 版本未核对 → `UNVERIFIED` |
| P4 摄像头 | 正点原子 ATK-MCOV5645-MIPI-V1.0（OV5645，500 万像素，2-lane） | 《ATK-MCOV5645-MIPI 规格书 V1.0》 | 实物与排线未核对；与 J4 兼容性未验证 → `UNVERIFIED` |
| P4 显示屏 | 未定型；WTDK U4 为 15P/1mm MIPI-DSI | 使用指南第 7 页 | 无实物、无型号 → `UNVERIFIED` |
| 电源 | K230：5V/1A 起；WTDK：DC 12V 或 USB-C 5V | 官方 wiki 供电页；WTDK 使用指南 | 无电源、无功率计 → `UNVERIFIED` |

**实物照片缺失说明**：截至本报告，工作站未枚举到任何开发板、摄像头、LCD 或 USB-UART 桥（仅有蓝牙虚拟串口 COM3/4/8/9/10/14）。因此“关键器件实物照片”一项无法完成；本文件用**型号 + 官方资料链接**替代，实物照片列入阻塞项（见第 10 节）。

## 2. 系统连接拓扑（资料级）

```
                    ┌─────────────────────────────┐
                    │  K230 平台                   │
  ［光电/接近传感器］→│ JP1 3.3V GPIO（触发输入候选 52） │
  ［MOSFET 执行器］ ←│ JP1 3.3V GPIO（候选 53）      │
                    │ CSI2 24P：板载摄像头          │
                    │ J1 31P：MIPI-DSI + 触摸       │
                    │ USB-C：供电/IDE；CH342K 串口  │
                    └──────────────┬──────────────┘
                                   │ 仅网络/结果对比；无电气互联
                    ┌──────────────┴──────────────┐
                    │  WTDKP4C5-S1 平台            │
  ［通信桥］        │ J2-34 仅保留调试输入（D-006） │
  ［MOSFET 执行器］ ←│ J2-36 P4 GPIO22（3.3V 输出）  │
                    │ J4 22P CSI：ATK-MC5645（待核）│
                    │ U4 15P DSI：LCD（待定）       │
                    │ J8/J7：P4/C5 调试串口         │
                    │ DC 12V 或 USB-C 5V           │
                    └─────────────────────────────┘
```

**重要**：两平台是“同一场景、同一相机参数、各自独立推理”的对比关系，**不做板间电气直连**。D-006 后 P4/C5 仅作通信桥、不接触发输入；K230 的触发链路由光电传感器独立进入（见 [`photoelectric_sensor.md`](./photoelectric_sensor.md)），不得把两块板的 3.3V GPIO 对接。

## 3. K230 平台接口基线

### 3.1 板卡与供电

| 项目 | 结论 | 电压/电平 | 来源 |
|---|---|---|---|
| 板卡型号 | 01Studio CanMV-K230-LP4-V3.0 | — | 原理图标题页；[官方产品页](https://wiki.01studio.cc/docs/canmv_k230/intro/canmv_k230) |
| 主控/内存 | K230（双核 RISC-V，1.6GHz + 800MHz）；原理图 LPDDR4 为 K4F8E304HB-MGCJ（8Gb=1GB） | — | 原理图页 2；官方产品页（1GB/2GB 可选） |
| 供电 | USB-C 5V，或 5V/GND 排针；官方要求 5V、>1A | **5V**；逻辑 **3.3V** | [官方供电页](https://wiki.01studio.cc/docs/canmv_k230/getting_start/power_supply) |
| 建议电源 | 5V/2A 以上（摄像头 + LCD + 风扇 + 外设同时工作） | 5V | 工程建议，`UNVERIFIED`（未测功耗） |
| 尺寸/重量 | 85×56×15mm（PCB 尺寸），31g | — | 官方产品页 |
| 存储 | MicroSD，最大 512GB | 3.3V 卡接口 | 官方产品页；原理图页 6 TF 卡 |
| 无线 | 2.4GHz WiFi（板载天线；原理图 U14 TL8821/TL8189） | 3.3V | 官方产品页；原理图页 6 |
| 以太网 | 官方 wiki 写“需外接 USB 转以太网卡”；原理图页 7 画有 RTL8152B + RJ45 | 3.3V/1.8V | **资料冲突**，实物是否板载 RJ45 待核 → `UNVERIFIED` |

### 3.2 40-pin GPIO（JP1）

| 项目 | 结论 | 电压/电平 | 来源 |
|---|---|---|---|
| 连接器 | 2×20P，2.54mm，兼容树莓派 40-pin 排列 | 3.3V 逻辑 | 官方产品页；原理图页 2 |
| 电源脚 | JP1-1 `VDD_5V`、JP1-3 `VDD_3V3`、JP1-2/4 `GND`；官方图仅强调“2 个红色排针为 5V” | 5V / 3.3V | 原理图页 2；官方供电页；**引脚对应需万用表核验** |
| GPIO | JP1 共 32 个 GPIO（pin 5–36，Bank0/1/2/3/4/5） | **3.3V**，非 5V 容忍 | 原理图页 2；`hardware/k230/IO_PIN_MAP.md` |
| ADC | JP1-38/39/40 = ADC1/ADC2/ADC0 | **满量程 1.8V**，不是 3.3V | 原理图页 2；CM-K230 核心板引脚表（同 SoC） |
| 已占用 | GPIO35（JP1-14）= 板载 WS2812B；GPIO38/39=UART0→CH342K；GPIO50/51=UART3→CH342K；GPIO54–59=TF 卡；GPIO21/22/23/24/25=摄像头/ LCD/HDMI 控制；GPIO7/8=I2C4；GPIO36/37=I2C3 | 3.3V | 原理图页 2/4/6；`hardware/k230/IO_PIN_MAP.md` |
| 启动脚 | K230 `GPIO0/BOOT0`、`GPIO1/BOOT1` 决定启动介质；**未引到 JP1** | 1.8V/3.3V 域待核 | 原理图页 2；CM-K230 引脚表 |

### 3.3 摄像头接口

| 接口 | 连接器/针数 | 电压/电平 | 结论 | 来源 |
|---|---|---|---|---|
| CSI2（板载） | 24P BTB `BTB-DF30FC-24DS-0.4V(81)`（CAMERA1） | 3.3V / 1.8V（模组内部 LDO） | 2-lane CSI；官方标配 GC2093；原理图按 OV5647 脚序标注；实际模组待核 | 原理图页 2/4；官方摄像头页 |
| CSI0（FPC1） | 22P，0.5mm，`FPC-05F-22PH20` | 3.3V；I2C0 1.8/3.3V 待核 | 2-lane；含 GPIO9/10/61、ADC4、CAM0 I2C | 原理图页 4 |
| CSI1（FPC2） | 22P，0.5mm，`FPC-05F-22PH20` | 3.3V；I2C1 1.8/3.3V 待核 | 2-lane；含 GPIO11/12/60、ADC5、CAM1 I2C | 原理图页 4 |
| 摄像头支持 | GC2093（标配/手动/AF）、OV5647（22P） | 3.3V | 官方 wiki 明确支持 | [官方摄像头页](https://wiki.01studio.cc/docs/canmv_k230/machine_vision/camera)、[配件页](https://wiki.01studio.cc/docs/canmv_k230/intro/module) |

### 3.4 显示接口

| 接口 | 连接器 | 电压/电平 | 结论 | 来源 |
|---|---|---|---|---|
| MIPI-DSI + 触摸（J1） | 31P，0.3mm，`FPC0.3-SMT-31P` | 3.3V / 5V（背光） | DSI 4-lane + TP I2C3 + CSI1 + GPIO11/12；3.5" 屏为 2-lane 800×480 | 原理图页 2/4；官方配件页 |
| HDMI | LT9611 + HDMI 座 | 3.3V/1.8V | 最高 1920×1080；DSI 转 HDMI | 原理图页 7；官方产品页 |
| 官方 LCD | 3.5" 800×480 ST7701S/FT53xx；2.4" 640×480 ST7701S/CST128 | 3.3V 逻辑，5V 背光 | 31P 排线，金手指朝下 | [官方配件页](https://wiki.01studio.cc/docs/canmv_k230/intro/module) |

### 3.5 USB、串口与下载

| 项目 | 结论 | 电压/电平 | 来源 |
|---|---|---|---|
| USB | 2×USB Type-C（J2/J3）；1×USB 2.0 HOST；Type-C 可供电/IDE/文件传输 | 5V | 原理图页 6；官方产品页 |
| USB-UART | CH342K（U11），两路 UART：UART0（GPIO38 TX/39 RX）、UART3（GPIO50 TX/51 RX） | 3.3V TTL（CH342K VIO=3.3V） | 原理图页 2/6 |
| 调试串口 | CPU0=UART0；CPU1=UART3；官方称“备用调试串口” | 3.3V TTL | 官方产品页 |
| 镜像/下载 | 通过 CanMV IDE/USB 烧录 MicroSD 镜像；UART 可看日志 | 5V/3.3V | 官方 wiki（镜像烧录页）；`UNVERIFIED` 具体按键/模式 |
| 启动介质 | 原理图 boot 表：BOOT0/1=00 SPI Nor、01 eMMC、10 SPI Nand、11 SD Card；板载 TF 卡 | — | 原理图页 2；实际出厂启动配置 `UNVERIFIED` |

## 4. WTDKP4C5-S1 平台接口基线

### 4.1 板卡、供电与逻辑

| 项目 | 结论 | 电压/电平 | 来源 |
|---|---|---|---|
| 板卡 | WTDKP4C5-S1 开发板；核心板 WT01P4C5-S1（ESP32-P4 + ESP32-C5） | — | 《WTDKP4C5-S1 使用指南 V1.0》；《WT01P4C5-S1 规格书 V1.0》 |
| 核心板型号 | WT01P4C5-S1-N16R16（16MB Flash/16MB PSRAM）或 -N16R32（16/32MB） | — | 规格书第 1 章；实物容量 `UNVERIFIED` |
| 供电 | DC 12V（D5），或 USB-C 5V（J1），或 J7/J8 的 5V 脚 | **12V 或 5V** | 使用指南第 5–7 页 |
| 核心板电流 | 外部供电典型 1.5A（5V） | 5V | 规格书电气参数；整板峰值 `UNVERIFIED` |
| 逻辑电平 | P4/C5 GPIO 均为 3.3V | **3.3V** | 规格书；J2/J3 表 |
| 尺寸 | 未在使用指南中给出 | — | `UNVERIFIED` |

### 4.2 排针与调试口

| 接口 | 连接器 | 电压/电平 | 结论 | 来源 |
|---|---|---|---|---|
| J2 | 2.54mm 2×20P | 3.3V 逻辑；1/3=VCC_3V3；23=PWR_CTRL | 混合引出 C5 IO + P4 GPIO | 使用指南第 8–9 页；xlsx `J2引脚` |
| J3 | 2.54mm 2×20P | 3.3V 逻辑；1/3=DC_5V；38=LDO_VO4 | 主要引出 P4 GPIO | 使用指南第 10–11 页；xlsx `J3引脚` |
| J7 | 1.25mm 1×7P | 3.3V TTL；7=5V | C5 UART0 调试/烧录（GPIO11 TX/GPIO12 RX） | 使用指南第 7 页；xlsx `调试接口` |
| J8 | 1.25mm 1×7P | 3.3V TTL；7=5V | P4 UART0 调试/烧录（GPIO37 TX/GPIO38 RX） | 使用指南第 7 页；xlsx `调试接口` |
| J2-23 PWR_CTRL | 核心板电源控制 | 默认高；拉低关断 | **严禁当普通 GPIO**，禁止外设直接拉低 | 使用指南；xlsx |
| J3-38 ESP_LDO_VO4 | 板载 LDO 输出 | 0.5–2.7V 或 3.3V，**最大 0.2A** | 不是 5V；不能给高电流外设供电 | 使用指南；xlsx |

### 4.3 摄像头与显示

| 接口 | 连接器 | 电压/电平 | 结论 | 来源 |
|---|---|---|---|---|
| J4 MIPI-CSI | 22P，0.5mm，0.3mm，翻盖下接 | 3.3V；CSI 差分 1.2V 共模（D-PHY，待核） | 原理图含 CSI 差分、CAM_IO0/1、ESP_I2C_SDA/SCL、3.3V/GND；**不保证 ATK-MC5645 针序兼容** | 使用指南第 7 页；xlsx `摄像头与电源` |
| U4 MIPI-DSI | 15P，1mm，0.3mm，翻盖下接 | 3.3V 逻辑；背光电压待定 | LCD 扩展；具体屏型号未定 | 使用指南第 7 页 |
| 摄像头 I2C | P4 GPIO6=SDA（J2-24）、GPIO7=SCL（J2-26） | 3.3V（上拉待核） | 原理图网络 `ESP_I2C_SDA/SCL` | 使用指南；xlsx |
| CAM_IO0/1 | P4 GPIO50（J3-14）、GPIO51（J3-12） | 3.3V | 摄像头控制/同步用途，保留 | 原理图；xlsx |
| P4 UART0 | GPIO37 TX（J3-11）、GPIO38 RX（J3-9） | 3.3V TTL | 烧录/调试，保留 | 使用指南；xlsx |
| P4 BOOT | GPIO35（J3-7） | 3.3V，内部 10K 上拉 | 启动模式，避免外设影响上电电平 | 规格书 strapping；xlsx |
| C5 UART0 | GPIO11 TX（J2-9）、GPIO12 RX（J2-11） | 3.3V TTL | 调试/烧录，保留 | 使用指南；xlsx |
| C5 BOOT | GPIO28（J2-7） | 3.3V | 启动模式；避免外设改变电平 | 规格书 strapping；xlsx |

### 4.4 P4–C5 内部连接

| 信号 | P4 侧 | C5 侧 | 说明 | 来源 |
|---|---|---|---|---|
| SDIO | GPIO14/15/16/17/18/19 | GPIO8/7/14/13/9/10 | 板载 C5 与 P4 的 SDIO 连接 | WT01P4C5-S1 规格书第 3 章 |
| 复位 | GPIO13 | CHIP_PU | P4 控制 C5 复位 | 规格书 |
| 唤醒 | GPIO12 | GPIO0 | P4 唤醒 C5 | 规格书 |
| C5 调试 | — | UART0 GPIO11/12 | 经 J7 引出 | 使用指南 |
| 协议 | — | — | 是否运行 esp-hosted / SDIO Wi-Fi 协议栈、吞吐与实时性 **未验证** | `UNVERIFIED` |

> 注意：P4 与 C5 的 GPIO 编号是**各自芯片**的编号，和 K230 的 GPIO 编号没有任何对应关系。禁止把 K230 的 `GPIO52` 与 P4 的 `GPIO52` 当成同一网络。

## 5. 供电与地

| 项目 | 建议 | 依据/备注 |
|---|---|---|
| K230 供电 | 5V/2A 适配器，Type-C 或 5V/GND 排针 | 官方要求 5V、>1A；摄像头/LCD/风扇叠加后留余量 |
| WTDK 供电 | 12V/2A 适配器（D5）或 5V/2A Type-C（J1） | 核心板 5V 典型 1.5A；12V 输入经板载 DC-DC |
| 是否共地 | 两平台各自供电时，**只共信号地会引入回流**；建议各自独立电源，调试串口共地即可 | 工程建议；未实测 |
| 是否共用 5V | 不推荐；若必须共用，需 5V/6A 以上、每路独立保险丝与去耦 | 工程建议；未实测 |
| 上电顺序 | 先传感器/执行器电源，再控制板；断电相反 | 防止 GPIO 反灌 |
| 保险/保护 | 每平台 5V 支路 2A 保险丝；DC 12V 支路 2A；反接保护 | 工程建议 |
| ESD | 所有外部接口加 TVS/ESD 阵列；传感器长线加 RC 滤波 | 工业现场建议 |

## 6. 摄像头兼容性结论

### 6.1 K230

- 板载 CSI2 为 24P BTB；官方标配 GC2093（24P），也支持 OV5647（22P）通过 CSI0/CSI1 的 22P FPC 接入。
- 原理图 CAMERA1 的 24P 脚序按 OV5647 标注（SDA/SCL、MDN0/MDP0、MCN/MCP、MDN1/MDP1、PWDN、HREF、VSYNC、RESET、DVDD/DOVDD/AVDD、PCLK、MCLK），但实物可能贴 GC2093；**不能凭丝印判定**。
- 若使用 ATK-MC5645：其 22P FPC 针序（1–6 NC、7 GND、8 CLK_P、9 CLK_N、10 GND、11 D0_P、12 D0_N、13 GND、14 D1_P、15 D1_N、16 GND、17 CSI_CLK、18 RST、19 PWDN、20 SCL、21 SDA、22 3.3V）与 01Studio OV5647 22P 模组**不保证一致**；不能直接插 CSI0/CSI1。结论：**接口形式可能匹配，电气针序未验证 → 禁止直连**。

### 6.2 WTDK / P4

- J4 为 22P/0.5mm/0.3mm，形式上与 ATK-MC5645 的 22P FPC 相同。
- ATK-MC5645 规格书明确“仅适配正点原子系列开发板/核心板，不支持其他产品二次开发”；其原配平台为 Xilinx MPSoC-P5，设备树 `ov5645@3c`、`data-lanes=<1 2>`、`link-frequencies=594MHz`、`reset GPIO_ACTIVE_LOW`、`pwdn GPIO_ACTIVE_HIGH`。
- J4 原理图只给出网络类别（CSI 差分、CAM_IO0/1、I2C、3.3V、GND），**没有针号映射文本**；无法确认 22P 的 pin 1 定义、lane 极性、MCLK 来源、RESET/PWDN 对应 CAM_IO0/1。
- 结论：**ATK-MC5645 与 WTDK J4 兼容性未验证（不通过）**。需要转接板/重新压线，并完成“只上电不点亮”的针序与电压测量后再插模块。替代方案：
  1. 使用 WTDK 官方/ESP32-P4 生态已验证的 22P CSI 摄像头（需厂商给出针序与 ESP-IDF 驱动）；
  2. 用逻辑分析仪/万用表核对 J4 与 MC5645 的 22 针，再决定是否做转接；
  3. K230 侧优先用官方 GC2093/OV5647，P4 侧另选已验证模组，保证两平台“同分辨率、同视场”即可，不要求同型号。

## 7. 显示兼容性结论

- K230 J1 为 31P/0.3mm，支持 DSI 4-lane + 触摸 I2C3 + 3.3V/5V；官方 3.5" 屏为 2-lane 800×480、ST7701S、FT53xx，31P 排线金手指朝下。
- WTDK U4 为 15P/1mm/0.3mm，与 K230 的 31P 屏**物理不兼容**；P4 侧 LCD 型号未定。
- 结论：两平台不能共用同一块 LCD；BOM 需分别采购。K230 屏型号可从官方 3.5"/2.4" 中选，但实物未核对 → `UNVERIFIED`。

## 8. 启动、下载与调试基线

| 平台 | 启动介质 | 下载/调试 | 注意事项 | 来源 |
|---|---|---|---|---|
| K230 | MicroSD（板载 TF）；原理图 boot 表还支持 SPI Nor/eMMC/Nand | CanMV IDE/USB 烧录 TF 镜像；UART0/UART3 经 CH342K 看日志 | 不要占用 GPIO38/39、GPIO50/51；启动脚 GPIO0/1 未引出 | 原理图页 2/6；官方 wiki |
| WTDK P4 | 内部 Flash（16MB） | J8 UART0（GPIO37/38）或 USB-C + BOOT/EN；GPIO35=BOOT | 不要占用 GPIO37/38；GPIO35 上电勿拉低 | 使用指南；规格书 |
| WTDK C5 | 内部 Flash | J7 UART0（GPIO11/12）；GPIO28=BOOT | 不要占用 GPIO11/12；GPIO28 上电勿动 | 使用指南；规格书 |

## 9. 未验证项（必须闭环）

| ID | 未验证项 | 影响 | 建议验证方法 | 替代方案 |
|---|---|---|---|---|
| U-01 | 两平台实物型号/PCB 版本/丝印 | 引脚表可能对应错版本 | 拍照 + 对照原理图标题/版本 | 以实物丝印为准，重出引脚表 |
| U-02 | K230 JP1-1/3 与 2/4 的 5V/3.3V/GND 对应 | 反接烧板 | 万用表通断/电压 | 只用官方 Type-C 供电，暂不用排针供电 |
| U-03 | K230 GPIO26–31 是否被板载 WiFi SDIO 占用 | 误用导致 WiFi/GPIO 冲突 | 查 U14 原理图/BOM，测上电电平 | 避开 26–31 |
| U-04 | K230 GPIO14–20 是否被 QSPI 启动介质占用 | 启动失败/引脚不可用 | 查 BOM/启动配置，测上电电平 | 避开 14–20 |
| U-05 | K230 板载摄像头是 GC2093 还是 OV5647 | 驱动/分辨率不匹配 | 读 sensor ID（CanMV `Sensor`） | 用官方 GC2093 |
| U-06 | K230 LCD 型号/针序 | 点不亮/反接 | 对照 31P 排线针序，限流上电 | 用官方 3.5" 屏 |
| U-07 | K230 是否板载 RJ45（wiki 与原理图冲突） | 网络方案不确定 | 实物检查 | USB 转以太网 |
| U-08 | WTDK 核心板容量/PCB 版本 | 内存/引脚差异 | 读丝印/`esptool` | 按 N16R16 保守设计 |
| U-09 | WTDK J2-1 VCC_3V3 的方向与电流能力 | 外设供电不足/反灌 | 万用表/原理图电源树 | 外设独立 3.3V LDO |
| U-10 | WTDK P4–C5 SDIO 协议/吞吐 | 双核协同性能 | 跑 esp-hosted 示例/测吞吐 | C5 仅作独立 WiFi，不依赖 P4 |
| U-11 | ATK-MC5645 与 J4 针序/极性/MCLK/RESET/PWDN | 插错烧摄像头/板 | 逐针通断 + 示波器 | 换已验证模组/转接板 |
| U-12 | 两平台功耗、温升、时延 | 无法出性能对比结论 | INA219/功率计 + 热电偶 + 计时 | 先做资料级对比，实测后补 |
| U-13 | K230/WTDK 的 SDK PinMux 实际配置 | 复用功能冲突 | 读 dts/pinmux 配置，跑 GPIO 测试 | 只用确认过的 GPIO |

## 10. 阻塞与风险

| 等级 | 风险 | 影响 | 缓解 |
|---|---|---|---|
| 阻塞 | 无实物接入，无法拍照/上电/测量 | T02 实物验收项无法完成；T03 起的接线、功耗、温度、时延测试无法开始 | 用户接入两套板卡+摄像头+LCD+电源+USB-UART；或明确接受“资料级 T02” |
| 高 | ATK-MC5645 与 WTDK J4 兼容性未知 | 摄像头可能无法点亮，甚至反灌 | 先做针序/电压核验；准备替代模组 |
| 高 | K230 JP1 电源脚对应未实测 | 反接 5V/3.3V 烧板 | 只用 Type-C 供电；排针供电前万用表核验 |
| 高 | K230 GPIO26–31 / 14–20 可能被板载功能占用 | 选错引脚导致启动/WiFi 异常 | 候选只用 52/53/46/47；上电前测电平 |
| 中 | WTDK 用户指南 V1.0 与原理图 V1.1 版本不一致 | 引脚/电源定义可能不同 | 以实物丝印为准，向厂商确认 |
| 中 | K230 wiki 与原理图以太网方案冲突 | 网络方案返工 | 实物确认；优先 USB 网卡 |
| 中 | 无功耗/温度数据 | 20 天计划的性能对比缺少关键指标 | 尽快补功率计/热电偶 |
| 低 | 亚克力/外壳/散热片未采购 | 演示环境不完整 | BOM 已列，按需采购 |

## 11. 结论与下一步

1. **资料级基线成立**：两平台的供电、逻辑电平、摄像头/显示接口形式、调试串口、启动方式均有官方资料或原理图依据。
2. **不能直接进入正式接线**：JP1 电源脚、K230 板载占用、ATK-MC5645 针序、WTDK 版本四项未闭环；按 `docs/hardware/reports/2026-11-24_K230_WTDK_IO_review.md` 的结论，当前为“有条件通过（仅资料级）”。
3. **建议用户批准的前置条件**：
   - 接入实物并拍照；
   - 万用表核验 JP1-1/2/3/4 与 J2-1/3、J3-1/3/38；
   - 确认 K230 摄像头/LCD 型号与排线方向；
   - 确认 WTDK 核心板版本与摄像头模组；
   - 完成 `wiring_draft.md` 的“上电前检查表”。
4. 在上述条件满足前，软件侧只允许使用“已确认的调试串口/官方摄像头示例”，不得把候选 GPIO 写入驱动。

## 12. 参考来源

### 12.1 本地资料（已归位/外部）

| 资料 | 路径 | 用途 |
|---|---|---|
| K230 原理图 V3.0（7 页，2024-05-09） | [`hardware/k230/SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf`](../k230/SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf) | JP1、CSI/DSI、USB/UART、电源 |
| WTDK IO 表 | [`hardware/wtdk/WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx`](../wtdk/WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx) | J2/J3/J7/J8 逐针 |
| WTDK 原始引脚说明 | [`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md`](../wtdk/IO_PIN_MAP_WTDKP4C5-S1.md) | 初稿 V0.1 |
| WTDK 使用指南 V1.0 | `E:\qiansaixuanti\ESP32-P4\WTDKP4C5-S1使用指南_V1.0.pdf`（外部，未入库） | 板卡组件、接口、烧录 |
| WT01P4C5-S1 规格书 V1.0 | `E:\qiansaixuanti\ESP32-P4\WT01P4C5-S1规格书_V1.0.pdf`（外部） | 电气参数、P4/C5 互连、strapping |
| WTDK 原理图 S1-1V3 V1.1 | `E:\qiansaixuanti\ESP32-P4\WTDKP4C5-S1-1V3_SCH_V1.1.pdf`（外部） | 网络名、J4/U4 |
| ATK-MC5645 规格书 V1.0 | `E:\qiansaixuanti\ATK-MC5645\【正点原子】ATK-MCOV5645-MIPI规格书V1.0.pdf`（外部） | 摄像头针序、电气 |
| OV5645 数据手册 | `E:\qiansaixuanti\ATK-MC5645\2，OV5645参考资料\OV5645_CSP3_DS_2.01_.pdf`（外部） | sensor 电气/时序 |

### 12.2 官方 wiki / 在线资料

- 01Studio CanMV K230 产品参数：<https://wiki.01studio.cc/docs/canmv_k230/intro/canmv_k230>
- 01Studio CanMV K230 摄像头：<https://wiki.01studio.cc/docs/canmv_k230/machine_vision/camera>
- 01Studio CanMV K230 供电：<https://wiki.01studio.cc/docs/canmv_k230/getting_start/power_supply>
- 01Studio CanMV K230 配件（LCD/摄像头/延长线）：<https://wiki.01studio.cc/docs/canmv_k230/intro/module>
- K230 CanMV 官方文档：<https://www.kendryte.com/k230_canmv/zh/main/index.html>
- 启明云端 WTDKP4C5-S1 资料：<https://github.com/wireless-tag-com/WTDKP4C5-S1>
- 启明云端官网：<https://www.wireless-tag.com>

> 说明：在线 wiki 于 2026-11-24 抓取，页面可能更新；以实物和随板资料为准。