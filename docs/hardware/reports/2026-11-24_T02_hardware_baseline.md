# T02 任务报告 · 硬件基线与接口资料核验

- 成员：`hardware_agent`　日期：2026-11-24　任务：T02　状态：**完成（资料级；实物核验待补）**　验收：**completed，非 VERIFIED**（待独立复核/Lead 验收）
- 任务来源：团队任务 `t2`，attempt `31ccbb5d-45c6-4b53-9d0b-7bc9c7867651`
- 工作区：`E:\Industrial monitoring`　分支：`main`　HEAD：`0078382`（未新增 commit）
- 结论先行：两平台资料级基线成立；**仍禁止正式接线/上电**，需先完成本报告第 6 节的实物核验与用户批准。

## 0. Preflight（追溯补记）

> 说明：T02 启动时治理尚未激活，未执行本宪法 Preflight；以下为 2026-11-24 治理激活后补记的复核，**不作为当时已执行的证据**。本任务是文档更正，不重做 T02。

- **任务板**：`t2` 已由 Lead 派发并 claim（attempt `31ccbb5d-45c6-4b53-9d0b-7bc9c7867651`）；依赖 T01 已完成；未发现同域重复任务。
- **现有成果**：已查 T01 报告 `docs/pc/reports/2026-11-24_T01_scaffold.md`、`hardware/` 目录与根文档；T02 前无硬件基线/接线文档，无同研究可复用。
- **复用判断**：直接复用厂商 PDF、官方 wiki、xlsx、pypdf/openpyxl 与 T01 的目录/报告规范；未重写既有模块，无新增框架。
- **范围确认**：写 `hardware/**`、`docs/hardware/**`；根目录三份资料按 Lead 指令归位；未改根文档与他人域文件。
- **时间盒**：T02 派发时未写时间盒；实际约 30 分钟（约 11:32–12:01）。治理要求后续任务在派发时写明时间盒；本更正不重做 T02。

## 1. 交付物

| # | 文件 | 内容 | 状态 |
|---|---|---|---|
| 1 | [`hardware/docs/baseline.md`](../../../hardware/docs/baseline.md) | 两平台实物/资料清单、拓扑、接口电压电平与来源、供电与地、摄像头/显示/启动下载、未验证项、风险、参考链接 | V0.1，DRAFT/UNVERIFIED |
| 2 | [`hardware/docs/wiring_draft.md`](../../../hardware/docs/wiring_draft.md) | 接线草案：24V 拓扑、K230/WTDK 电源与 IO、NPN/PNP、低边 MOSFET、报警、线缆、上电检查、禁止项 | V0.1，未批准 |
| 3 | [`hardware/docs/bom.csv`](../../../hardware/docs/bom.csv) | BOM 40 行×12 列，含型号/关键参数/来源/单价/状态/备注 | UTF-8（BOM），pandas 可读 |
| 4 | [`hardware/k230/IO_PIN_MAP.md`](../../../hardware/k230/IO_PIN_MAP.md) | K230 JP1 40-pin 全表、Bank 电压域、复用、板载占用、候选 IO、隔离接线方案 A/B | DRAFT/UNVERIFIED |
| 5 | [`hardware/IO_PIN_MAP.md`](../../../hardware/IO_PIN_MAP.md) | WTDK P4/C5 统一参考：J2/J3/J7/J8、P4/C5 关键信号、J4/U4、候选 IO、ATK-MC5645 核对 | DRAFT/UNVERIFIED |
| 6 | [`docs/hardware/reports/2026-11-24_K230_WTDK_IO_review.md`](../../../docs/hardware/reports/2026-11-24_K230_WTDK_IO_review.md) | 作者自查：R01–R20 结论、C01–C13 冲突、M01–M10 整改、U01–U13 未验证、放行条件 | 自查完成；**非独立 Review，待另一 Agent 复核** |

资料归位（保留原件，SHA256 与源文件一致）：

| 源（根目录） | 目标 | 大小 / SHA256 |
|---|---|---|
| `IO_PIN_MAP_WTDKP4C5-S1.md` | `hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md` | 4921 B / `36134B00…ECC305` |
| `WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx` | `hardware/wtdk/WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx` | 15655 B / `2A722AC0…60C02D` |
| `SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf` | `hardware/k230/SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf` | 972953 B / `319665D0…4F83AA` |

- 根目录已无上述三个文件；根 `README.md`、`PROJECT_PLAN.md`、`DAILY_TASKS.md`、`AGENT_REPORTS.md` 均未改动。
- `hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md` 仅将平台名 K210 修正为 K230，并加“T02 归位、DRAFT/UNVERIFIED、未改动 WTDK 引脚结论”说明；其余原文保留。
- 未执行 `git commit`（按 captain 要求）；`git status` 中 `algorithm/**`、`dataset/README.md` 为 pc_agent 产物，未触碰。

## 2. 核验范围与方法

| 项 | 方法 | 依据 |
|---|---|---|
| K230 板卡/原理图 | pypdf 提取 7 页文本；页 2 按文本坐标重建 JP1 40-pin 表；页 4/6/7 核对板载网络 | `hardware/k230/SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf` |
| K230 官方参数/供电/摄像头/LCD | 抓取 01Studio wiki 产品、摄像头、供电、配件页 | https://wiki.01studio.cc/docs/canmv_k230/ |
| WTDK 板卡/排针/调试口 | 用户指南 V1.0、核心板规格书 V1.0、xlsx 逐 sheet 导出 | `hardware/wtdk/…xlsx`；`E:\qiansaixuanti\ESP32-P4\…pdf` |
| ATK-MC5645 | 规格书 V1.0 第 9 页引脚定义表、FPC/排针脚序、OV5645 数据手册 | `E:\qiansaixuanti\ATK-MC5645\…pdf` |
| 实物 | **未接入任何开发板/摄像头/LCD**；串口枚举仅蓝牙虚拟口 | 无照片、无上电、无测量 |

## 3. 关键结论

1. **K230 平台**：01Studio CanMV-K230-LP4-V3.0；K230 CPU1 1.6 GHz RVV / CPU0 800 MHz，KPU 6 TOPS INT8，LPDDR4 1/2 GB，40-pin 兼容树莓派；Type-C 5V 供电、官方要求 5V/＞1A；调试 UART0（GPIO38/39）与 UART3（GPIO50/51）经 CH342K；启动介质 MicroSD，启动脚 GPIO0/1 未引出到 JP1。
2. **K230 JP1**：pin 5–36 共 32 个 GPIO；Bank0–5 的 VDDIO 均接 3.3V；pin 38–40 是 ADC0–2（1.8V 满量程），不是 GPIO。最终映射 **JP1-35=GPIO43、JP1-36=GPIO47**；GPIO46 在 JP1-33。早期草稿的 35/36 反向映射已修正并全仓库检索确认无残留。
3. **K230 板载占用**：GPIO7/8=I2C4（OV5647）、GPIO36/37=I2C3（LCD/TP/HDMI）、GPIO35=WS2812B、GPIO38/39=UART0、GPIO50/51=UART3、GPIO54–59=TF、GPIO21=CAM2_RST、GPIO22=LCD_RST、GPIO23=HDMI_INT、GPIO24=HDMI_RSTN、GPIO25=LCD_EN。候选工业 IO：GPIO52/JP1-29、GPIO53/JP1-30、GPIO46/JP1-33、GPIO47/JP1-36；均非 boot strap，但需避开 SDK 的 I2C3/I2C4/UART3 流控复用。
4. **WTDK 平台**：WTDKP4C5-S1（核心板 WT01P4C5-S1，ESP32-P4 + ESP32-C5）；J2 为 C5+部分 P4，J3 为 P4；J2-1/3=VCC_3V3，J3-1/3=DC_5V，J3-38=ESP_LDO_VO4（0.5–2.7V/3.3V，max 0.2A），J2-23=PWR_CTRL（默认高，拉低关核心板）。P4 摄像头 I2C=GPIO6/7，CAM_IO0/1=GPIO50/51，UART0=GPIO37/38，BOOT=GPIO35；C5 UART0=GPIO11/12，BOOT=GPIO28。
5. **供电**：K230 5V/＞1A（官方 Type-C/5V 电池/充电宝；禁止 3.3V 供电）；WTDK 12V DC 或 USB-C 5V，核心板典型 1.5A。两平台建议分开供电、单点共地，工业侧经光耦隔离。
6. **摄像头**：K230 优先板载 CAMERA1 + 官方 GC2093（24P）；第二 CSI 为 FPC1/FPC2 22P 0.5 mm，针序未确认。WTDK J4 为 22P 0.5 mm，**ATK-MC5645 仅接口形式相同，针序/lane/极性/MCLK/RESET/PWDN 未确认，结论“不通过（资料不足）”，禁止直插**；替代为官方已验证模组、逐针转接板或 USB 摄像头。
7. **显示**：K230 J1 为 31P 0.3 mm MIPI-DSI+触摸复合接口，官方 3.5" 800×480（ST7701S、2-lane、5V 背光）为候选，针序/金手指方向待核；WTDK U4 为 15P 1 mm DSI，针序/背光/触摸未确认。两平台屏不可互插。
8. **版本风险**：WTDK 用户指南 V1.0 与原理图 S1-1V3 V1.1 并存，引脚/电源定义需以实物丝印和导通为准；K230 wiki 的“外接 USB 网卡”与原理图页 7 的 RTL8152B+RJ45 冲突，组网方案待实物确认。

## 4. 验收标准对照

| 验收项 | 结果 | 证据 |
|---|---|---|
| 每个接口标注电压/电平/引脚来源 | **通过（资料级）** | `baseline.md` 第 3/4/5 节每行含“电压/电平/依据”；K230 表引原理图页码，WTDK 表引用户指南/xlsx |
| 关键器件有实物照片或型号 | **通过（型号级；无照片）** | BOM P01–P08、P14–P20 等列型号/规格；因无实物接入，照片列 U-01，待补 |
| 未确认项列入风险清单并含替代方案 | **通过** | `baseline.md` §9 U-01–U-13、§10 风险表；自查报告 U01–U13/C01–C13 |
| 交付 baseline/wiring_draft/bom | **通过** | 上述三个文件均已落盘 |
| 追加：K230 独立 IO 表 / WTDK 统一表 / 自查报告 | **通过** | `hardware/k230/IO_PIN_MAP.md`、`hardware/IO_PIN_MAP.md`、自查报告 |
| 追加：资料归位、不删唯一副本 | **通过** | 三个文件已移动，SHA256 与源一致 |
| 追加：BOM 编码与可读性 | **通过** | UTF-8 BOM；Python `csv` 41 行×12 列；`pandas.read_csv(encoding="utf-8-sig")` → `(40, 12)` |

BOM 汇总：40 行，31 项已估价，合计 **1232 CNY**；9 项“待询”（P01–P05、P07、P08、P29、P30，开发板/摄像头/LCD/示波器/热像仪）。

## 5. 命令与校验记录

| # | 命令/操作 | 结果 |
|---|---|---|
| 1 | pypdf 提取 K230 原理图 7 页文本，按页 2 坐标重建 JP1 | 40 pin 全部有网络名；35=GPIO43、36=GPIO47 |
| 2 | openpyxl 导出 WTDK xlsx 5 个 sheet 为 UTF-8 | `J2引脚` 41×6、`J3引脚` 41×6、`调试接口` 15×5、`项目建议分配` 10×6、`摄像头与电源` 8×3 |
| 3 | `csv.reader` + `pandas.read_csv(..., encoding="utf-8-sig")` 校验 BOM | BOM=`efbbbf`，41 行，每行 12 列；pandas `(40, 12)` |
| 4 | M01 全仓库反向映射检索 | `NO_MATCHES across 8 text files`（`hardware/`、`docs/` 下 8 个文本文件） |
| 5 | 自查报告相对链接检查 | 通过（`../../../hardware/...`） |
| 6 | 串口/USB 枚举 | 仅蓝牙虚拟 COM3/4/8/9/10/14；无 Espressif/CH34x/CP210x/K230 设备 |

M01 检索模式：`JP1-35\s*=\s*GPIO47`、`JP1-36\s*=\s*GPIO43`、表格行 `35|…GPIO47`、`36|…GPIO43`、`35=GPIO47`、`36=GPIO43`。报告 M01 行已去掉字面错误串，避免自命中。

## 6. 必须整改项状态（M01–M10）

| 编号 | 整改项 | 状态 | 说明 |
|---|---|---|---|
| M01 | 统一 K230 35/36 映射 | **已完成** | 文档已改为 35=GPIO43、36=GPIO47；全仓库检索无残留 |
| M02 | 所有文档显式标注 GPIO35 已占用 | **已完成** | K230 表 40-pin 行、板载占用表、统一表、wiring 均有警告 |
| M03 | 禁止 ATK-MC5645 直插 J4/K230 FPC | **已完成** | wiring 3.1/3.2、K230 表、统一表均写明“禁止直插” |
| M04 | 光电输入隔离/电平转换，MOSFET 加 10k 下拉 | 设计完成，实物未实施 | wiring 3.2/4.2、K230 表方案 A/B、BOM P15/P16/P40 已覆盖；无实物照片 |
| M05 | 上电前实测 JP1/J2/J3 电源脚与 3.3V/5V 轨 | **未执行** | 无实物；`baseline.md` U-02/U-09 保留 |
| M06 | 核对 SDK PinMux（I2C3/I2C4/UART3/摄像头） | **未执行** | 未读 SDK；自查报告 U06/U13 保留 |
| M07 | 加保险丝、急停、续流二极管 | BOM/图纸完成，实物未实施 | BOM P17/P19/P20；wiring 5.2/5.3 |
| M08 | 核对 WTDK PCB 版本与 S1-1V3 原理图 | **未执行** | 无实物丝印；U-08/C06 |
| M09 | J4/U4 针号表或官方模组确认 | **未执行** | 厂商资料未给针号；U-08/U-09 |
| M10 | 两平台分开供电/共地方案落地 | 设计完成，未测量 | wiring 第 2/3.2 节；需地阻/环流实测 |

## 7. 仍未验证项（摘要）

完整清单见 `baseline.md` §9 与自查报告 §6。关键项：

- U-01 两平台实物型号/PCB 版本/丝印（无照片）。
- U-02 K230 JP1-1/3 与 2/4 的 5V/3.3V/GND 对应（原理图用电源符号，未逐脚标网络）。
- U-03/U-04 K230 GPIO26–31（WiFi SDIO）、GPIO14–20（QSPI 启动）是否被板载占用。
- U-05 K230 板载摄像头是 GC2093 还是 OV5647；OV5647 PWDN 连接。
- U-06/U-07 K230 LCD 31P 针序；是否板载 RJ45（wiki 与原理图冲突）。
- U-08/U-09 WTDK J4 22P、U4 15P 针号/背光/触摸。
- U-10 WTDK P4–C5 SDIO 协议/吞吐。
- U-11 ATK-MC5645 与 J4/K230 FPC 的针序/极性/MCLK/RESET/PWDN。
- U-12 两平台功耗、温升、端到端时延（无实物，T03 起才能测）。
- U-13 K230/WTDK SDK PinMux 实际配置。

## 8. 放行结论

- **资料级：有条件通过。** 接口形式、电压域、调试/启动方式、候选 IO 均有原理图/官方文档依据。
- **实物级：不通过。** 无实物接入，电源脚、针序、板载占用、功耗/温度/时延均未实测。
- **正式接线：否。** 在以下条件全部满足并由用户书面批准前，不得把候选 GPIO 写入驱动、不得插 ATK-MC5645、不得用排针给 K230 供电：
  1. 接入两套板卡、摄像头、LCD、电源、USB-UART，拍丝印/接口照片；
  2. 万用表核验 K230 JP1-1/2/3/4、WTDK J2-1/3、J3-1/3/38；
  3. 确认 K230 摄像头/LCD 型号与 31P 方向、WTDK J4/U4 针号；
  4. 核对 WTDK PCB 版本与 S1-1V3 原理图；
  5. 完成 `wiring_draft.md` 上电前检查表并双人复核。
- 替代方案：在实物闭环前，软件/算法验证只用官方 Type-C 供电、官方 GC2093 摄像头、调试串口和 USB 摄像头；工业 IO 只做桌面级光耦/MOSFET 模块验证，不接 24V 现场负载。

## 9. 下一步（T03 起）

1. 用户接入设备后补拍照片、补测电源脚/电平/电流/温升，回填 U-01/U-02/U-05/U-08/U-09/U-12。
2. 读 K230 SDK dts 与 ESP-IDF pinmux，确认 GPIO52/53/46/47、P4 GPIO21/22/23 未被外设占用。
3. 用官方摄像头跑通两平台出图，再评估 ATK-MC5645 转接或替代模组。
4. 功耗/时延测试按 `PROJECT_PLAN.md` 指标口径执行，原始数据入 `hardware/` 或 `demo/`，不伪造实机结果。