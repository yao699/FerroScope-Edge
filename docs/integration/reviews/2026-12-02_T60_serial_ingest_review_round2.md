# T60 — T55 串口接入/回放复审（round 2）

- 日期：2026-12-02
- 评审人：algorithm_agent
- 任务：`t60`（review，attempt `c8bec678-ef54-49a1-a0a9-d1a6eb041996`）
- 被审对象：`t59`（repair round 2，attempt `21bdb4cb-9260-4698-8eb5-f76b36889e09`），对应 `t55`
- 评审范围：`pc_host/app/serial_ingest.py`、`pc_host/tests/test_serial_ingest.py`、`pc_host/samples/t56_replay.jsonl`、`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md`、T16 回放证据与 T14 校验器接口
- 结论：**needs_revision（不通过）** — 离线回放主路径与 4 项 t57 findings 的修复均已验证；但发现 1 个 medium 回归：pyserial 缺失时 CLI 不会按报告所述 `exit 2`，而是把 `RuntimeError` 当作断线无限退避重连。

## 1. 预检与范围

| 检查项 | 结果 |
| --- | --- |
| 任务板 | `t60` 为 `t59` 的独立复审；`t59` 已完成，未重新实现 |
| 被审文件 | `pc_host/app/serial_ingest.py` 20,911 B / 507 物理行 / SHA-256 `5384E402536D42D79DD28F3BC7DF6A95158D19CDFAE2BFF032472C4B8C44A7EA` |
| 测试文件 | `pc_host/tests/test_serial_ingest.py` 12,690 B / 286 行（PowerShell `Get-Content` 口径）/ SHA-256 `BB09C356B3D0BEC25865A0ECA609AEE41C708B403707A194F5B40F8D1A10C3D9` |
| 回放产物 | `pc_host/samples/t56_replay.jsonl` 2,565 B / 1 行 / SHA-256 `6F79273C5B94E6CBFE1EE95032D667E1D36A48F0B9C4F17203125B8761B73B57` |
| 协议契约 | T14 `pc_host/protocol/schema.json` 6,874 B，mtime 2026-12-01 17:11:59，未被 t59 改动；`MAX_FRAME_BYTES=16384` |
| 证据边界 | 仅离线 fake transport + 文件回放；未接真实串口、相机、MQTT；不把未验证项写成 PASS |
| 写入边界 | 本次仅新增本报告；未改 `pc_host/**`、`k230/**`、`tests/**`；未 commit |

## 2. 实际验证命令与结果

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `C:\Espressif\tools\python\python.exe -m unittest discover -s pc_host\tests -v` | 0 | `Ran 30 tests in 0.205s ... OK`（`test_serial_ingest` 17 + T50 mock UI 13） |
| `... -m py_compile pc_host\app\serial_ingest.py` | 0 | 无输出 |
| `... -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_t13_upload.log --headless --out <temp>\t60_t13.jsonl` | 0 | `valid=1 invalid=15 bytes_read=1990`；1 条 no_detection 记录；输出 2,565 B |
| `... --replay k230\docs\evidence\t16\board_smoke.log --headless --out <temp>\t60_smoke.jsonl` | 0 | `valid=1 invalid=6 bytes_read=1336`；1 条 ok 记录；class=crack、score=0.5、trigger_id=3 |
| `... --replay ...\board_smoke.log --out <temp>\t60_ui.jsonl --smoke-ui --smoke-ms 300` | 0 | Tkinter 窗口构建后自动关闭；REPLAY ONLY 横幅 |
| `git diff --check` | 0 | 仅有仓库已有 CRLF 警告，无空白错误 |
| 独立 F-01 探针（factory 连续 2 次 `RuntimeError("pyserial 未安装")` 后返回一帧） | — | `disconnects=2 reconnects=1 sleeps=[0.5,1.0] valid=1` → `RuntimeError` 被当作可恢复断线，而非致命配置错误 |
| 独立 F-01 探针（设置 `si._pyserial=None` 后执行 `main(["--port","COM1","--headless"])`，2 s 超时） | — | 进程未退出；stderr 连续 `DISCONNECT construct RuntimeError: pyserial 未安装…` + `RECONNECT_WAIT 0.5/1.0/2.0s` |
| 独立 F-02 探针（20 B 半帧 + `PermissionError` + 新完整帧） | — | `partial_dropped=1 partial_bytes_dropped=20 valid=1 invalid=0`；仅 1 条 no_detection 落盘 |
| 独立 F-03 探针（精确 20,480 B 合法 JSON 经 `run_ingest`） | — | `valid=0 invalid=1 V017_STREAM_LINE_INVALID`；输出文件 0 B |

## 3. 验收矩阵

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| T55 13 个新测试 + 既有 13 个测试共 26 全过 | **PASS** | 实际 30 tests OK（17 serial_ingest + 13 mock UI）；没有跳过 |
| `py_compile`、回放 CLI、`--smoke-ui` 退出码 0 | **PASS** | 四条命令均 exit 0；回放统计见 §2 |
| 分帧 / 超长丢弃 / 流尾 flush / 断线重连逻辑抽查 | **PASS（离线）** | `FrameSplitter` 半行、粘包、`\r`、>64 KB 丢弃、`flush`；断线退避 0.5/1/2/5；F-01/F-02 探针 |
| 非法行不写 JSONL、不因单次断线退出 | **PASS** | 非法 JSON 只计 invalid + 可选 invalid-log；T16 日志 15/6 行均逐行拒绝；断线用例重连后继续 |
| T16 两份日志 valid/invalid 与报告一致 | **PASS** | 1/15（1990 B）、1/6（1336 B），与报告 §4 一致 |
| 非法行均为逐行拒绝而非崩溃 | **PASS** | 30 tests；bad line 后仍处理后续合法帧 |
| 未修改 `k230/**`、`pc_host/protocol/schema.json` | **PASS（带范围观察）** | schema mtime 2026-12-01；T59 窗口内无 k230 写入；详见 §5 |
| 未声称真实串口/相机/MQTT 已通过 | **PASS** | 报告 §7、README 明确 OFFLINE/REPLAY ONLY，真实串口/断线重插未验证 |

## 4. Findings

### F-01（medium，阻塞）pyserial 缺失时 CLI 无限重连，未按报告 `exit 2`

- 文件/行：
  - `pc_host/app/serial_ingest.py:257-258`：`RealSerialTransport.__init__` 在 `_pyserial is None` 时抛 `RuntimeError("pyserial 未安装…")`。
  - `pc_host/app/serial_ingest.py:314-323`：`run_ingest` 把 `RuntimeError` 纳入 `DISCONNECT_ERRORS`，构造失败后计 disconnect、丢弃半帧、`sleep` 0.5/1/2/5 s 并 `continue`。
  - `pc_host/app/serial_ingest.py:492-494`：`main` 的 `except RuntimeError` 因此**永远接不到**这个错误。
- 证据：独立探针让 factory 连续 2 次抛 `RuntimeError("pyserial 未安装")`，结果 `disconnects=2 reconnects=1 sleeps=[0.5,1.0] valid=1`；说明该异常被当作可恢复断线。进一步设置 `si._pyserial=None` 后直接执行 `main(["--port","COM1","--headless"])`，2 s 超时仍未退出，stderr 连续输出 `DISCONNECT construct RuntimeError: pyserial 未安装…` 与 `RECONNECT_WAIT 0.5/1.0/2.0s`。`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md:47` 却写明“未安装时构造抛 RuntimeError，CLI 以 exit 2 给出明确提示”，与实现不符。当前环境 pyserial 已安装，`--port COM99` 也会在端口不存在时持续 `RECONNECT_WAIT`，不会主动退出。
- 影响：用户在没有 pyserial 或端口配置错误时看到无限重连/刷屏，而不是明确的配置错误；CI 或无人值守调用可能挂住。真实串口本身仍未验证，但错误处理分支属于 t59 修改范围，且报告作了错误承诺。
- 修复要求：把“依赖缺失/配置错误”与“可恢复断线”分开；例如从 `DISCONNECT_ERRORS` 移除 `RuntimeError`，或定义独立的 `DependencyError`/`ConfigError` 并在 `run_ingest` 中不捕获、由 `main` 返回 2。补一条测试：`_pyserial=None` 或 factory 抛 `RuntimeError` 时 CLI 在有限时间内返回 2，不调用 `sleep`/不进入重连循环；同时保留真实断线（`ClearCommError`/`PermissionError`/`OSError`）的退避用例。

### F-02（low，不阻塞）F-03 回归测试不是 20 KiB，且绕过 `run_ingest`

- 文件/行：`pc_host/tests/test_serial_ingest.py:268-280`。
- 证据：`padded = OK_FRAME + b" " * (si.MAX_FRAME_BYTES + 100)` 实际长度为 **17,471 B**（17.1 KiB），不是测试名/报告所称的 20 KiB；且直接调用 `processor.process(padded)`，没有经过 `FrameSplitter.feed` + `run_ingest` 的完整接入路径。
- 影响：行为本身正确——本次独立探针用精确 20,480 B 合法 JSON 走 `run_ingest`，得到 `V017_STREAM_LINE_INVALID`、`valid=0`、输出 0 B；因此不是功能缺陷。但测试证据不足以支撑“20 KiB 经接入层被拒绝”的报告措辞。
- 修复要求：新增一个精确 20,480 B（或 ≥20 KiB）的合法 JSON 用例，经 `run_ingest`/`replay_file` 喂入，断言 `invalid=1`、`invalid_reasons={"V017_STREAM_LINE_INVALID":1}`、输出文件为空；保留现有直接 `process` 用例作为单元层覆盖。

### F-03（low，不阻塞）验证命令会污染回放产物

- 文件/行：`docs/pc/reports/2026-12-02_T56_serial_ingest_replay.md:94`。
- 证据：该行命令 `... --replay ...board_smoke.log --headless` 未带 `--out`，会使用默认 `pc_host/samples/t56_replay.jsonl`（追加写），把当前 1 条 no_detection 记录变成 2 条；报告 §4 又声明该样本为 1 条 / 2,565 B。
- 影响：当前样本内容正确（独立解析为 1 条 no_detection、trigger_id=1、message_id `k230-lp4-01:20250101_083735_450610:1`，与报告一致）；只是文档命令不可重复执行而不改变 verify 产物。
- 修复要求：命令补 `--out <temp>`，或明确“执行前清空/执行后需恢复样本”；不要用默认输出路径做验证。

## 5. 范围观察（不作为单独否决理由）

- **S-01 changedPaths 与实际改动不一致**：`t59` 报告/登记只列 `pc_host/app/serial_ingest.py` 和报告，但实际还改了 `pc_host/tests/test_serial_ingest.py`（+4 用例，12,690 B，SHA-256 `BB09…C3D9`）与 `pc_host/samples/t56_replay.jsonl`（verify 产物，2,565 B，SHA-256 `6F7927…3B57`）。两者都是完成验收 1–3 所需的测试/证据，不是越权改源码；建议以 append-only 方式补充登记，而不是回写原结论。
- **S-02 k230/schema 边界**：`pc_host/protocol/schema.json` mtime 2026-12-01 17:11:59，未在 t59 窗口变化；`k230/kpu_pipeline/{serial_upload.py,t13_pipeline.py}` mtime 11:04–11:05，属于 T54 修复窗口，早于 t59 的 11:13–11:14。另有 `k230/kpu_pipeline/protocol_v1.py` mtime 11:17:49，晚于 t59 完成时间，不能归因于 t59，建议由 t61 复审覆盖；本报告不把它计入 t59。
- **S-03 测试数量口径**：报告写“t55 13 + t59 4”，实际 `test_serial_ingest.py` 为 17 个用例（13 原有 + 4 新增），加 T50 mock UI 13 共 30；与命令输出的 `Ran 30 tests` 一致，只是分组表述略含混。

## 6. 未验证与边界

- 真实 USB CDC 串口收发、真实断线重插/端口重枚举、连续流吞吐与背压、MQTT、存储/图表仍未验证；不得写 PASS 或 VERIFIED。
- `--smoke-ui` 仅在当前桌面环境构建并自动关闭；不代表真实交互或图像/bbox 叠加已验收。
- 本次只做静态 + 离线复核；未修改任何实现文件，未 commit。

## 7. 结论

t57 的 F-01（factory 退避）、F-02（断线半帧清理）、F-03（超长帧拒绝）在行为和测试上均有实证；T16 两份日志回放与报告一致；离线主路径可接受。但 t59 为修复 factory 异常而把 `RuntimeError` 并入 `DISCONNECT_ERRORS`，导致 pyserial 缺失时 CLI 无限重连，与报告 `exit 2` 的承诺冲突（F-01 medium）。因此本轮 **needs_revision**，修复 F-01 并补 F-02/F-03 的低成本证据后再复审；修好后可望通过，但仍只能是 OFFLINE/REPLAY ONLY，不得声称真实串口/相机/MQTT 已验证。