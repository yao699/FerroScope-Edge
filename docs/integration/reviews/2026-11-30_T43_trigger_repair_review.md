# t44 / T43 触发逻辑修复复审（round 2）

> 复审对象：t43 repair-round-2（F-01..F-04 离线修复，k230_agent）
> 复审人：algorithm_agent　｜　日期：2026-11-30　｜　范围：`k230/trigger/**`、T36 报告/README
> 结论：**PASS（静态/离线）** — 四个 finding 均已关闭，20 个离线测试通过，未发现回归；
> 硬件触发仍为 **UNVERIFIED**，本结论不能写成实机 PASS。

## 1. 复审输入与边界

| 项目 | 内容 |
| --- | --- |
| 被审实现 | `k230/trigger/trigger_logic.py`（293 行）、`trigger_capture.py`（255 行）、`probe_pin.py`、`board_pin.py`、`tests/test_trigger_logic.py`、`tests/test_capture_order.py` |
| 修复声明 | t43：F-01 `release_ms>=20`；F-02 GPIO 0..63；F-03 timestamp 在 `snapshot()` 前；F-04 CSV/JSONL 字段统一 |
| 参考契约 | T36 报告验收矩阵、T35 电平/释放锁定约定、t40 复审 F-01..F-04 |
| 环境 | Windows；CPython 3.12.13（algorithm/.venv）；无 COM16、无光电传感器、无真实采集 |
| 边界 | 只做代码/测试复核；不修改 `k230/**`；不重跑台架；不把离线测试写成硬件验证 |

## 2. 逐条关闭情况

### F-01（medium）`release_ms=0/1` 可重复触发 — 已关闭

- `trigger_logic.py:21` 新增 `MIN_RELEASE_MS = 20`；`trigger_logic.py:80-84` 在
  `validate_config` 中拒绝 `release_ms < 20`；`DebouncedTrigger.__init__` 调用该校验。
- 独立探针：`release_ms=0/1/19` 全部 `REJECT`，`20/21` `ACCEPT`；
  `DebouncedTrigger(release_ms=1)` 直接抛 `ValueError`，旧的“短释放重新武装”路径不可构造。
- 回归测试：`test_release_below_safe_minimum_is_rejected`、
  `test_short_release_glitch_does_not_retrigger` 均 OK。
- 结论：与 T35 的 20 ms 释放锁定一致，F-01 关闭。

### F-02（medium）`pin` 只校验非负 — 已关闭

- `trigger_logic.py:22` `MAX_GPIO = 63`；`:58-66` `validate_pin` 要求 `int`、非 `bool`、
  `0 <= pin <= 63`；`probe_pin.py:36` 在映射前复用 `validate_pin`。
- 独立探针：`0/52/63` `ACCEPT`；`64/999/-1/True` 全部 `REJECT`，错误信息明确为
  `pin must be a K230 GPIO number in the 0..63 range`。
- 回归测试：`test_pin_outside_k230_gpio_range_is_rejected`（64/999）OK。
- 结论：越界值在进入 `board_pin.setup_input_pin` 前即失败，F-02 关闭。

### F-03（medium）`trigger_timestamp` 是 JPEG 保存完成时间 — 已关闭

- `trigger_capture.py:84-89` 在事件接受后、`sensor.snapshot()`（`:94`）之前采样
  `capture_timestamp` 与 `capture_latency_ms`；`:111` 将其作为
  `timestamp_text` 传入 `event_record`，`:118` 写回 `capture_latency_ms`。
- `test_capture_order.py::test_timestamp_before_snapshot` 用 fake sensor 断言调用顺序
  严格为 `["timestamp", "snapshot"]`，且 `trigger_timestamp` 等于采样文本；测试 OK。
- `capture_service_ms`（`:119-121`）仍表示从事件到保存完成的总服务时间；
  `latency_ms` 仍为完整服务时间，语义与字段名在报告中已区分。
- 结论：`trigger_timestamp` 不再受 JPEG 编码/写盘时间污染，F-03 关闭；t16 对齐时
  应使用 `trigger_timestamp`/`capture_latency_ms`，不要把 `latency_ms` 当触发时刻。

### F-04（low）CSV 字段少于 JSONL、报告误称“一致” — 已关闭

- `trigger_logic.py:30-50` 的 `CSV_FIELDS` 扩展为 19 个审计字段：`task, trigger_id,
  trigger_timestamp, trigger_ticks_ms, edge_ticks_ms, latency_ms, capture_latency_ms,
  capture_service_ms, capture_ok, capture_bytes, exposure_us, gain_db, capture_path,
  pin, edge, debounce_ms, release_ms, sha256, error`。
- `csv_header()`/`csv_row()` 按该元组输出；`trigger_capture.py:131` 在每次采集后写 CSV。
- T36 报告 `:67-70` 与 `k230/trigger/README.md:110-111` 改为“CSV 是审计视图，覆盖
  JSONL 的 ...；JSONL 仍为逐条完整记录”，不再声称字段完全一致。
- 回归测试：`test_csv_covers_audit_fields`、`test_csv_escapes_path_with_comma` OK。
- 结论：字段语义与文档一致，F-04 关闭。

## 3. 验收矩阵复核（不把 IMPLEMENTED/台架 PASS 写成 VERIFIED）

| T36 验收项 | 复审结论 | 证据/说明 |
| --- | --- | --- |
| 状态机默认契约 | 通过（离线） | 默认 pin=52/edge=falling/debounce=10/release=20；单测 OK |
| 2**30 tick 回绕 | 通过（离线） | `ticks_diff` 取模；`test_ticks_wrap_at_2_to_30` OK |
| 超时语义 | 通过（离线） | 无触发超时 `completed=false`、rc=2；事件优先；单测 OK |
| 配置校验 | 通过（离线） | pin 0..63、debounce 5..20、release ≥20；独立探针 + 单测 |
| 日志字段 | 通过（离线） | JSONL 完整字段；CSV 审计字段 19 列；转义测试 OK |
| 一次遮挡一次采集 | 通过（离线） | 持续低不重复、短释放毛刺不重触发、20 次连续遮挡；单测 OK |
| 上升沿可配置 | 通过（离线） | `test_rising_edge_is_configurable` OK |
| 真实传感器/触发采集 | **UNVERIFIED** | 无 COM16/传感器/真实边沿；T37 负责 |
| DTS/原理图级 PinMux | **UNVERIFIED** | 仅运行时 FPIOA 查询；报告已标 UNVERIFIED |
| 实机性能（latency/exposure/丢帧） | **UNVERIFIED** | 台架数字不能当实测；T37 记录 |

## 4. 验证命令与结果

```text
python -m unittest discover -s k230/trigger/tests -p "test_*.py" -v
Ran 20 tests in 0.006s
OK
exit 0

python -m py_compile k230/trigger/{trigger_logic,trigger_capture,board_pin,probe_pin}.py \
  k230/trigger/tests/{test_trigger_logic,test_capture_order}.py
PY_COMPILE_EXIT=0
```

独立探针（CPython，纯状态机）：

```text
release 0/1/19 REJECT; release 20/21 ACCEPT
pin 0/52/63 ACCEPT; pin 64/999/-1/True REJECT
DebouncedTrigger(release_ms=1) -> ValueError
```

未执行：板上台架重跑、真实光电触发、JPEG/JSONL 实采、T37 的曝光/延迟测量。
因此本报告只对静态逻辑和离线测试负责。

## 5. 回归与残余风险

- **无回归**：20 个测试覆盖状态机、回绕、超时、配置、日志、采集顺序；全部通过。
- 残余（非阻塞，沿用 t40/ T36 报告）：
  1. `trigger_capture.main` 在 `capture_ok=false` 但达到 `max_triggers` 时仍可能返回 0，
     而 `summary.completed=false`；下游应以 `completed` 字段为准，不能只看退出码。
  2. 上升沿配置会启用内部下拉（`board_pin.py:33-34`），与 T35 的外部 10k 上拉接法
     不一致；当前默认下降沿安全，改用上升沿必须改为 idle-low 接线。
  3. 超时是“从首次 poll 起的整段运行 deadline”，不是每次空闲重新计时；使用方需在
     runbook 中说明。
  4. 以上均不改变 F-01..F-04 的关闭结论；硬件项仍待 T37。
- **不得写 VERIFIED**：本轮没有实机证据；T36/T43 只能是 IMPLEMENTED + 离线 PASS。

## 6. 结论

t43 对 F-01..F-04 的修复与声明一致，配置门禁、时间戳顺序、CSV 审计字段和文档均
已落实，20 个离线测试通过，未发现回归。**t44 verdict = pass（静态/离线）**。
后续 T37 必须重新部署最终构建并用真实传感器验证；本报告不替代 T37，也不把
硬件触发标为 PASS。