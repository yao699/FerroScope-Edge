# T37 报告：K230 光电触发采集实机验证

- 日期：2026-11-27
- 负责人：hardware_agent
- 任务：T37「K230 光电触发采集实机验证」，kind=verification
- attempt_id：`779c81f4-7085-42d4-901f-b585a5c64820`
- 文件范围：`docs/hardware/reports/**`、`k230/docs/**`
- 结论：**BLOCKED — no photoelectric sensor / no K230 enumeration**。
  未执行真实遮挡、触发采集、延迟或抖动测试；不得记为 PASS，也不得把 T36 的板上逻辑台架当作 T37 实机证据。

## 0. Preflight

- 任务板：T35 已完成（资料级，非 VERIFIED）；T36 已完成（IMPLEMENTED，非 VERIFIED，
  板上逻辑台架通过、硬件触发 UNVERIFIED）；T37 是独立实机验证门，依赖 T36 的代码与部署手册。
- 现有成果：
  - [`hardware/docs/photoelectric_sensor.md`](../../../hardware/docs/photoelectric_sensor.md)：T35 电气契约与接线草案。
  - [`k230/docs/runbook_trigger.md`](../../../k230/docs/runbook_trigger.md)：T36 交接的 T37 执行手册。
  - [`k230/docs/reports/2026-11-27_T36_trigger_debounce.md`](../../../k230/docs/reports/2026-11-27_T36_trigger_debounce.md)：T36 实现、离线单测与板上逻辑台架证据。
  - [`k230/docs/evidence/t36_board_bench_20261127.txt`](../../../k230/docs/evidence/t36_board_bench_20261127.txt)：T36 的 GPIO52 只读探测与台架输出。
- 复用判断：T37 不重写状态机、不改 `k230/trigger/**`；只复跑 T36 的部署/验证命令并记录实机证据。
- 范围确认：只写本报告与 `docs/hardware/reports/evidence/` 下的证据；不改 `k230/trigger/**`、
  `hardware/**` 或根文档；不 commit。
- 时间盒：本任务按 60 min 预检 + 实测；实际在预检阶段确认无传感器、无板卡，停止扩展。
- 已知前提：用户尚未提供光电传感器/样件，正式接线未获 Lead 批准；T36 交接也明确
  “无真实触发证据时 T37 应 failed/BLOCKED，不要用台架输出替代”。

## 1. 检查环境与方法

- 主机：`LAPTOP-ONU0NS2U`，Windows，PowerShell 7。
- 时间：`2026-11-27T13:51:02.7060683+08:00`。
- 检查方法：
  1. 枚举 Windows 串口与 PnP 设备，确认 K230 是否以 USB CDC / CH342K 出现；
  2. 按 T36 手册尝试 `mpremote` 连接 COM16；
  3. 核对 T35 电气契约与 T36 执行手册的接线前提；
  4. 检查现场是否具备传感器、隔离/电平转换、24 V 电源、示波器/逻辑分析仪。
- 原始证据：[`evidence/t37_preflight_20261127.txt`](evidence/t37_preflight_20261127.txt)（2763 B，UTF-8）。

## 2. 检查结果

### 2.1 串口枚举：只有蓝牙虚拟串口

```text
[System.IO.Ports.SerialPort]::GetPortNames()
COM10, COM14, COM3, COM4, COM8, COM9
```

`Get-PnpDevice -PresentOnly -Class Ports` 的 6 个端口全部是
`BTHENUM\...` 蓝牙链接串行口；没有 CH342K、没有 Espressif USB CDC、没有 COM16。

### 2.2 USB 枚举：没有 K230 / CH342K

`Get-PnpDevice -PresentOnly -Class USB` 仅显示：

- USB Root Hub / USB Composite Device；
- `VID_3554&PID_FB3E` 键鼠复合设备；
- `VID_5986&PID_118A` 摄像头；
- 无 `VID_303A`（Espressif USB）、无 `VID_1A86`（CH342/CH340）等 K230 相关设备。

### 2.3 COM16 连接尝试：失败

```powershell
python -m mpremote connect COM16 exec "print(1)"
```

实际结果：`exit_code=1`，stderr：

```text
mpremote: failed to access COM16 (it may be in use by another program)
```

说明：COM16 当前未被枚举，不能据此判断“被其他程序占用”；T36 报告也记录
“增加校验后 COM16 消失，未能把最终构建重新部署到板上重跑”。

### 2.4 传感器与供电：不具备

- 无真实光电传感器、无样件；
- 无隔离/电平转换模块、无 24 V 电源；
- K230 未连接、未上电；
- 无示波器/逻辑分析仪可用证据。

因此无法完成 20 次真实遮挡/放行，也无法测量传感器 OUT 的低电平宽度、抖动、
触发到采集延迟或采集成功率。

## 3. 发现的冲突与风险

| 编号 | 级别 | 问题 | 影响 | 建议 |
|---|---|---|---|---|
| F-01 | blocker | `k230/docs/runbook_trigger.md` §1 写“传感器 3.3 V 供电，OUT→GPIO52，GND 共地” | 与 T35 的 24 V NPN + 光耦/隔离 + 10 k 上拉/1 k/钳位契约不一致；按任一方案接线都可能接错 | 先定传感器型号与输出类型，再由 Lead 批准唯一接线图；同步修订 runbook §1 |
| F-02 | blocker | 无 K230 枚举（COM16 不存在） | 无法部署/执行 T36 代码，无法取得串口日志、JPEG、JSONL | 接入 K230 USB，确认设备管理器出现 CDC/CH342 端口；重跑 T36 台架后再做 T37 |
| F-03 | blocker | 无光电传感器、无 24 V、无隔离/电平转换 | 无法做真实遮挡、漏/误触发、延迟、抖动测试 | 采购/借测 T35 指定类型传感器与隔离模块，完成上电前检查 |
| F-04 | high | T35 指出非隔离 24 V→5 V buck 会让 24 V 0 V 与 K230 GND 共地，光耦只有电平转换、无真隔离 | 若按“隔离”宣传但实际共地，工业现场抗干扰与安全边界不成立 | 采用隔离型 24 V→5 V DC-DC（BOM P41）或独立隔离 5 V；在接线图明确隔离边界 |
| F-05 | medium | T36 去抖默认 10 ms，任务板旧文字 20–50 ms；T36 报告已记录冲突 | 真实产品遮挡宽度未测，默认值可能漏检或误触 | T37 用示波器测实际低脉宽后再在 5–20 ms 内调整，并记录理由 |
| F-06 | medium | GPIO52 仅做运行时 PinMux 查询，无 DTS/板级保留证明 | 后续 SDK/固件更新可能改变复用 | 保留 `UNVERIFIED`；t36 已做运行时查询，仍需 DTS/原理图级确认 |

## 4. 验收矩阵（T37）

| 验收项 | 状态 | 证据/说明 |
|---|---|---|
| ≥20 次真实遮挡/放行 | **failed / 未执行** | 无传感器、无样件 |
| 每次 `trigger_id` 递增、`capture_ok` 记录 | **failed / 未执行** | 无 K230、无串口日志 |
| 漏触发 = 0 | **failed / 未执行** | 无真实边沿数据 |
| 误触发 = 0 | **failed / 未执行** | 无真实边沿数据 |
| 重复触发 = 0 | **failed / 未执行** | 无真实边沿数据 |
| 触发到采集延迟 | **failed / 未执行** | 无采集、无时间戳 |
| 总采集数 | **failed / 未执行** | 无 JPEG/JSONL |
| 串口日志/图片清单/接线说明 | **failed / 未执行** | 无设备、无接线 |
| UNVERIFIED 标注 | passed | 本报告明确标注未实测项 |
| 明确 PASS/FAIL/BLOCKED，无实机不得 PASS | passed | 本报告结论为 BLOCKED |

## 5. 结论

**BLOCKED — no photoelectric sensor / no K230 enumeration。**

- 不能把 T36 的 `T36_BENCH_OK`、`T36_PIN` 或离线单测当作 T37 实机通过；
- 不能给出 20 次触发、漏/误/重复、延迟、抖动或采集成功率的任何数值；
- 正式接线仍未获 Lead 批准，T35 的 24 V NPN + 隔离方案与 T36 runbook 的 3.3 V 直连方案
  必须先统一。

## 6. 恢复条件（重新执行 T37 的前置）

1. 提供真实光电传感器（型号/数据手册/输出类型明确）与样件；
2. 提供 24 V 电源、隔离/电平转换模块（或确认使用 3.3 V 推挽传感器并修订 T35 契约）；
3. K230 通过 USB 连接，Windows 能枚举出对应 COM 口；
4. 由 Lead 批准唯一接线图，完成断电接线、上电前短路/极性检查；
5. 准备示波器或逻辑分析仪（至少能测传感器 OUT 与 GPIO 电平）；
6. 重新部署 T36 最终构建，先跑 `probe_pin.py` 与 `bench_trigger_logic.py`，再执行
   `trigger_capture.py --max-triggers 20 --timeout-s 60`；
7. 保存串口原始日志、JSONL/CSV、至少一张真实触发 JPEG、接线照片与仪器截图。

满足以上条件后，T37 才可重跑并给出 PASS/FAIL；当前不得进入正式接线或量产验证。

## 7. 交付与变更

- 本报告：`docs/hardware/reports/2026-11-27_T37_trigger_hw_verification.md`
- 证据：`docs/hardware/reports/evidence/t37_preflight_20261127.txt`
- 未修改 `k230/trigger/**`、`hardware/**`、根文档；未 commit。
- 未执行任何上电、接线、遮挡或采集操作。

## 8. 参考

- [T35 光电传感器文档](../../../hardware/docs/photoelectric_sensor.md)
- [T36 执行手册](../../../k230/docs/runbook_trigger.md)
- [T36 报告](../../../k230/docs/reports/2026-11-27_T36_trigger_debounce.md)
- [T36 板上台架证据](../../../k230/docs/evidence/t36_board_bench_20261127.txt)
- [T37 预检证据](evidence/t37_preflight_20261127.txt)