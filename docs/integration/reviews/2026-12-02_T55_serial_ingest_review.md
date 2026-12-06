# T55 上位机串口接入/回放独立复审

- 日期：2026-12-02
-  reviewer：algorithm_agent
- 任务：`t57`（review of `t55`），attempt `d573a5a4-2c09-45ef-8881-307f7ff57559`
- 被审对象：`pc_host/app/serial_ingest.py`、`pc_host/tests/test_serial_ingest.py`、T55 交付说明
- 范围：只读评审；本报告是本次唯一写入，未改 `pc_host/**`、`k230/**`、`tests/**`、schema，也未 commit。
- **结论：NEEDS_REVISION（不通过）**。离线回放主路径与 26 项测试通过，但断线重连的“重开 transport 失败”路径会直接退出，且断线时半帧缓冲未清理、超长完整帧绕过 T14 的 16 KiB 上限；不能判定“单次断线不退出 / 超长帧被拒绝”。

## 1. 评审输入与边界

- T55 报告：`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md`（107 行）。
- 实现：`pc_host/app/serial_ingest.py`（450 行，18,089 B，SHA-256 `F8F71B62266C1FE798F4259F7348DFAACC77532A77A6D1D611844E321B6423B0`）。
- 测试：`pc_host/tests/test_serial_ingest.py`（221 行，13 个 T55 用例）+ `pc_host/tests/test_mock_data.py`（13 个既有用例）。
- 夹具/证据：`pc_host/tests/data/t16_frame_ok.jsonl`、`t16_frame_no_detection.jsonl`；`k230/docs/evidence/t16/board_t13_upload.log`（1,990 B）、`board_smoke.log`（1,336 B）。
- 只审离线实现：真实 USB CDC、真实断线重插、连续流吞吐、MQTT、相机均未写成 PASS。

## 2. 实际执行与结果

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `python -m unittest discover -s pc_host/tests -v`（Python 3.11.15） | 0 | `Ran 26 tests in 0.152s`，`OK`（13 T55 + 13 mock UI） |
| `python -m unittest discover -s pc_host/tests -v`（`algorithm/.venv` Python 3.12.13） | 0 | `Ran 26 tests in 0.160s`，`OK` |
| `python -m py_compile pc_host/app/serial_ingest.py` | 0 | 无输出 |
| `python -m unittest discover -s tests/unit -q` | 0 | `Ran 40 tests in 0.087s`，`OK`（T14 未回归） |
| `python -m pc_host.app.serial_ingest --replay k230/docs/evidence/t16/board_t13_upload.log --headless --out <temp>` | 0 | valid=1（no_detection，trigger_id=1）/ invalid=15（全 V000），bytes_read=1990 |
| `python -m pc_host.app.serial_ingest --replay k230/docs/evidence/t16/board_smoke.log --headless --out <temp>` | 0 | valid=1（ok，crack，score=0.5，trigger_id=3）/ invalid=6（全 V000），bytes_read=1336 |
| `python -m pc_host.app.serial_ingest --replay ...board_t13_upload.log --smoke-ui --out <temp>` | 0 | Tkinter 窗口构建后自动关闭，REPLAY ONLY 横幅可见 |
| `git diff --check -- pc_host/README.md tests/README.md` | 0 | 无空白错误 |

回放统计与 T55 报告 §4 一致；非法行没有写入合法 JSONL（`--out` 文件只含 1 条合法记录），非法原因保留 `V000_JSON_INVALID`。

## 3. 验收矩阵

| 验收项 | 结论 | 证据/缺口 |
| --- | --- | --- |
| 13 新 + 13 既有测试共 26 全过 | PASS | 26 tests OK，Python 3.11.15 与 3.12.13 各一次 |
| `py_compile` exit 0 | PASS | exit 0 |
| 回放 CLI exit 0 | PASS | 两份 T16 日志 exit 0，统计与报告一致 |
| `--smoke-ui` exit 0 | PASS | 窗口构建并自动关闭，exit 0 |
| 分帧：半行/粘包/CRLF/流尾 flush | PASS（有缺口） | 半行、粘包、流尾用例通过；CRLF 去除 `\r`；**完整超长帧未按 T14 上限拒绝**，见 F-03 |
| 非法行逐行拒绝、不写 JSONL、不崩溃 | PASS | 混合日志 1 valid + 2 invalid；CLI 不崩溃 |
| 断线退避 0.5/1/2/5 s、不因单次断线退出 | **FAIL** | 读错误路径可按 0.5/1.0 重连；**重连时 transport 构造抛错直接退出**，见 F-01；断线半帧未清理，见 F-02 |
| 断线保留已写 JSONL、不重复写 | PASS | 现有用例断线前 1 帧 + 重连后 1 帧，JSONL 2 行；无回滚/重复 |
| 断线瞬间未读字节如实记录 | **FAIL（部分）** | 仅打印 `DISCONNECT`；半帧缓冲跨重连保留并污染下一帧，未计数/未丢弃，见 F-02 |
| UI/CLI 明确 REPLAY ONLY，不冒充实时 | PASS | 标题与红色横幅固定 REPLAY；headless 输出 `"mode": "OFFLINE/REPLAY"` |
| 未改 `k230/**`、`pc_host/protocol/schema.json` | PASS（未发现触碰） | schema mtime 2026-12-01 17:11:59、T55 文件为 2026-12-02；T55 报告 §7.6 声明未改；`git status` 中 k230 为既有未跟踪树 |
| 未声称真实串口/相机/MQTT 通过 | PASS | T55 报告 §7 明确列为未验证；本报告同样不写 PASS |

## 4. 发现（Findings）

### F-01 — high — 重连时 `transport_factory()` 抛错未纳入退避，单次断线即退出

- 文件/行：`pc_host/app/serial_ingest.py:266-270`（`transport = transport_factory()` 不在 `try` 内），`:432-440`（`main` 仅把异常转成 exit 2）。
- 问题：读循环只捕获 `read()` 的 `TRANSPORT_ERRORS`；断线后下一次循环重建 `RealSerialTransport`，`serial.Serial(...)` 在 USB 尚未重枚举/端口仍被占用时会抛 `SerialException/PermissionError/OSError`。该异常从 `run_ingest` 直接冒出，`main` 捕获后返回 2，进程结束，**不会继续 0.5/1/2/5 s 退避**。
- 复现（离线，fake factory）：第一次 `factory()` 抛 `PermissionError(13, "Access is denied")`，第二次返回正常帧；`run_ingest` 抛出 `PermissionError`，`calls=1`、`valid=0`。
- 影响：不满足验收“不会因单次断线退出”；真实 USB 拔出/端口重枚举正是该路径，T55 的“断线重连”声明过强。
- requiredFix：把 `transport_factory()` 调用放入与 `read()` 相同的异常处理/退避循环；构造失败也计 `disconnects`、按 0.5/1/2/5 s sleep、继续重试；增加“factory 连续抛错 N 次后成功”的用例，并断言不退出、最终收到帧。

### F-02 — medium — 断线时 `FrameSplitter` 半帧缓冲未清理，重连后污染下一帧

- 文件/行：`pc_host/app/serial_ingest.py:258`（`splitter` 在循环外只创建一次），`:273-284`（断线分支只关闭/重建 transport，没有 `splitter` 重置或残帧计数），`:295-296`（重连后继续 `splitter.feed`）。
- 问题：若断线发生在一条 JSON 的中途，缓冲区中的前半帧会保留；重连后新连接的第一条完整帧被拼到旧前缀后面，整行变成 `V000_JSON_INVALID`，**新帧丢失且只记一条 invalid**。实现没有记录“丢弃半帧”或字节数，和“断线瞬间未读字节丢失如实记录”不一致。
- 复现（离线）：第一段只送 `OK_FRAME[:half]` 后抛 `PermissionError`，第二段送完整的 `NO_DET_FRAME + "\n"`；结果 `valid=0, invalid=1, reconnects=1, disconnects=1`，唯一 invalid raw 以旧 OK 帧前缀开头。
- 影响：断线后至少丢一帧，且丢失原因被误记为 JSON 解析失败；对连续触发数据不可接受。
- requiredFix：在断线分支清空 `FrameSplitter` 的未完成缓冲，并把丢弃的半帧字节/行计入 `IngestStats`（例如 `partial_dropped`/`partial_bytes_dropped`）；或每连接新建 splitter。增加“半帧 + 断线 + 新完整帧”用例，断言新帧 valid=1、半帧被明确计数。

### F-03 — medium — 完整超长帧绕过 `MAX_LINE_BUFFER` 与 T14 `MAX_FRAME_BYTES`，V017 永不触发

- 文件/行：`pc_host/app/serial_ingest.py:48`（`MAX_LINE_BUFFER=65536`），`:64-81`（先按 `\n` 切行，再只在“无换行残缓冲”上检查大小），`:166-169`（直接 `validate_json`，没有 `validate_lines` 的 16 KiB 检查）；对照 `pc_host/protocol/k230_detection.py:91`（`MAX_FRAME_BYTES=16*1024`）与 `:228-232`（`validate_lines` 产生 `V017_STREAM_LINE_INVALID`）。
- 问题：一条**完整**的长行（带换行）不会进入 `len(self._buf) > max_buffer` 分支，因此 16–64 KiB 的完整帧被 `validate_json` 接受并写入 JSONL；T14 的 16 KiB 流上限和 V017 在 T55 路径中不可达。实测 20,889 B 的合法帧：`FrameProcessor.process` → `valid=True, codes=[]`；同一文本经 T14 `validate_lines` → `V017_STREAM_LINE_INVALID`。
- 影响：T55 报告的“校验（V000–V018）”与“超长丢弃”不成立；长帧可绕过协议上限，存在内存/处理成本风险。离线回放不崩溃，但协议一致性不满足。
- requiredFix：在 `FrameProcessor.process` 前置 `len(raw) > MAX_FRAME_BYTES` 检查并记 V017，或统一复用 `validate_lines([raw])`；`FrameSplitter.feed` 对完整行同样执行上限检查；增加“20 KiB 合法 JSON 行必须 invalid/V017 且不写 JSONL”的用例。

### F-04 — low — 报告中的源码行数与实际不一致

- 文件/行：`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md:23` 写 `18,089 B / 436 行`；实测 `serial_ingest.py` 为 450 行（18,089 B 一致）。
- 影响：不影响运行，但评审/审计时行号引用会偏差。
- requiredFix：把报告行数改为实际值（或删去行数，只保留字节数与 SHA-256）。

## 5. 非阻塞观察

1. `run_ingest` 的 `idle_polls_before_exit=3` 与 `read_timeout=0.2` 对 `--port` 同样生效：真实串口连续约 0.6 s 无字节即 flush 并退出。T55 是 OFFLINE/REPLAY ONLY，未声称实时守护，故不作为 finding；T20 接真实连续流时必须改为空闲不退出/外部停止条件。
2. `processor.frames` 保留所有帧（含 invalid），长回放/长时间运行时内存线性增长；离线短日志可接受，T20 需 bounded queue。
3. 报告 §3 的“CR”实际只处理 CRLF 的尾部 `\r`，不把单独 `\r` 当行分隔；若未来设备使用 CR-only，需要补协议/实现。当前 T16 证据为 `\n`/CRLF，未触发。
4. UI 只展示合法帧，非法行只在底部统计/`--invalid-log` 中可见；这符合“非法行不写入结果表”的安全取向，但排障时需同时看 invalid log。

## 6. 结论

T55 的离线回放主路径、校验、非法行隔离、REPLAY 标识和 26 项测试均通过，且没有把真实串口/相机/MQTT 写成已验证。  
但 **F-01（重连构造失败即退出）** 直接违反“单次断线不退出”的验收；**F-02（半帧跨重连污染）** 会导致断线后丢帧且错误归因；**F-03（16 KiB 上限/V017 绕过）** 使“逐行 T14 校验、超长丢弃”的声明不成立。故本次评审为 **NEEDS_REVISION**，修复 F-01..F-03 并补回归用例后重审；F-04 为低优先级文档修正。硬件项仍未验证，不得据此写真实串口 PASS。