# T64 独立复审报告：T55 上位机串口接入/回放（round 3）

- 复审对象：t63（T55 repair round 3）
- 复审任务：t64，attempt 2，attempt_id `30753fe5-bbe5-4e15-a76a-883ab9c6af33`
- 复审日期：2026-12-02
- 复审范围：`pc_host/app/serial_ingest.py`、`pc_host/tests/test_serial_ingest.py`、`pc_host/samples/t56_replay.jsonl`、t63 报告与相关 T16 证据
- 结论：**PASS（静态/离线复审）**。t63 的 F-01/F-02/F-03 已闭合，未发现新的阻塞问题；真实串口、真实相机、MQTT/存储仍未验证，本报告不把它们写成 PASS，也不把 T55/T63 写成 VERIFIED。

## 1. Preflight 与输入

复审前确认：

- 当前任务板 t64（review，round 3，reviewed task=t63）；无其他进行中的 algorithm_agent 任务。
- 读取 `pc_host/app/serial_ingest.py`（519 行）、`pc_host/tests/test_serial_ingest.py`、`pc_host/samples/t56_replay.jsonl`、`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md`、`pc_host/README.md`、T16 两份证据日志、`pc_host/protocol/schema.json` 时间戳。
- 只写本报告；未改 `pc_host/**`、`k230/**`、`pc_host/protocol/schema.json`；未 commit。

## 2. t63 修复核对

### F-01 依赖缺失快速失败（PASS）

- `serial_ingest.py:49` 新增 `class DependencyError(RuntimeError)`。
- `:54` `DISCONNECT_ERRORS = TRANSPORT_ERRORS`，不再把 `RuntimeError` 当作可重连断线。
- `RealSerialTransport` 缺 pyserial 时抛 `DependencyError`（`:264-265`）。
- `run_ingest` 构造 transport 只捕获 `DISCONNECT_ERRORS`（`:318-330`）；`DependencyError` 向上抛出，不进入 0.5/1/2/5 s 退避。
- `main` 先捕获 `DependencyError`，写 stderr 并 `return 2`（`:501-503`）。
- 独立探针：`si._pyserial=None`，`--port COM1 --headless --out <temp>` → **exit 2，43.2 ms**，stderr `ERROR 依赖/配置错误（不重试）: pyserial 未安装…`，无 `RECONNECT_WAIT`。
- 回归用例：`test_factory_dependency_error_propagates_without_backoff`、`test_missing_pyserial_exits_2_quickly_without_retry`（`test_serial_ingest.py:293,305`）通过。

### F-02 精确 20 KiB 帧拒绝（PASS）

- `FrameProcessor.process`（`:189-237`）在 `len(raw) > MAX_FRAME_BYTES` 时生成 `V017_STREAM_LINE_INVALID`，只写 invalid-log，不写合法 JSONL（`:191-210`）。
- `FrameSplitter` 对完整超长行和超长残行分别丢弃并计数（`:85-93`），不会把超长帧送进 `process`。
- 用例 `test_exact_20480_byte_valid_json_via_run_ingest`、`..._via_replay_file`（`:318,332`）使用精确 20,480 B 合法 JSON，断言 `valid=0 / invalid=1 / V017 / 输出为空`。
- 独立探针经 `run_ingest` 喂入 20,480 B 合法 JSON：`valid=0 invalid=1 output_bytes=0`，无崩溃。

### F-03 验证命令不再污染默认样本（PASS，带过程说明）

- 本轮所有回放/UI 验证均显式使用 `$env:TEMP` 下的 `--out`，没有写入 `pc_host/samples/t56_replay.jsonl`。
- 复审开始时一度执行了未带 `--out` 的 `--smoke-ui`，导致默认样本被追加一条记录（2,565 B → 4,730 B，SHA `A2A477C9…`）；已按 t56/t60 原始 2,565 B 截断恢复，恢复后 SHA-256 为 `6F79273C5B94E6CBFE1EE95032D667E1D36A48F0B9C4F17203125B8761B73B57`，与 t56/t60 记录一致。最终样本仍为 2,565 B、1 行、1 条合法 JSON，无净变更。
- 这是复审过程的验证卫生问题，不是 t63 代码缺陷；已在后续命令中固定 `--out`。

## 3. 实测结果

| 检查 | 命令 | 结果 |
|---|---|---|
| 单元测试 | `algorithm\.venv\Scripts\python.exe -m unittest discover -s pc_host/tests -v` | **Ran 34 tests, OK**，exit 0（21 个 serial_ingest + 13 个 T50 mock UI） |
| 语法 | `python -m py_compile pc_host/app/serial_ingest.py` | exit 0 |
| T16 真实日志回放 | `... --replay k230/docs/evidence/t16/board_t13_upload.log --headless --out <temp>` | valid=1 / invalid=15 / bytes=1990，输出 1 行 2,565 B，exit 0 |
| T16 smoke 日志回放 | `... --replay k230/docs/evidence/t16/board_smoke.log --headless --out <temp>` | valid=1 / invalid=6 / bytes=1336，exit 0 |
| UI 冒烟 | `... --replay ... --smoke-ui --out <temp>` | exit 0；REPLAY ONLY 横幅与只读展示路径存在 |
| 缺 pyserial | `si._pyserial=None; main(["--port","COM1","--headless","--out",temp])` | exit 2，43.2 ms，无退避 |
| 超长帧 | 20,480 B 合法 JSON 经 run_ingest/replay_file | valid=0，invalid=1，V017，输出为空 |
| 断线半帧 | factory 连续 2 次 `PermissionError` / 半帧后断线 | sleeps `[0.5,1.0]`，`partial_dropped=1/20 B`，随后 valid=1、invalid=0 |
| 样本完整性 | 恢复后 SHA-256 | `6F79273C5B94E6CBFE1EE95032D667E1D36A48F0B9C4F17203125B8761B73B57`，2,565 B |
| 空白/差异 | `git diff --check` | exit 0（仅有 CRLF 警告，非 T64 文件） |

回放输出中合法 JSONL 只有 1 行；15 条非法行全部写入独立 invalid-log（逐行计数、V000），没有进入合法 JSONL，也没有中断进程。

## 4. 代码抽查

- `FrameSplitter`（`:64-109`）：半行缓冲、去除 `\r`、跳过空行、完整行 >64 KiB 丢弃、残行 >64 KiB 清空、`discard_partial()`、`flush()`；断线时由 `_drop_partial` 清缓冲并累加 `partial_dropped/partial_bytes_dropped`。
- `FrameProcessor.process`（`:189-237`）：先做帧级上限，再 UTF-8 `errors="replace"` 解码，`validate_json` 通过才写合法 JSONL；非法行只写 invalid-log 并继续。
- `run_ingest`（`:297-367`）：构造失败与读失败统一进入断线计数、清半帧、0.5/1/2/5 s 退避；单次断线不退出；3 次空读后 flush 残行正常返回；`finally` 关闭 transport。
- `replay_file`（`:370-386`）：按 1,024 B 分块喂入，故意切出半行，覆盖拼接路径；`processor.close()` 在回放结束后调用。
- `main`（`:488-515`）：`--replay` 与 `--port` 互斥；`--port` 分支 `try/finally` 关闭 processor；`DependencyError` 快速 exit 2；`RuntimeError`/`TRANSPORT_ERRORS` 兜底 exit 2。

## 5. 验收矩阵

| t64 验收项 | 结果 | 证据 |
|---|---|---|
| T55 13 新测试 + 既有 13 测试全过 | PASS（当前 34 个，含 t59/t63 回归） | 34 tests OK，exit 0 |
| py_compile、回放 CLI、`--smoke-ui` exit 0 | PASS | 三项均 exit 0 |
| 分帧/超长丢弃/流尾 flush/断线重连正确 | PASS | 代码抽查 + 半帧/超长/断线探针 |
| 非法行不写 JSONL、不因单次断线退出 | PASS | 输出 1 行合法 JSONL；15 行仅进 invalid-log；断线后 valid=1 |
| T16 两份日志统计与报告一致 | PASS | 1/15/1990、1/6/1336，输出行数与报告一致 |
| 非法行逐行拒绝而非崩溃 | PASS | 15 条 V000 逐行记录，进程 exit 0 |
| 未改 `k230/**`、`pc_host/protocol/schema.json` | PASS（附并发观察） | schema 仍为 2026-12-01 17:11:59；t63 交付集中在 `pc_host/app`、`pc_host/tests`、`pc_host/samples`、`docs/pc` |
| 未声称真实串口/相机/MQTT PASS | PASS | 报告与 UI 均标注 OFFLINE/REPLAY ONLY；真实串口、相机、MQTT 未验证 |

## 6. 非阻塞观察

1. **O-01（low，T20）**：`--port COM1`（不存在的端口）按断线语义无限退避，CLI 不退出；t63 报告 §7 已记录，T20 需要最大重试/超时。
2. **O-02（low，范围登记）**：t63 实际修改了 `pc_host/tests/test_serial_ingest.py` 和 `pc_host/samples/t56_replay.jsonl`，但 changedPaths 只登记 app 与报告；属于验证回归与 verify 产物，不影响代码结论，建议后续 append-only 补充。
3. **O-03（范围观察）**：复审期间 `k230/kpu_pipeline/protocol_v1.py`、`serial_upload.py`、`tests/test_t16_protocol.py` 在 11:29 被其他并发任务修改，晚于 t63 的 `pc_host/app/serial_ingest.py`（11:22:40），不归属于 t63；本任务未改 `k230/**`，也无法据此评价这些并发改动。
4. **O-04（low）**：t64 验收文字写“26 个测试”，当前实际 34 个（t59/t63 增加了回归用例）；是超集，不构成失败。
5. **O-05（过程说明）**：见 §2 F-03 的默认样本追加与精确恢复；无净文件差异。

## 7. 结论

t63 已闭合 t60 的 F-01（依赖缺失无限重连）、F-02（精确 20 KiB 帧测试绕过 `run_ingest`）与 F-03（验证命令污染默认样本）问题；离线串口接入/回放实现符合 T55 当前契约。**本复审结论为 PASS（静态/离线）**，不表示真实 USB CDC 串口、真实相机、真实光电触发或 MQTT/存储已经验证；这些仍由 T20/T37 等实机任务负责，不能写成 VERIFIED。