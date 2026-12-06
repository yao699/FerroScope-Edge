# T35 光电传感器选型、安装与 K230 IO 评审报告

| 项目 | 内容 |
|---|---|
| 任务 | t35 — 光电传感器选型、安装与 K230 IO 评审 |
| 执行 | hardware_agent |
| Attempt | `2fc0b95e-cb55-47f9-a81e-8b95d5a97fc4` |
| 日期 | 2026-11-27 |
| 状态 | **completed（资料级，非 VERIFIED；实物核验 0）** |
| 结论 | 资料级“有条件通过”；**不批准正式接线/产线接入**；建议仅批准台架验证（t36/t37） |

## 0. Preflight（追溯记录）

| 检查项 | 结果 |
|---|---|
| 任务板 | t35 由 hardware_agent claim；依赖 t2 `completed`；下游 t36（触发采集）、t37（实机验证）未开始；无重复任务。 |
| 现有成果 | 已读 `hardware/docs/baseline.md`、`wiring_draft.md`、`bom.csv`、`hardware/k230/IO_PIN_MAP.md`、`hardware/IO_PIN_MAP.md`、`docs/DECISIONS.md` D-006/D-007，复用 T02 引脚结论与 BOM 结构。 |
| 复用判断 | 复用 T02 的 JP1/Bank 映射、WTDK 表与 BOM 列结构；不重写、不新建引脚体系。 |
| 范围 | 只改 `hardware/**` 与 `docs/hardware/reports/**`；不写驱动、不改 `k230/**`、`esp32p4/**`、根文档。 |
| 时间盒 | 90 min；本轮在时限内完成资料级交付。 |
| 实物状态 | 未连接光电传感器、光耦模块、24V 电源；K230 未上电；**未执行任何实物测量/波形/温升**。 |

## 1. 交付物

| 文件 | 内容 |
|---|---|
| [`hardware/docs/photoelectric_sensor.md`](../../../hardware/docs/photoelectric_sensor.md) | 选型目标/候选、K230 输入电路、隔离与供地、安装、时序、上电顺序、验收草案、U-01–U-12 |
| [`hardware/docs/wiring_draft.md`](../../../hardware/docs/wiring_draft.md) | V0.2：拓扑改为 K230 单平台触发；新增 §2.3 接地方案、§3.3 触发约束、W-09–W-13 |
| [`hardware/docs/bom.csv`](../../../hardware/docs/bom.csv) | P14 对射式传感器；P15 光耦板数量 1；新增 P41 隔离 DC-DC、P42 支架、P43 线缆 |
| [`hardware/docs/baseline.md`](../../../hardware/docs/baseline.md) | K230 触发候选 52；P4 改为通信桥/仅调试输入 |
| [`hardware/k230/IO_PIN_MAP.md`](../../../hardware/k230/IO_PIN_MAP.md) | GPIO52 候选注记（DRAFT、10k 上拉、低有效、钳位） |
| [`hardware/IO_PIN_MAP.md`](../../../hardware/IO_PIN_MAP.md) | P4 GPIO21 改为“调试输入（不参与触发）/历史候选” |

## 2. 选型结论

**用户未提供型号、输出类型、供电、检测距离或安装位置，因此没有指定具体型号，也没有编造型号参数。**

目标规格（采购冻结条件）：

| 项 | 目标 |
|---|---|
| 类型 | 对射式（through-beam）优先；回归反射/漫反射-BGS 备选 |
| 供电 | 12–24 VDC，优先 24V |
| 输出 | NPN 开集，Dark-ON（有产品=低）；若 Light-ON 必须反相并重审 |
| 检测距离 | 0.5–2 m（按工位开口，留 1.5× 余量） |
| 响应/防护 | ≤1 ms；IP67；-20–55℃（目标） |
| 连接 | M12 4-pin 或 2m 电缆 |

候选类型：C1 对射（推荐）、C2 回归反射、C3 漫反射/BGS、C4 槽型。候选系列仅作调研起点：Omron E3Z、Panasonic EX-30、Keyence PZ-G、SICK W4；**具体后缀/参数必须查 datasheet，本文未引用未核实参数**。

## 3. K230 输入评审（GPIO52 / JP1-29）

| 检查 | 结论 | 依据/状态 |
|---|---|---|
| 引脚网络 | JP1-29 = `BANK4_GPIO52` | 原理图页 2 |
| 电压域 | Bank4 VDDIO 接 `VDD_3V3`；3.3V 逻辑，**非 5V 容忍** | 原理图页 2；实测 `UNVERIFIED` |
| 复用 | `UART3_RTS` / `PWM4` / `IIC3_SCL` | 原理图页 2 U22.5 |
| 板载 I2C3 | 实际 `GPIO36/37`（LCD/TP/HDMI），**不在 52** | 原理图页 2/4 |
| 板载 UART3 | `GPIO50/51` 接 CH342K 第二通道；RTS/CTS 未引到板载网络 | 原理图页 2/6 |
| Boot strap | GPIO52 **不是** boot strap；K230 boot 为 GPIO0/BOOT0、GPIO1/BOOT1，未引到 JP1 | 原理图页 2 |
| SDK PinMux/dts | **无法确认**：仓库无 K230 dts，板未启动 | `UNVERIFIED`；t36 前必须确认 |
| 结论 | 资料级可用；软件级未确认 | **有条件通过** |

**有条件通过条件**：

1. t36 前由 k230_agent 读实际 dts/寄存器，确认 I2C3 未 mux 到 GPIO52、UART3 未启用 RTS/CTS、PWM4 未占用 GPIO52。
2. 若冲突，改用 GPIO47/JP1-36 或 GPIO46/JP1-33，并重新评审。
3. 正式接线前 Lead 批准 + 用户确认型号/工位；未批准只能台架。

## 4. 电气/隔离结论（关键发现）

- NPN 传感器：24V+ → 光耦 IN+，传感器 OUT → 光耦 IN−；PNP 反接。24V 信号**不得直接进 GPIO**。
- K230 端：10k 上拉到 3.3V、1k 串联、BAT54S/3.3V 钳位；可选 100nF（约 1ms，默认不装）。
- **“光耦隔离”不等于系统真隔离**：若 K230 5V 来自非隔离 24V→5V buck，24V 0V 与 K230 GND 在电源侧仍共地，光耦只做电平转换/限流。
- 真隔离需：隔离型 24V→5V DC-DC（BOM P41，目标 ≥1.5kV）或独立隔离 5V 适配器；断电测输入/输出侧 ≥1MΩ。
- 非隔离方案只允许台架，且必须共地、加钳位，**不得宣称安全隔离**。

## 5. 安装与时序（设计目标，未实测）

- 安装于检测区入口，光束垂直产品运动，取产品主体中部；避开滚筒/挡边/倒角。
- 提前量：`D_margin = v × T + ≥50mm`；示例 `v=0.5m/s, T=50ms → 25mm + 50mm = 75mm`（示例不是实测）。
- 触发：下降沿；软件防抖 10ms（5–20ms）；释放稳定 20ms 后允许下一次；一次遮光只采集一次。
- 透明/黑色/高反光产品可能漏检：t37 用样件测试，必要时改 BGS/偏振回归反射。
- 上电顺序：断电接线 → 测隔离 → K230 5V → 24V → 测 idle/active → 20 次遮光；断电先 24V 后 K230。

## 6. BOM 更新与校验

- 行数：44 行（表头 + 43 项）× 12 列；UTF-8 BOM = `efbbbf`；`pandas.read_csv(encoding='utf-8-sig')` shape `(43,12)`。
- 已询价 32 项，小计合计 **1212 CNY**；待询 11 项：P01–P05、P07、P08、P14、P29、P30、P41。
- P14 传感器单价/小计“待询”，状态“待确认型号”；P41 隔离 DC-DC“待询”。
- 控制台曾出现中文乱码，仅为 Windows 代码页；文件字节与 pandas 解码均正常。

## 7. 验证命令与结果

| 命令/检查 | 结果 |
|---|---|
| 读取 `hardware/docs/bom.csv` 前 3 字节 | `efbbbf`（UTF-8 BOM） |
| `csv.reader` 统计 | 44 行，所有行 12 列 |
| `pandas.read_csv(..., encoding='utf-8-sig')` | `(43,12)` |
| 小计求和（排除“待询”） | 1212.0 CNY，32 项 |
| 本地 Markdown 链接检查（5 个文档） | `ALL_LOCAL_LINKS_OK` |
| 实物测量/波形/温升 | **未执行**（无设备） |

## 8. UNVERIFIED 清单（摘要）

| ID | 项 | 下一步 |
|---|---|---|
| U-01 | 传感器型号/输出/NO-NC/供电/距离 | 用户确认，按 §2.5 冻结 |
| U-02 | GPIO52 SDK PinMux/dts | k230_agent 在 t36 前读 dts/寄存器 |
| U-03 | JP1-29 实物通断/3.3V | 万用表核验 |
| U-04 | 光耦型号/隔离电压/响应/极性 | datasheet + 实测 |
| U-05 | K230 3.3V 上拉能力/复位默认 | 实测 idle/active |
| U-06 | 安装位置/光束高度/开口/提前量 | 现场测量 |
| U-07 | 触发到采集延迟 | t36 实现、t37 实测 |
| U-08 | 透明/黑色/高反光可靠性 | t37 样件 |
| U-09 | K230 5V 是否隔离 | 方案 B 或明确共地 |
| U-10 | 线缆/屏蔽/EMC | 屏蔽单端接地、实测 |
| U-11 | 传感器/光耦温升/IP | 实测/datasheet |
| U-12 | 与 t36 的防抖/锁定接口 | t36 按 §1.2 契约实现 |

## 9. 审批建议

**不建议批准正式接线或产线接入。** 建议：

1. 批准本资料级方案进入台架验证（t36 软件触发 + t37 实机测量）。
2. 用户先确认传感器型号/输出/检测距离/安装位置/产品材质。
3. Lead 在 t36 前确认 GPIO52 PinMux 结论；冲突则换 GPIO47/46。
4. 正式接线前另出接线审批单，附实物照片、万用表/示波器记录、隔离测试记录。

## 10. 限制与声明

- 本报告及关联文档没有实物测试数据；所有“高/低/≤/≥”均为设计目标或 datasheet 级判断，不是实测值。
- 未写任何驱动代码；未修改根文档、`k230/**`、`esp32p4/**`、`algorithm/**`、`dataset/**`。
- 未 commit；变更留在工作区，等待 Lead 审核/合并安排。