# T55 — PC 上位机 k230.detection.v1 串口接入与回放（OFFLINE / REPLAY ONLY）

- 日期：2026-12-02
- 负责人：pc_agent
- 任务：`t55`（implementation，attempt `4dd998c2-8b13-47b0-8439-86e7c130f5e8`）；`t59`（repair round 2，attempt `21bdb4cb-9260-4698-8eb5-f76b36889e09`）
- 状态：**离线交付完成，待独立 Review/Verification**。**未接真实串口/相机，未做实时检测**；未 commit。

## 1. Preflight

| 检查项 | 结果 |
| --- | --- |
| 任务板 | `t55` 依赖 t14（协议）、t16（真实 K230 v1 帧）均已完成；无其他进行中任务占用 `pc_host/` |
| 现有成果 | T14 已交 `pc_host/protocol/{schema.json,k230_detection.py}`；T50 已有 `pc_host/app/mock_ui.py`、`mock_data.py`；`pc_host/tests/` 13 个 mock UI 用例 |
| 真实证据 | `k230/docs/evidence/t16/board_t13_upload.log`（1,990 B，含 1 条 v1 `no_detection` 帧 + 15 行板端打印）、`board_smoke.log`（1,336 B，含 1 条 v1 `ok` 帧 + 6 行打印）；两份日志均为 **文本 + JSON 行混合**，必须容忍非 JSON 行 |
| 环境 | Python 3.11.15，无 pytest、**无 pyserial**（真实串口路径无法实测）→ 用标准库 unittest + fake transport；Tkinter 8.6 可用（T50 已验证） |
| 复用判断 | 校验直接复用 T14 `validate_json`（不重写规则）；UI 复用 T50 的 Tkinter/ttk 模式，但**新建回放入口**而非改 mock UI 数据源，避免把 MOCK 数据与真实帧混淆 |
| 范围 | 只写 `pc_host/`、`tests/` 未用（用例放 `pc_host/tests/`，与 T50 一致）、`docs/pc/`；未改 `k230/**`、未改 `schema.json` |

## 2. 交付物

| 文件 | 大小 | 说明 |
| --- | --- | --- |
| `pc_host/app/serial_ingest.py` | 21,397 B / 504 行；SHA-256 `8752B340…D2E9` | 分帧、校验、JSONL、fake/真实 transport、退避重连、依赖错误快失败、headless/UI、CLI（t63 修复后） |
| `pc_host/tests/test_serial_ingest.py` | 12,690 B / 286 行 / 17 用例 | 见 §5 |
| `pc_host/tests/data/t16_frame_ok.jsonl` | 988 B | 从 T16 `board_smoke.log` 抽取的真实 v1 ok 帧（逐字节保留） |
| `pc_host/tests/data/t16_frame_no_detection.jsonl` | 1,183 B | 从 T16 `board_t13_upload.log` 抽取的真实 v1 no_detection 帧 |
| `pc_host/samples/t56_replay.jsonl` | 2,565 B | 回放 `board_t13_upload.log` 产出的 JSONL（1 条合法记录，含 raw） |
| `pc_host/README.md` | 5,377 B | 新增“串口接入与回放（OFFLINE/REPLAY ONLY）”章节 |
| 报告 | 本文件 | — |

## 3. 实现结构

```text
字节流 → FrameSplitter（按 \n 切行；半行留缓冲；\r 去除；>64 KB 残行/完整行丢弃计数；流尾 flush）
      → UTF-8 解码（errors=replace，绝不因坏字节崩溃）
      → process 前置帧级上限：len(raw) > MAX_FRAME_BYTES(16384) → V017_STREAM_LINE_INVALID，不写 JSONL
      → validate_json（T14：V000–V018）
      → 合法：JSONL 追加 {received_at, raw, message}（flush 后立即可读）
        非法：stats.invalid++ / invalid_reasons[code]++；可选 --invalid-log 写明细；继续下一行
```

- `run_ingest(transport_factory, processor, ...)`：读循环；`read()` 与 **`transport_factory()` 构造**
  抛 `ClearCommError` / `PermissionError` / `OSError` / `RuntimeError` 时统一计 `disconnects`、丢弃 splitter
  半帧（`partial_dropped` / `partial_bytes_dropped`）、按 0.5/1/2/5 s 退避 `sleep` 后重试（reconnects++）；
  连续空闲 3 次才正常退出。
- `FakeTransport`：按脚本返回字节块；元素为异常实例时在 `read()` 抛出 → 精确模拟 USB 断线。
- `RealSerialTransport`：pyserial 可选导入；未安装时构造抛 `RuntimeError`，CLI 以 exit 2 给出明确提示。
- UI：Tkinter `Treeview` 列 = received_at / status / class / score / trigger_id / trigger_timestamp /
  message_id；顶部红色横幅 `REPLAY ONLY — 回放日志，非实时采集，未接相机/串口`；`--smoke-ui` 自动关闭。
- headless：逐帧 `FRAME n valid=... status/class/score/trigger_id/timestamp` + `SUMMARY {json}`（含 `"mode": "OFFLINE/REPLAY"`）。

## 4. 回放实测（T16 真实证据）

| 日志 | 字节 | 合法帧 | 非法行 | 非法原因 | exit |
| --- | --- | --- | --- | --- | --- |
| `board_t13_upload.log` | 1,990 | 1（`no_detection`，trigger_id=1，message_id `k230-lp4-01:20250101_083735_450610:1`） | 15 | 全部 `V000_JSON_INVALID`（板端 print 行） | 0 |
| `board_smoke.log` | 1,336 | 1（`ok`，class=crack，score=0.5，trigger_id=3） | 6 | 全部 `V000_JSON_INVALID` | 0 |

说明：两份日志第一行含 UTF-8 BOM（`\ufefffind sensor …` / `\ufeffT16_BOARD_STATUS …`），属文本行，按设计计为
非法 JSON；若首行恰为 JSON 帧，`validate_json` 已容忍 BOM（T14 行为）。

回放输出为**追加写**（便于连续回放不覆盖已有记录）：同一日志重复回放会产生重复记录。本次验证前清空
`pc_host/samples/t56_replay.jsonl` 后重跑，最终为 1 条记录 / 2,565 B。

## 5. 测试覆盖（21 个用例：t55 14 + t59 4 + t63 3，全部通过）

| 场景 | 用例 |
| --- | --- |
| 合法 ok 帧 | `test_valid_ok_frame_written_with_raw_and_received_at`（校验 JSONL 的 raw/received_at/message；UI 行 class=crack、score=0.5、trigger_id=3） |
| 合法 no_detection | `test_valid_no_detection_frame` |
| 非法 JSON | `test_invalid_json_counted_and_continues`（计数 + V000 + 继续处理后续合法帧 + invalid-log） |
| 缺字段 | `test_missing_field_is_invalid`（V003） |
| 半行 | `test_half_line_across_chunks`（帧切成两半跨 chunk，流尾无换行 → flush 后仍合法） |
| 粘包 | `test_sticky_packets_in_one_chunk`（一个 chunk 两条帧 → 2 valid） |
| 断线重连 | `test_permission_error_reconnects_without_losing_frames`（断开前已写 1 条，重连后写第 2 条；sleep=[0.5]）、`test_clearcomm_error_reconnects`、`test_two_disconnects_use_backoff_sequence`（sleep=[0.5,1.0]，reconnects=2） |
| 超长残行 | `test_oversize_partial_line_dropped`（>max_buffer 丢弃并计数） |
| 超长完整行 | `test_oversize_complete_line_dropped_by_splitter`（完整行 >max_buffer 同样丢弃计数） |
| factory 构造失败 | `test_factory_failures_use_same_backoff_and_recover`（连续 2 次构造抛错 → disconnects=2、sleep=[0.5,1.0]、随后 valid=1） |
| 断线半帧 | `test_partial_frame_dropped_on_disconnect_and_counted`（半帧+断线+新完整帧 → 新帧 valid=1、半帧 partial_dropped=1/20 B、invalid=0） |
| 超长合法 JSON（单元层） | `test_oversize_valid_json_line_rejected_without_write`（直接 `FrameProcessor.process` 层；17,471 B 合法 JSON → V017、不写 JSONL） |
| 精确 20,480 B 经 run_ingest | `test_exact_20480_byte_valid_json_via_run_ingest`（payload 恰 20,480 B，经 `run_ingest` → invalid=1、V017、输出为空） |
| 精确 20,480 B 经 replay_file | `test_exact_20480_byte_valid_json_via_replay_file`（同上经 `replay_file` 真实文件路径） |
| 依赖缺失不重连 | `test_factory_dependency_error_propagates_without_backoff`（`DependencyError` 上抛、sleep=[]）、`test_missing_pyserial_exits_2_quickly_without_retry`（mock `RealSerialTransport` → `main` exit 2、elapsed<2 s） |
| 混合日志回放 | `test_replay_mixed_text_log`（1 valid + 2 invalid） |
| headless CLI | `test_cli_headless_replay`（exit 0，输出含 `"mode": "OFFLINE/REPLAY"`）、`test_cli_requires_source`（exit 2） |

断线语义说明：断线发生的瞬间，该 `read()` 尚未返回的字节无法保留（硬件层已丢），因此“不丢记录”指的是
**已成功写入 JSONL 的帧不回滚**、重连后继续接收；测试用“断开前 1 帧已落盘 + 重连后 1 帧落盘”证明。

## 6. 验证命令（本次实跑）

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `python -m unittest discover -s pc_host\tests -v` | 0 | `Ran 34 tests … OK`（serial_ingest 21 + T50 mock UI 13） |
| `python -m py_compile pc_host\app\serial_ingest.py` | 0 | 无输出（t63 修复后） |
| `python -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_t13_upload.log --headless --out $env:TEMP\t63_replay.jsonl` | 0 | SUMMARY `{"valid": 1, "invalid": 15, "reconnects": 0, "disconnects": 0, "bytes_read": 1990, "oversize_dropped": 0, "partial_dropped": 0, "partial_bytes_dropped": 0, "mode": "OFFLINE/REPLAY"}`；临时输出 1 条记录 / 2,565 B（样本文件保持 2,565 B 未被改写） |
| `python -c "…si._pyserial=None; main(['--port','COM1','--headless',…])"` | 2 | 依赖错误立即失败：stderr `ERROR 依赖/配置错误（不重试）: pyserial 未安装…`，elapsed 464 ms，无 0.5/1/2/5 退避 |
| `python -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_smoke.log --headless` | 0 | SUMMARY `{"valid": 1, "invalid": 6, …}`；FRAME 行 class=crack score=0.5 trigger_id=3 |
| `python -m pc_host.app.serial_ingest --replay …board_smoke.log --smoke-ui --smoke-ms 700` | 0 | Tkinter 窗口构建后自动关闭（REPLAY ONLY 横幅） |
| `python -m unittest discover -s tests\unit` | 0 | T14 协议 40 用例仍通过（未回归） |

环境：`C:\Espressif\tools\python\python.exe`（3.11.15），`PYTHONIOENCODING=utf-8`。

## 7. 明确未做 / 未验证

1. **真实串口未验证**：环境现检测到 pyserial 3.5，但 DSH 会话内无真实 USB CDC 设备联调；`--port COMn` 的成功收发路径只有代码与 fake transport 覆盖，真实链路留给 T20（需在设备上确认端口、波特率与握手）。
   另：`--port COM1`（不存在的端口）时 pyserial 抛 `SerialException`（OSError），按“可恢复断线”语义进入 0.5/1/2/5 s 无限退避、CLI 不退出——这是等待设备接入的设计行为，但 CLI 侧缺少最大重试/超时参数，T20 接入时需补。（依赖缺失 `DependencyError` 与此不同：立即 exit 2，见 §6。）
2. **真实断线重插未验证**：重连仅由 fake transport 注入 `PermissionError`/`ClearCommError`/`OSError` 模拟；
   真实 USB 拔出、驱动重枚举、端口号变化（COM16→COMx）未测。
3. **实时性与吞吐未测**：无连续流 FPS、无背压/丢帧策略；T13 单次触发冷启动约 1.86 s，不代表流式吞吐。
4. **MQTT 未接入**；存储层（SQLite/CSV）与图表/导出仍归 T20。
5. **UI 无真实图像/bbox 叠加**：仅表格回放；T50 的图片占位未与真实帧绑定（无图像文件传输）。
6. 协议 schema/校验器未改动；本任务不重定义协议。
7. 未 commit（按团队约定等 Review）。

## 9. t59 修复记录（t57 findings → 修复）

| finding | 修复 | 证据 |
| --- | --- | --- |
| factory 构造失败未走退避 | `run_ingest` 内 `transport_factory()` 包入 `except DISCONNECT_ERRORS`：计 disconnect、清半帧、0.5/1/2/5 s 退避、重试；新增 `test_factory_failures_use_same_backoff_and_recover` | 连续 2 次构造抛 `PermissionError` → disconnects=2、sleeps=[0.5,1.0]、随后 valid=1 |
| 断线半帧污染下一连接 | 新增 `FrameSplitter.discard_partial()`；断线路径调用 `_drop_partial` 累加 `partial_dropped`/`partial_bytes_dropped`；新增半帧用例 | 半帧 20 B → partial_dropped=1、partial_bytes_dropped=20；新完整帧 valid=1、invalid=0 |
| 超长合法行未拒绝 | `FrameProcessor.process` 前置 `len(raw) > MAX_FRAME_BYTES` → `V017_STREAM_LINE_INVALID`，不写 JSONL；`FrameSplitter.feed` 对完整行同样执行上限；新增 20 KiB 用例 | 20 KiB 合法 JSON → invalid=1、valid=0、输出文件为空 |
| 报告行数不符 | 按修复后实际值更新：20,911 B / **492 行** / SHA-256 `5384E402…A7EA` | `(Get-Content pc_host\app\serial_ingest.py).Count` = 492 |

## 10. t63 修复记录（t60 findings → 修复）

| finding | 修复 | 证据 |
| --- | --- | --- |
| F-01 medium：缺 pyserial 时 `RuntimeError` 被当断线无限重连 | 新增 `DependencyError(RuntimeError)`；`RealSerialTransport` 缺 pyserial 改抛 `DependencyError`；`DISCONNECT_ERRORS` 只保留 `TRANSPORT_ERRORS`（ClearCommError/PermissionError/OSError）；`main` 先捕获 `DependencyError` → stderr `ERROR 依赖/配置错误（不重试）` → exit 2，不 sleep | `test_factory_dependency_error_propagates_without_backoff`（sleep=[]）；`test_missing_pyserial_exits_2_quickly_without_retry`（exit 2、elapsed<2 s）；CLI 实测 `si._pyserial=None` + `--port COM1` → exit 2、464 ms（§6） |
| F-02 low：20 KiB 用例实际 17,471 B 且绕过 run_ingest | 新增精确 `OK_FRAME + b" " * (20_480 - len(OK_FRAME))` 两条用例，分别经 `run_ingest` 与 `replay_file`；保留 `process` 层原用例作单元覆盖 | 两条用例断言 `len(payload)==20_480`、valid=0、invalid=1、`V017_STREAM_LINE_INVALID`、输出为空 |
| F-03 low：smoke 回放命令缺 `--out`，污染 `pc_host/samples/` | 验证命令统一改用 `--out $env:TEMP\t63_replay.jsonl`；样本文件不再被验证命令改写 | 样本 `pc_host/samples/t56_replay.jsonl` 实测仍为 2,565 B；临时输出 2,565 B |

附带改动（同文件内）：`--port` 分支 `run_ingest` 包 `try/finally` 关闭 `processor`，避免异常/依赖错误路径泄漏文件句柄（Windows 临时目录清理实测暴露）。

## 8. 参考

- `docs/integration/protocol.md`、`pc_host/protocol/k230_detection.py`（T14）
- `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md`、`k230/docs/evidence/t16/`
- `docs/DECISIONS.md` D-006（K230 唯一视觉源）、D-007（触发元数据）
- `AGENTS.md` §2（Verification 不得把未执行写成通过）、§6（不伪造数据）