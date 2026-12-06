# T36 触发逻辑独立代码评审

- 日期：2026-11-27
- 评审人：algorithm_agent（独立评审，非实现者）
- 被评审任务：t36「K230 光电触发采集与防抖」，implementation，attempt_id `313722a5-eca0-403b-a6d7-3f8924300d7b`
- 评审任务：t40，attempt_id `0fdb79f3-5843-40f4-9f2e-1486f9defe7b`
- 评审范围：只读 `k230/trigger/**`、`k230/docs/reports/2026-11-27_T36_trigger_debounce.md`、`k230/docs/runbook_trigger.md`、`hardware/docs/photoelectric_sensor.md`（T35 契约）；只写本报告，不修改 `k230/**`，不 commit
- **结论：`needs_revision`**（4 条 finding：2 medium、1 medium、1 low；见 §5）
- T36 当前状态不变：**IMPLEMENTED / OFFLINE TESTS PASS / BOARD LOGIC BENCH PASS / HARDWARE TRIGGER UNVERIFIED**；本评审不把台架结果升级为 `VERIFIED`，也不替代 T37 实机验证。

## 1. 评审方法

1. 逐行阅读 `trigger_logic.py`（267 行）、`trigger_capture.py`（247 行）、`board_pin.py`（49 行）、`probe_pin.py`（64 行）、`tests/test_trigger_logic.py`（219 行）、`tests/bench_trigger_logic.py`（70 行）。
2. 独立执行主机侧验证（不是复述报告）：
   - `python -m unittest discover -s k230/trigger/tests -p "test_*.py" -v` → `Ran 15 tests ... OK`，exit 0；
   - `python -m py_compile` 六个文件 → `PY_COMPILE_EXIT=0`；
   - 用纯状态机追加探针，检查 `release_ms` 边界、`pin` 范围、`run_completed` 语义（见 §5）。
3. 对照 T35 `hardware/docs/photoelectric_sensor.md` §1.2/§3.4 与 T36 报告 §5 验收矩阵，逐项判断“代码/测试能证明什么、不能证明什么”。
4. 未重跑板上台架、未接真实传感器、未跑 `trigger_capture.py` 真实采集；本报告不引用未执行的实机结果。

## 2. 评审结论摘要

| 评审点 | 结论 | 依据 |
|---|---|---|
| 1. idle→debounce→active→release→idle；一次遮光一次触发；释放期抖动不重复 | **默认配置通过** | 状态机 104–142 行；单测 `test_one_occlusion_one_trigger`、`test_release_must_be_stable_before_rearm`、`test_twenty_consecutive_occlusions`；但 `release_ms` 可被配置为 0/1，见 F-01 |
| 2. 2**30 回绕；超时与事件同 tick 优先级 | **通过** | `ticks_diff` 43–45 行；`TriggerSession.poll` 161–169 行事件先返回；单测 `test_ticks_wrap_at_2_to_30`、`test_event_wins_over_timeout` |
| 3. debounce 5–20 ms、release、edge、pin 参数校验 | **部分不通过** | debounce/edge 已校验；release 仅“非负”、pin 仅“非负 int”，见 F-01/F-02 |
| 4. 采集失败/超时不得误判 completed | **判定逻辑通过；exit code 有观察项** | `run_completed` 245–252 行；单测 `test_completed_requires_no_timeout`；超时 rc=2；采集失败时 summary `completed=false`，但进程 rc 仍为 0，见 §7 观察 |
| 5. JSONL/CSV 满足 t16 字段 | **JSONL 通过；CSV 与报告表述不一致** | JSONL 含 `trigger_id/trigger_timestamp/capture_latency_ms/capture_ok/capture_bytes`；CSV 仅 11 字段，报告却称“CSV 字段与 JSONL 一致”，见 F-04 |
| 6. 测试覆盖毛刺、连续遮挡、释放锁定、超时、回绕、配置错误 | **通过（有边界缺口）** | 15 个 host 单测 + 板上 4 组台架；release=0、pin 越界、timeout 回绕未覆盖，分别对应 F-01/F-02 与 §7 |
| 7. PinMux 只写“运行时查询”，未把 UNVERIFIED 写成已验证 | **通过** | 报告 §2、README §2、runbook §2 均写 DTS/原理图 UNVERIFIED；仅证明查询时 GPIO52 输入/上拉/空闲高 |
| 8. 与 T35 电气契约冲突（默认 10 ms vs 任务文字 20–50 ms） | **已记录，默认配置一致** | 报告 §1 第 21–23 行、README §2 记录 Captain 最终口径 10 ms/5–20 ms；默认 falling/pull-up 与 T35 一致；rising 模式是另一套硬件假设，见 §7 观察 |

## 3. 状态机与计时（评审点 1、2）

### 3.1 状态迁移

`DebouncedTrigger.update` 的迁移与报告描述一致：

- `idle` 检测到有效电平 → `debouncing`，记录候选起点；
- 有效电平持续 `debounce_ms` → 产生一个 `TriggerEvent`，进入 `active`；
- `active` 期间持续有效不重复；变为无效 → `releasing`；
- `releasing` 期间有效电平回归 → 回 `active`，不产生新事件；无效电平稳定 `release_ms` → `idle` 重新武装。

默认参数 `debounce_ms=10, release_ms=20` 下，一次遮挡只产生一个事件；持续低电平 1000 ms 仍只 1 次；释放不足 20 ms 时再次遮光不会触发。15 个 host 单测全部通过；板上台架 4 组（毛刺、20 次连续遮挡、无触发超时、2**30 回绕）通过。**状态机默认行为符合 T35 的“一次遮光一次采集、释放稳定 20 ms 后重新武装”。**

### 3.2 回绕与超时优先级

`ticks_diff(now, then) = (now - then) & (2**30 - 1)`，declear 了 2**30 ms 回绕；单测在 `base=(2**30)-10`、事件 tick 1 处验证通过。`TriggerSession.poll` 先返回事件，再检查超时，因此同一 tick 事件优先；单测 `test_event_wins_over_timeout` 通过。超时 `timed_out` 只在没有事件的 poll 中置位，`run_completed` 对 `timed_out=True` 返回 False。**结论：通过。**

注意：超时是“从首次 poll 起的运行截止时间”，不是每次触发后重置的 idle timeout；当前文档称“无触发超时”，T37 若需要“每次触发后重新计时”的语义，应在 T37 前明确，不能默认。

### 3.3 采集失败/超时与 completed

- 超时：`trigger_capture.main` 置 `rc=2`，summary `timed_out=true`，`run_completed` 返回 False；
- 采集失败：`_capture_one` 捕获异常，`capture_ok=false`、`capture_bytes=0`，记录 `error`；`TriggerStats.captures_failed` 增加；`run_completed` 返回 False；
- 单测 `test_completed_requires_no_timeout` 覆盖 `(rc=0, timed_out=True)`、未达目标、`captures_failed=1` 三种情况。

**判定逻辑正确，不会把超时或采集失败写成 `completed=true`。** 但见 §7 的 exit code 观察项：采集失败且已达到 `max_triggers` 时，`main` 仍返回 0，只有 summary 的 `completed=false`；自动化若只看退出码会误读。

## 4. 参数校验与 T35 契约（评审点 3、8）

- `edge`：只接受 `falling`/`rising`，非法值抛 `ValueError`；有单测。
- `debounce_ms`：拒绝负数、bool、4 和 21；只接受 5–20；有单测。Captain 最终口径 10 ms 默认、5–20 可配，与任务板文字 20–50 ms 的冲突已在 T36 报告 §1 记录，**不重复作为 finding**。
- `release_ms`：只检查“非负整数”，0 和 1 被接受；默认 20，但配置可关闭释放锁定，见 F-01。
- `pin`：只检查“非负整数”，64/999/2**31 均通过 `validate_config`，直到 `board_pin` 的 `getattr(FPIOA, "GPIO%d")` 才失败，见 F-02。
- T35 默认契约：idle 高、active 低、下降沿、外部 10k 上拉、释放高稳定 ≥20 ms；默认参数 `falling/10/20` 与之一致。`board_pin` 在 falling 时启用内部上拉（与外部 10k 并联），不违反 T35；在 rising 时启用内部下拉，T35 §3.4 明确禁止该电路使用内部下拉——rising 只能用于“外部 idle 低”的另一套接线，不能直接套 T35 的 10k 上拉电路。当前 README/runbook 未把这个前提写成醒目警告，见 §7 观察。

## 5. Findings（需修复后重审）

### F-01（medium）`release_ms=0/1` 被接受，短释放毛刺可重复触发

- 文件/行：`k230/trigger/trigger_logic.py:54-58`；契约见 `k230/trigger/README.md:20` 与 `hardware/docs/photoelectric_sensor.md:48`。
- 问题：`validate_config` 对 `release_ms` 只拒绝负数，0/1 合法。用纯状态机探针复现：`release_ms=1` 时序列 `(1,0),(0,1),(0,11),(1,12),(1,13),(0,14),(0,24)` 产生 **2 个 trigger**（tick 11、24）；`release_ms=0` 同样。2 ms 的高电平毛刺就足以重新武装，违反“释放期抖动不重复触发”和 T35 的 20 ms 释放锁定。默认 20 ms 正常，但配置校验没有拒绝危险值。
- 要求修复：在 `validate_config` 中为 `release_ms` 设定安全下限（至少 20 ms，或明确允许 5–20 ms 但拒绝 0/1 并在文档写清“低于 20 ms 仅台架”），并新增回归测试：短释放毛刺不得产生第二个 trigger。若确实需要 0 用于测试，必须加显式 `--unsafe-release` 之类的独立开关，不能与生产默认同一路径。

### F-02（medium）`pin` 只校验非负整数，越界引脚延迟到板端才报错

- 文件/行：`k230/trigger/trigger_logic.py:50-51`；`k230/trigger/board_pin.py:24-27`。
- 问题：`validate_config(pin=64)`、`pin=999`、`pin=2**31` 均返回 True；`trigger_capture`/`probe_pin` 随后在 `getattr(FPIOA, "GPIO%d")` 才失败。配置错误应在参数层拒绝，而不是在已经初始化 FPIOA/相机路径时失败；尤其 `probe_pin` 不调用 `validate_config`，错误路径不一致。
- 要求修复：按 K230 可用 GPIO 范围（至少 0–63，具体以 FPIOA 表为准）校验 `pin`，并让 `probe_pin` 复用同一校验；新增 `pin=64/999` 拒绝测试。

### F-03（medium）`trigger_timestamp` 是 JPEG 保存后的时间，不是触发时刻

- 文件/行：`k230/trigger/trigger_capture.py:88-105`（`image.save` 后才调用 `fps_stats.timestamp_text()`）；`k230/trigger/trigger_logic.py:230`（作为 `trigger_timestamp` 写入）。
- 问题：`trigger_timestamp` 的语义应是触发事件时间（与 `trigger_ticks_ms`/`edge_ticks_ms` 对齐），但当前在快照保存完成后才取 `time.localtime()`；JPEG 保存耗时直接叠加到该字段。`capture_latency_ms` 已从 `edge_ms` 计算，因此延迟本身可复核，但 t16 消费方若用 `trigger_timestamp` 与 PLC/产线时间对齐，会看到“采集完成时间”，不是“触发时间”。同一记录的 `trigger_ticks_ms` 与 `trigger_timestamp` 可能跨秒不一致。
- 要求修复：在 `session.poll` 返回事件后、调用 `sensor.snapshot()` 前取一次本地时间文本（或把边沿 tick 映射到墙钟），作为 `trigger_timestamp` 传入 `_capture_one`/`event_record`；明确 `trigger_timestamp` 的定义并加测试（注入固定时间文本，断言不随保存延迟变化）。若团队决定它表示“采集完成时间”，应改名（如 `capture_timestamp`）并同步 t16 协议，不能沿用 `trigger_` 前缀。

### F-04（low）CSV 与 JSONL 字段不一致，报告却写“一致”

- 文件/行：`k230/trigger/trigger_logic.py:28-40`（CSV 11 字段）与 `214-242`（JSONL 记录含 `task/pin/edge/debounce_ms/release_ms` 等）；`k230/docs/reports/2026-11-27_T36_trigger_debounce.md:64-66` 写“CSV 字段与 JSONL 一致”。
- 问题：CSV 缺 `task/pin/edge/debounce_ms/release_ms/sha256/error/capture_service_ms`，且 `exposure_us/gain_db` 由 `_capture_one` 后加；JSONL 有而 CSV 无。t16 要求的五个字段在 CSV 中存在，**字段存在性不构成 t16 阻塞**，但报告的事实陈述错误，后续按 CSV 做审计会丢 pin/edge/参数信息。
- 要求修复：二选一——(a) 修正报告/README，明确 CSV 是精简审计视图、JSONL 是完整记录，列出差异；(b) 扩展 `CSV_FIELDS` 与 header，使 CSV 覆盖 JSONL 的审计字段。无论哪种，报告不得再写“完全一致”。

## 6. 验收矩阵复核（不升级状态）

T36 报告 §5 的矩阵复核如下；“通过（离线/逻辑）”只代表主机或板上逻辑，不代表实机：

| 验收项 | 报告状态 | 本评审复核 |
|---|---|---|
| GPIO 配置与 T35 电平契约一致 | 部分 | **部分**：运行时 GPIO52 输入/上拉/空闲高有证据；传感器实际电平、隔离、DTS 保留均 UNVERIFIED。未见 T35 的“待 Lead 批准”书面批准，GPIO52 仍是候选；T37 接线前需确认。 |
| 边沿可配置 | 通过（离线） | **通过（离线）**：falling/rising 均有单测。 |
| 去抖可配置 | 通过（离线） | **通过（离线）**：5–20 ms 校验有测试；任务板 20–50 ms 默认值被 Captain 10 ms 口径覆盖，已记录。 |
| 一次遮挡一次采集 | 通过（逻辑） | **默认配置通过（逻辑）**；release 边界见 F-01。 |
| 无触发超时 | 通过（离线） | **通过（离线）**：超时 rc=2、`completed=false`；事件同 tick 优先有测试。 |
| 20 次连续触发 | 通过（逻辑） | **通过（逻辑）**：host 20 次、板上台架 20 次。 |
| 日志字段 | 通过（离线） | **JSONL 通过**；CSV 差异见 F-04。 |
| 实机硬件触发 PASS | **UNVERIFIED** | **UNVERIFIED**：未接传感器、未跑真实 `trigger_capture.py`，本评审不能改为 PASS。 |

任务板五条验收的结论：第 1 条“部分”、第 2 条默认值通过但配置边界有 F-01、第 3 条测试覆盖通过、第 4 条字段通过但 F-03/F-04、第 5 条“未写实机 PASS”通过。**因此不能给 `pass`。**

## 7. 非阻塞观察（不作为本次 findings，但需 T37/后续注意）

1. **exit code 与 completed 不一致**：`trigger_capture.main` 在采集失败但已达到 `max_triggers` 时仍返回 0（`k230/trigger/trigger_capture.py:196-197,235`），summary 的 `completed=false`。如果 T37 用退出码判断成功，会误读；建议在 `captures_failed>0` 时返回非零（如 3），或明确“只看 summary”。
2. **rising 模式与 T35 接线**：`board_pin.py:33-34` 在 rising 时启用内部下拉，而 T35 §3.4 禁止该电路内部下拉；rising 只适用于“外部 idle 低”的另一套接线，不能直接套 T35 的 10k 上拉。README/runbook 应加醒目警告；默认 falling 不受影响。
3. **超时语义**：`TriggerSession` 的超时从首次 poll 起算，不是每次触发后重置；若 T37 期望“无产品 idle 超时”，需在 T37 前确认，否则连续产品运行到截止时间会被判 timeout。
4. **测试边界缺口**：未覆盖 `release_ms=0/1`、`pin` 越界、timeout/release 回绕、真实采集失败路径；前两项已列入 F-01/F-02，回绕逻辑由同一 `ticks_diff` 保证，但建议补 timeout 回绕单测。

## 8. 评审限制

- 本评审未修改任何 `k230/**` 实现，未 commit；只在 `docs/integration/reviews/` 写本报告。
- 未重跑板上台架（COM16 当前不在线），未接真实光电传感器，未执行真实触发采集；板上证据引用自 T36 的 `k230/docs/evidence/t36_board_bench_20261127.txt` 与 `t36_gpio52_fpioa_20261127.txt`，并明确其边界。
- 评审命令与结果均为本次实际执行；主机 `python` 为 ESP-IDF 自带 3.11（仅用于纯 Python 状态机测试与 py_compile），不是 T36 板上运行时。
- 结论：**needs_revision**；请 k230_agent 修复 F-01/F-02/F-03/F-04 后提交重审（重点复跑 15 个单测并新增回归用例），再进行 T37 实机验证。T37 不得以本次评审或板上台架替代真实传感器证据。