# T41 离线文档修复与 t37 硬件验收阻塞

- 任务：t41（repair round 2，源自 t37 验证失败项）
- Attempt：`9269fd22-566d-4e4b-8ae7-cdd174ce46c5`
- 日期：2026-11-27
- 范围：`k230/trigger/**`、`k230/docs/**`；未改 `hardware/**`、`esp32p4/**`、`pc_host/**`
- 结论：**BLOCKED: no photoelectric sensor / no COM16. 离线文档冲突已修复；t37 的 9 项硬件验收均未满足，不能写 PASS/VERIFIED。**

## 1. Preflight

- 任务板：t41 依赖 t36；t36 已 `IMPLEMENTED / OFFLINE TESTS PASS / BOARD LOGIC BENCH PASS / HARDWARE TRIGGER UNVERIFIED`。t41 是 repair，不是 review，不能自证硬件通过。
- 现有资料：`hardware/docs/photoelectric_sensor.md`（T35 电气契约）、`hardware/docs/wiring_draft.md`、`hardware/k230/IO_PIN_MAP.md`（GPIO52/JP1-29）、`k230/trigger/*`、`k230/docs/runbook_trigger.md`、t36 报告与证据。
- 复用判断：不重写状态机；只修 runbook 与 README 的接线表述，保留 t36 的 `trigger_logic.py`/`board_pin.py`/`trigger_capture.py` 逻辑。
- 硬件：COM16 已消失；只有 Bluetooth COM3/4/8/9/10/14；无光电传感器、无隔离模块、无 24V 台架。按 Captain m01593，项目暂停到不锈钢样件到货；t41 不做硬件等待/轮询。
- 冲突：原 runbook §1 写“传感器 3.3V 供电、OUT→GPIO52、GND 共地，仅 5V/NPN 需隔离”，与 T35 的 24V NPN 必须隔离、24V 0V 不得与 K230 GND 直接相连相冲突。已在 §1 重写。

## 2. 修改内容

### 2.1 `k230/docs/runbook_trigger.md`

- §0“硬件现状”：改为“COM16 曾在 2026-11-26/27 枚举，当前消失、COM 号可变；传感器未接、型号/隔离模块未确认”。
- §1 整节重写为 T35 口径：
  - 传感器选型未定；**24V NPN 输出不得直接接 GPIO52**；
  - 必须经光耦/隔离输入，目标隔离 ≥1kV；24V 侧 0V 不与 K230 GND 直接相连；5V 需隔离型 DC-DC；
  - 3.3V 侧按 T35：10kΩ 上拉 + 1kΩ 串联 + BAT54S/3.3V 钳位（长线加 TVS），具体器件 `UNVERIFIED`；
  - GPIO52 非 5V 容忍；禁止 5V/24V 分压直连、禁止配成输出；
  - 正式接线需 Lead 批准并由用户确认传感器型号/工位。
- §3 只读探测命令前增加“COM16 是当次枚举号，若变成 COMx 替换实际端口”的提示。

### 2.2 `k230/trigger/README.md`

- §1 目标：明确“经隔离/电平转换后的 3.3V 输出 → GPIO52”，24V NPN 不得直接接。
- §2 电气契约表“接线”行：删除“GND 共地；3.3V 逻辑”的笼统表述，改为“隔离/电平转换后的 3.3V 输出 → GPIO52；24V 侧 0V 不与 K230 GND 直接相连；24V NPN 必须光耦/隔离 + 10k 上拉/1k 串联/钳位；正式接线需 Lead 批准”。

### 2.3 代码

未改代码。复核结论：

- `trigger_logic.py` 默认 `falling`，去抖 5–20 ms（默认 10 ms），释放锁定 20 ms；持续低电平不重复触发；超时 `completed=false`。
- `board_pin.py` 先 `FPIOA.set_function` 再 `Pin`；falling 用内部上拉（外部 10k 仍按 T35），rising 用下拉；GPIO52 不配输出。
- `trigger_capture.py` 默认 `pin=52/falling/debounce=10/release=20`；每次事件抓一帧；记录 `trigger_id/timestamp/latency_ms/capture_latency_ms/capture_service_ms/capture_ok/...`；超时返回 2。
- 与隔离接线、下降沿、防抖、单次采集无新的代码级冲突；真实电平/延迟仍 `UNVERIFIED`。

## 3. 离线验证

在 Git Bash 中执行任务板 verify 命令（POSIX shell 会展开 `*.py`）：

```text
$ cd "/e/Industrial monitoring" && python -m py_compile k230/trigger/*.py
PY_COMPILE_EXIT=0

$ python -m unittest discover -s k230/trigger/tests -p "test_*.py" -v
Ran 15 tests in 0.001s
OK
UNITTEST_EXIT=0
```

说明：Windows `cmd`/PowerShell 不展开 `*.py`，直接执行同字符串会得到 `[Errno 22] Invalid argument: 'k230/trigger/*.py'`；因此用 Git Bash 执行同一条 POSIX 命令验证。不是用其它脚本替代测试。

## 4. t37 硬件验收项（全部未满足）

| # | t37 失败项 | 状态 | 原因 |
|---|---|---|---|
| 1 | ≥20 次真实遮挡 | **failed/blocked** | 无传感器、无 24V/隔离台架 |
| 2 | 每次 trigger_id、capture_ok 记录 | **failed/blocked** | 无真实触发，无采集日志 |
| 3 | 漏检 = 0 | **failed/blocked** | 无真实遮挡样本，不能统计 |
| 4 | 误触发 = 0 | **failed/blocked** | 无真实传感器/电磁环境 |
| 5 | 重复触发 = 0 | **failed/blocked** | 无真实遮挡/释放序列 |
| 6 | 总采集延迟 | **failed/blocked** | 无真实边沿与采集 |
| 7 | 总采集数 | **failed/blocked** | 0 次真实采集 |
| 8 | 串口日志/图片清单/接线说明 | **failed/blocked** | 只有离线/台架日志；无真实触发日志/图片；接线未批准 |
| 9 | `python -m mpremote connect COM16 exec "print(1)"` | **failed** | `MPREMOTE_EXIT=1`: `mpremote: failed to access COM16 (it may be in use by another program)`；COM16 当前不存在 |

离线文档修复本身不计入上述 9 项硬件验收，故 t41 不能 completed。

## 5. 证据与改动文件

- `k230/docs/runbook_trigger.md`（§0/§1/§3）
- `k230/trigger/README.md`（§1/§2）
- 本报告
- 参考：`hardware/docs/photoelectric_sensor.md`、`k230/docs/evidence/t36_gpio52_fpioa_20261127.txt`、`k230/docs/evidence/t36_board_bench_20261127.txt`

未 commit；未改其他域；未 claim t42；未生成真实触发/图片。

## 6. 恢复条件

只有同时具备以下条件，才可重开 t41/t42 或 t37 实机验证：

1. 24V NPN/对射传感器到货，型号/输出类型/Dark-ON 或 Light-ON 确认；
2. 光耦/隔离模块与 10k 上拉、1k 串联、钳位/TVS 按 T35 接好并经 Lead/用户批准；
3. K230 重新枚举（COM 号可变），`mpremote connect <port> exec "print(1)"` 成功；
4. 有真实产品/遮挡件与不锈钢样件，能做 ≥20 次遮挡和重复性测试；
5. 示波器/逻辑分析仪可测边沿宽度与延迟。

在此之前保持 `BLOCKED`，不得用台架/离线结果替代实机证据。