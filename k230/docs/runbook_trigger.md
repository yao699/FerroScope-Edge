# K230 光电触发采集执行手册（T36 → T37）

> 状态：**软件/逻辑台架完成；真实光电触发与采集未验证**。本手册供 T37 在实物
> 台架上执行。未接传感器前，只能做第 3 节的只读探测，不能把结果写成硬件 PASS。

## 0. Preflight（每个执行者先做）

- 任务板：T36 是 `kind=implementation`；T37 是独立实机验证/质量门，不由 T36
  自证。T36 只交付代码、离线测试和板上逻辑台架，不声称 `VERIFIED`。
- 现有成果：`k230/trigger/`（本目录）、`hardware/docs/photoelectric_sensor.md`（T35
  电气契约）、`k230/docs/evidence/t36_*`。不要重写 `trigger_logic.py` 的状态机；
  先复跑单测。
- 范围：只改 `k230/**`；不改 `hardware/**`、`tests/**` 或根文档；不 commit。
- 硬件现状（2026-11-27）：K230 曾在 2026-11-26/27 通过 USB CDC 枚举为 COM16
  （当前已消失，COM 号可变）；板上 CanMV v1.8-85；GPIO52 运行时可映射；
  **光电传感器尚未接到 GPIO52，也未确认型号/隔离模块**，因此没有真实边沿/遮挡数据。

## 1. 安全与接线（以 T35 电气契约为准）

> **结论：传感器选型未定；不得把 24V NPN 输出直接接到 GPIO52，也不得写成
> “3.3V 直连”。正式接线必须经 Lead 批准，并由用户确认传感器型号/工位。**

1. 断电接线，先不接 K230 电；传感器型号、输出类型（NPN/PNP、Dark-ON/Light-ON）、
   供电（12–24V）未确认前，只做资料核对，不上电。
2. 若使用 T35 推荐的 **24V NPN 开集电极、Dark-ON** 对射传感器：OUT 只能进
   **光耦/隔离输入模块**，不得直接进 GPIO；隔离模块必须是 NPN 输入或
   NPN/PNP 可选，目标隔离 ≥1kV。24V 侧的 0V 不得与 K230 GND 直接相连；
   K230 的 5V 应来自隔离型 24V→5V DC-DC（或确认隔离的独立适配器），否则只是
   “共地电平转换”，不是真隔离。
3. 隔离输出侧（3.3V 域）按 T35：**10kΩ 上拉到 3.3V + 1kΩ 串联 + BAT54S/3.3V
   钳位（长线再加 TVS）**，再进 GPIO52/JP1-29；具体器件选型仍 `UNVERIFIED`。
   光耦输出为开集/低有效时，GPIO52 空闲为高、遮挡为低；若模块输出为“有产品=高”，
   必须在硬件侧反相，不得靠交换 3.3V/GND 反相。
4. GPIO52 非 5V 容忍；禁止 5V 信号直连、禁止 24V 经电阻分压直连、禁止把 GPIO52
   配成输出。上电后用万用表/示波器确认空闲高、遮挡低；不要把“传感器指示灯亮”
   当作电平证据。
5. 先只接传感器/隔离输入，不接 LCD/额外 FFC；相机用板载 OV5647。任何接线变更
   先更新 T35 文档并取得 Lead 批准。

## 2. PinMux 结论（运行时，非 DTS）

2026-11-27 在 COM16 实测：

```text
PIN_VALUE 1
PIN_FUNC 52
UART3_RTS None
PWM4 None
IIC3_SCL 36
help(52): current GPIO52,ie:1,oe:0,pd:0,pu:0,...
          can be GPIO52/UART3_RTS/PWM4/IIC3_SCL/RESV
```

即：GPIO52 当前是 GPIO52 输入，未被 UART3_RTS/PWM4/IIC3_SCL 占用；但**没有本地
DTS/原理图源文件可证明板级保留**，故 DTS 级结论为 `UNVERIFIED`。`--pin` 可配置，
允许范围为 K230 GPIO 0..63（64/999 会被拒绝）；`--release-ms` 最小 20 ms，低于 20
会直接拒绝，避免短释放毛刺重复触发。
换 pin 前必须重新跑 `probe_pin.py` 并记录 `help()`。

## 3. 只读探测（不接相机）

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import probe_pin; probe_pin.main(['--watch-seconds','5'])"
```

> 命令中的 COM16 是 2026-11-26/27 的枚举号；若设备管理器变成 COMx，替换为实际端口。

期望：`T36_PIN` 中 `pull=up`、`initial_level=1`、`active_level=0`、`function_after=52`；
观察窗口内无遮挡应一直为 1。若 `initial_level=0`：先查供电/极性/接线，停止。

## 4. 部署

见 `k230/trigger/README.md` 第 4 节。`mpremote fs cp` 在本板会失败；用
`k230/datasets/raw/_tools/serial_put.py`。部署后核对大小：

```powershell
python -m mpremote connect COM16 exec "import os; print([(n, os.stat('/sdcard/trigger/'+n)[6]) for n in os.listdir('/sdcard/trigger') if n.endswith('.py')])"
```

## 5. 台架逻辑检查（无传感器）

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/trigger/tests/bench_trigger_logic.py').read())"
```

期望 `T36_BENCH_OK {"cases": 4, "logic": "trigger_logic"}`。这只是状态机在板上
MicroPython 的逻辑检查，不涉及真实边沿/相机。

## 6. 单次触发采集（T37 实机）

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import trigger_capture; trigger_capture.main(['--max-triggers','1','--timeout-s','30'])"
```

操作：启动后 30 s 内用手/产品遮挡传感器一次，保持 ≥10 ms 再释放 ≥20 ms。
期望串口出现：

```text
T36_PIN {...}
T36_START {...}
T36_TRIGGER {"trigger_id":1,...,"capture_ok":true,"latency_ms":...}
T36_RESULT {"triggers":1,"captures_ok":1,"captures_failed":0,...,"completed":true,"timed_out":false}
```

若 30 s 内没有触发：`T36_TIMEOUT`、返回码 2、`completed=false`；这是正确的
超时行为，不要把超时写成通过。若 `capture_ok=false`，查看 `error`/`capture_bytes`。

## 7. 连续触发与去抖验证

- 用 `--max-triggers 20 --timeout-s 60`，以 1 Hz 左右遮挡 20 次；检查
  `trigger_count=20`、每次 `trigger_id` 递增、无重复帧。
- 用示波器/逻辑分析仪测传感器 OUT 与相机曝光信号；记录实际低电平宽度、抖动、
  从边沿到 `T36_TRIGGER` 的时间。
- 若真实产品遮挡 <10 ms 被漏检：在 5–20 ms 内减小 `--debounce-ms`；若抖动误触：
  增大去抖或检查屏蔽/地线。不要超出 5–20 ms 口径而不记录理由。
- 释放锁定不足导致重复：增大 `--release-ms`，并记录产品实际离开光束的时间。

## 8. 日志字段

`trigger_log.jsonl` 每条包含：
`task, trigger_id, trigger_timestamp, trigger_ticks_ms, edge_ticks_ms, latency_ms,
capture_latency_ms, capture_ok, capture_bytes, capture_path, pin, edge, debounce_ms,
release_ms, exposure_us, gain_db, capture_service_ms[, sha256][, error]`。
`trigger_log.csv` 使用同一组审计字段（固定表头，缺失值留空），不是只含 5 个字段的精简表。
`trigger_timestamp` 是事件接受后、`snapshot()` 前采样的墙钟文本；`capture_latency_ms`
是边沿到快照开始，`latency_ms` 是边沿到保存完成，`capture_service_ms` 是去抖确认到保存完成。

`trigger_summary.json` 包含 `triggers/captures_ok/captures_failed/latency_ms_avg/
latency_ms_p95/latency_ms_max/trigger_count/timed_out/completed`。

## 9. 收口与证据

T37 必须保存：串口原始日志、JSONL/CSV、至少一张真实触发 JPEG、示波器/逻辑
分析仪截图（如有）、`exposure_us`/`gain_db`、失败复现步骤。T36 的报告只能写
`IMPLEMENTED + BOARD LOGIC BENCH PASS + HARDWARE TRIGGER UNVERIFIED`，不能写
`VERIFIED`/`HARDWARE_TESTED`。未取得真实触发证据时，T37 应 `failed/BLOCKED`，
不要用台架输出替代。