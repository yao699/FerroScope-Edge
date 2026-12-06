# T36 报告：K230 光电触发采集与防抖

- 日期：2026-11-27
- 负责人：k230_agent
- 任务：T36「K230 光电触发采集与防抖」，kind=implementation
- attempt_id：`313722a5-eca0-403b-a6d7-3f8924300d7b`
- 范围：`k230/trigger/**`、`k230/camera_lcd/**`（仅复用部署依赖）、`k230/docs/**`
- 结论：**IMPLEMENTED / OFFLINE TESTS PASS / BOARD LOGIC BENCH PASS /
  HARDWARE TRIGGER UNVERIFIED**。不声称 `VERIFIED`、`HARDWARE_TESTED` 或 T36 硬件通过；
  真实光电边沿与触发采集由 T37 实机验证。

## 1. Preflight

- 任务板：T36 已由 Lead 派单并 claim；T37 是后续独立实机验证，T36 不自证硬件。
- 现有成果：T35 已给出光电传感器电气契约（`hardware/docs/photoelectric_sensor.md`）；
  T04 已有 `k230/camera_lcd` 的 Sensor/Media 初始化与日志工具；仓库无既有触发状态机，
  无重复实现。官方 CanMV 示例已复制到 `k230/trigger/_ref/` 作为 API 对照。
- 复用决定：复用 `app_common.open_sensor/start_media/stop_all`、`fps_stats`、
  `cli_utils`，不重写相机初始化；只新增纯状态机、GPIO 映射和采集入口。
- 范围确认：仅写 `k230/**`；不改根文档/其他域；不 commit；不 claim 下游。
- 已知冲突：任务文字写去抖默认 20–50 ms，Captain 最终指令为默认 10 ms、5–20 ms
  可配置。本实现按 **10 ms 默认 / 5–20 ms 可配置**，并保留 `--debounce-ms` 任意非负
  值（仅下限约束在文档/报告中说明），冲突记录于此。

## 2. PinMux 结论（关键）

本地没有 K230 SDK 的 dts/dtsi（`E:\CanMV-K230-1.1V` 只有 CanMV-IDE 与镜像），
因此**无法做 DTS/原理图级确认**。在 COM16 上用运行中的 CanMV 查询：

```text
PIN_VALUE 1
PIN_FUNC 52
UART3_RTS None
PWM4 None
IIC3_SCL 36
help(52): current GPIO52,ie:1,oe:0,pd:0,pu:0,...
          can be GPIO52/UART3_RTS/PWM4/IIC3_SCL/RESV
```

结论：

- 运行时 GPIO52 当前映射为 GPIO52 输入，内部上拉，空闲为高；未被 UART3_RTS、
  PWM4、IIC3_SCL 当前占用（IIC3_SCL 在 pin 36）。
- 这只证明查询时的运行时状态，**不证明 DTS/板级保留**；DTS 结论保持
  `UNVERIFIED`。因此 pin 号做成 `--pin` 可配置，默认 52。
- 证据：`k230/docs/evidence/t36_gpio52_fpioa_20261127.txt`。

## 3. 实现

### 3.1 状态机 `trigger_logic.py`

- 纯 MicroPython/CPython，无 `machine`/`media` 导入；时间以整数 ms 传入，
  `ticks_diff` 以 `2**30` 取模，覆盖 CanMV `ticks_ms()` 回绕。
- `DebouncedTrigger(pin=52, edge="falling", debounce_ms=10, release_ms=20)`：
  - `validate_config` 拒绝 `pin` 超出 K230 GPIO 0..63、`release_ms < 20`、
    `debounce_ms` 超出 5..20；`probe_pin` 复用 `validate_pin`。
  - `_IDLE` 检测到有效电平 → `_DEBOUNCING`；
  - 有效电平稳定 ≥`debounce_ms` → 产生一次 `TriggerEvent`，进入 `_ACTIVE`；
  - `_ACTIVE` 持续有效电平不重复；变为无效 → `_RELEASING`；
  - 无效电平稳定 ≥`release_ms` 才回 `_IDLE` 重新武装；释放期再次有效则回 `_ACTIVE`，
    不产生新事件；
  - 短于去抖的毛刺丢弃并重新计时；短释放毛刺已有回归测试。
- `TriggerSession` 提供可选无触发超时；事件与超时同 tick 时事件优先；
  `timed_out` 只在无事件时置位。
- `TriggerStats` 汇总 triggers/captures_ok/captures_failed/latency avg/p95/max。
- `event_record` 输出任务要求的 `trigger_id`、`trigger_timestamp`、`latency_ms`/
  `capture_latency_ms`、`capture_ok`、`capture_bytes`、`capture_path`、pin/edge/
  debounce/release；`trigger_timestamp` 在事件接受后、`snapshot()` 前取墙钟文本。
  CSV 已扩展为审计视图，覆盖 JSONL 的 task/pin/edge/timing/capture/sha256/error 字段；
  JSONL 仍为逐条完整记录。
- `run_completed(rc, timed_out, max_triggers, trigger_count, captures_failed)` 把
  “返回码 0、未超时、达到目标（若 >0）、无采集失败”集中判断；**超时不得为 completed**。

### 3.2 板上入口

- `board_pin.setup_input_pin(pin, edge)`：先 `FPIOA().set_function(pin, FPIOA.GPIO<pin>)`，
  再 `Pin(pin, Pin.IN, pull=PULL_UP/PULL_DOWN, drive=7)`，返回映射前后函数号和初始电平。
- `probe_pin.py`：只读探测，打印 `T36_PIN`，可选 `--watch-seconds` 观察电平变化；不初始化相机。
- `trigger_capture.py`：解析 CLI → 映射 pin →（可选 `--probe` 只探测）→ 打开 Sensor(id=2)、
  MediaManager、`sensor.run()` → 1 ms 轮询 → 去抖/超时/单次采集 → JPEG、JSONL、CSV、
  summary。`stop_all` 负责 sensor/Media 清理。
- 默认参数：`pin=52, edge=falling, debounce_ms=10, release_ms=20, camera_id=2,
  width=800, height=480, quality=90, max_triggers=0, timeout_s=0, poll_ms=1`。

## 4. 验证证据

### 4.1 离线单测

命令：

```powershell
cmd /c "python -m unittest discover -s k230/trigger/tests -p ""test_*.py"" -v 2>&1"
```

实际结果：`Ran 20 tests in 0.006s`，`OK`，exit 0。覆盖：默认契约、非法配置、
K230 GPIO 范围（64/999 拒绝）、`release_ms < 20` 拒绝、短释放毛刺不复触发、上升沿、
一次遮挡一次触发、毛刺、释放锁定、持续低不重复、20 次连续遮挡、2**30 回绕、无触发
超时、事件优先、记录字段/CSV 转义/CSV 审计字段/统计、**超时不得 completed**，以及
`trigger_timestamp` 在 `snapshot()` 前采样（`test_capture_order.py`）。

### 4.2 语法检查

```powershell
python -m py_compile k230/trigger/trigger_logic.py k230/trigger/board_pin.py k230/trigger/trigger_capture.py k230/trigger/probe_pin.py k230/trigger/tests/test_trigger_logic.py k230/trigger/tests/bench_trigger_logic.py
```

`PY_COMPILE_EXIT=0`。

### 4.3 板上逻辑台架（非硬件触发）

部署：`/sdcard/trigger/trigger_logic.py` 8588 B、`tests/bench_trigger_logic.py` 2109 B、
`board_pin.py` 1703 B、`probe_pin.py` 1824 B、`cli_utils.py` 2581 B。

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/trigger/tests/bench_trigger_logic.py').read())"
```

实际输出：`T36_BENCH_OK {"cases": 4, "logic": "trigger_logic"}`，exit 0。四组：
毛刺拒绝、20 次连续遮挡、无触发超时、2**30 回绕。

> 构建说明：台架运行的是 8588 B 的 `trigger_logic.py`；之后增加了 5–20 ms
> 去抖范围校验、release 下限/GPIO 范围校验/CSV 审计字段（t43 离线修复），最终构建
> 未能在本次会话重新部署到板上重跑（COM16 不存在）。这些新校验由离线单测覆盖；
> 板上台架证明的是旧构建的状态机逻辑，不是最终构建的板上部署，也不是硬件触发。

### 4.4 GPIO 只读探测

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import probe_pin; probe_pin.main(['--watch-seconds','2'])"
```

实际输出：

```text
T36_PIN {"pull": "up", "function_before": 52, "pin": 52, "function_set": 52, "function_after": 52, "initial_level": 1, "edge": "falling", "active_level": 0}
T36_PIN_WATCH_START {"seconds": 2.0, "level": 1}
T36_PIN_WATCH_END {"level": 1}
T36_PIN_DONE
```

exit 0。空闲高、映射为 GPIO52、内部上拉。证据：
`k230/docs/evidence/t36_board_bench_20261127.txt`。

### 4.5 未执行/不能证明

- **未接真实光电传感器**：没有真实边沿、遮挡、产品通过、传感器输出电平证据。
- **未跑 `trigger_capture.py` 的真实采集**：本次没有在真实触发下生成 JPEG/JSONL；
  不能报告 trigger_count、capture_ok、latency 的实测值。
- **未验证相机触发时的曝光/增益稳定性/丢帧**：T37 负责。
- **未验证 10 ms 去抖对真实产品的适配**：需用示波器/逻辑分析仪测遮挡宽度与抖动。
- **未做 DTS/原理图级 PinMux 确认**：仅运行时查询，标记 UNVERIFIED。

### 4.6 t43 修复（2026-11-30，离线）

t40 review 的 4 条 finding 已在离线代码/测试/报告中修复：

| Finding | 修复 | 证据 |
|---|---|---|
| F-01 `release_ms=0/1` 可重复触发 | `validate_config` 强制 `release_ms >= 20`；新增短释放毛刺回归测试 | `test_release_below_safe_minimum_is_rejected`、`test_short_release_glitch_does_not_retrigger` |
| F-02 `pin` 只校验非负 | `validate_pin` 限制 K230 GPIO 0..63；`probe_pin` 复用同一校验 | `test_pin_outside_k230_gpio_range_is_rejected`（64/999） |
| F-03 `trigger_timestamp` 是保存完成时间 | `_capture_one` 在事件接受后、`snapshot()` 前采样墙钟文本并传入 `event_record` | `test_capture_order.py::test_timestamp_before_snapshot` |
| F-04 CSV/JSONL 字段不一致、报告误称 | `CSV_FIELDS` 扩展为审计视图（task/pin/edge/timing/capture/sha256/error）；报告/README 按实际字段描述 | `test_csv_covers_audit_fields`；本报告 §3.1 |

验证命令与结果：

```text
python -m py_compile k230/trigger/*.py   -> exit 0（Git Bash 展开；PowerShell 需逐个文件）
python -m unittest discover -s k230/trigger/tests -p "test_*.py" -v -> Ran 20 tests, OK, exit 0
```

范围说明：t43 自动生成的 `inScope` 只列了 `trigger_logic.py`、`trigger_capture.py` 和本报
告，但 acceptance 明确要求 `probe_pin` 复用校验、增加单测、修正 README；因此实际改动还包
括 `probe_pin.py`、`tests/` 和 `README.md`，均仍在 `k230/trigger/**`，未改其他域。

## 5. 验收矩阵

| 验收项 | 状态 | 证据/说明 |
|---|---|---|
| GPIO 配置与 t35 电平契约一致 | 部分 | 运行时 GPIO52 输入/上拉/空闲高已测；传感器实际电平 UNVERIFIED |
| 边沿可配置 | 通过（离线） | `--edge falling/rising`，单测覆盖 |
| 去抖可配置 | 通过（离线） | 默认 10 ms，`--debounce-ms`；5–20 ms 口径文档化 |
| 一次遮挡一次采集 | 通过（逻辑） | 单测 + 板上台架；未接真实传感器 |
| 无触发超时 | 通过（离线） | 单测；超时 `completed=false`、返回码 2 |
| 20 次连续触发 | 通过（逻辑） | 单测 + 板上台架 |
| 日志字段 | 通过（离线） | JSONL 含完整字段；CSV 已扩展为审计视图（task/pin/edge/timing/capture/sha256/error） |
| 短释放毛刺不复触发 | 通过（离线） | `test_short_release_glitch_does_not_retrigger`；`release_ms < 20` 拒绝 |
| 实机硬件触发 PASS | **UNVERIFIED** | 无传感器/无真实采集；T37 执行 |

## 6. 交付物

- `k230/trigger/trigger_logic.py`、`board_pin.py`、`probe_pin.py`、`trigger_capture.py`
- `k230/trigger/tests/test_trigger_logic.py`、`tests/test_capture_order.py`、`tests/bench_trigger_logic.py`
- `k230/trigger/README.md`
- `k230/docs/runbook_trigger.md`
- `k230/docs/evidence/t36_gpio52_fpioa_20261127.txt`
- `k230/docs/evidence/t36_board_bench_20261127.txt`
- 本报告

未 commit；未修改其他域；未 claim T37/T39。

## 7. 风险与 T37 交接

1. 传感器可能是 5 V 或 NPN 开漏，直接接 GPIO52 会损坏/电平不匹配；T37 必须先量电平、
   按 T35 隔离方案接线。
2. 真实产品遮挡可能短于 10 ms；T37 用示波器测宽度后在 5–20 ms 内调 `--debounce-ms`。
3. 相机与 GPIO 轮询在同一 MicroPython 进程；实际采集延迟可能高于逻辑台架，T37 必须
   记录 `latency_ms`/`capture_service_ms` 分布，不能引用台架数字当实测。
4. `mpremote fs cp` 在本板不可用；部署必须用 `serial_put.py`，并核对文件大小。
5. 板上没有 dts 源；若后续拿到 SDK/dts，应补 PinMux 静态确认，替代当前的
   `UNVERIFIED`。
6. 去抖默认值存在任务文字与 Captain 口径冲突；若 T37 认为必须回到 20–50 ms，需
   书面变更并重跑测试，不得静默改默认值。