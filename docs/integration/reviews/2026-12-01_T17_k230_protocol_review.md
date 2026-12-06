# T17 K230 接口与协议同行评审（质量门 2）

- 任务：t17 [T17] K230 接口与协议同行评审（质量门 2）
- 评审对象：T14 的 `k230.detection.v1` 协议/校验器 + T16 的 K230 端 v1 构造与 USB CDC/UART 上传
- 评审人：algorithm_agent，attempt `0a19c64e-d57d-4afa-a99a-7fc71f69219e`
- 日期：2026-12-01
- 结论：**needs_revision（不通过）**
- 范围说明：P4 不参与视觉协议；本次只做静态/离线复核，不把 UART、真实光电触发或板端连续运行写成 PASS。

## 1. 输入与核对范围

已阅读并交叉核对：

| 对象 | 内容 |
| --- | --- |
| `k230/kpu_pipeline/protocol_v1.py` | T13 flat → v1 构造、状态/错误映射、`message_id`、`is_uploadable`、`to_line` |
| `k230/kpu_pipeline/serial_upload.py` | `StdoutTransport`、`UartTransport`、`Uploader.send` 重试 |
| `k230/kpu_pipeline/t13_pipeline.py` | 触发、采集、时间戳与 `capture_latency_ms` 写入 |
| `k230/kpu_pipeline/host/validate_t16_log.py` | 串口日志逐行校验与退出码 |
| `k230/kpu_pipeline/tests/test_t16_protocol.py` | 7 个 T16 离线用例 |
| `pc_host/protocol/k230_detection.py` | 独立校验器、`adapt_t13`、CLI |
| `pc_host/protocol/schema.json` | JSON Schema 2020-12 约束 |
| `docs/integration/protocol.md` | 字段语义、四态、时间约定、变更策略 |
| `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md` | T16 实现声明与验收表 |
| `k230/docs/evidence/t16/*` | 板端日志、v1 JSON、ROI JPEG、校验报告 |

重点核对：K230 产出的 v1 是否与上位机 schema 一致；错误/超时/无检测是否被正确分类；重试是否保证一行一帧；`message_id` 是否可作为无 ACK 场景的去重键；`capture`/`timing_ms` 的语义是否与协议文档一致。

## 2. 已通过的验证

以下命令均实际执行，结果如下（工作目录 `E:\Industrial monitoring`，Python 为 `algorithm\.venv\Scripts\python.exe`）：

```text
python -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v
→ Ran 7 tests in 0.002s, OK, exit 0

python -m unittest discover -s tests/unit -p "test_k230_detection_protocol.py" -v
→ Ran 40 tests in 0.030s, OK, exit 0

python k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_smoke.log
→ frames_ok=1 frames_invalid=0, 987 B, status=ok, exit 0

python k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_t13_upload.log
→ frames_ok=1 frames_invalid=0, 1182 B, status=no_detection, exit 0

python -m py_compile k230/kpu_pipeline/protocol_v1.py \
  k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py \
  k230/kpu_pipeline/host/validate_t16_log.py
→ exit 0
```

板端证据字段核对：

- `board_t13_v1.json`：`message_id=k230-lp4-01:20250101_083735_450610:1`，`capture_latency_ms=10.0`，`trigger_timestamp=2025-01-01T08:37:37+00:00`，`image_bytes=19463`，`image_sha256=175065…6ee`，`roi=[400,300]`，`clock_synced=false`，`result.status=no_detection`，`count=0`。
- 合成 `ok` 帧 987 B 与真实 `no_detection` 帧 1182 B 均通过 strict 校验；T16 的“合法路径 + timeout 不发送”主路径成立。
- T14 的 40 个用例覆盖字段缺失、时间格式、bbox 越界、status 约束、legacy 适配等，未发现校验器自身误判。

因此，**协议主路径（ok / no_detection / timeout）和上位机 strict 校验是成立的**；问题集中在异常路径与元数据一致性。

## 3. 发现

### F-01（high）短写重试会把半帧和完整帧拼成坏行，并返回 `sent=true`

- 位置：`k230/kpu_pipeline/serial_upload.py:94-105`（`Uploader.send` 循环）。
- 现象：`transport.write(payload)` 返回短写时，代码只记录 `errors.append("short write ...")`，下一轮仍写**完整** `payload`；串口流中已有半行前缀，再追加完整行 + `\n`，首行因此是“半帧 + 完整帧”的非法 JSON，主机侧 `validate_lines` 判为 invalid。
- 独立探针（首次写一半、第二次写完整）：

```text
report {'sent': True, 'reason': 'ok', 'attempts': 2, 'bytes': 2206}
stream bytes 3309, 首行 starts b'{"', 首行校验 False, 第二行空
```

- 影响：无 ACK 设计下，重试是唯一的可靠性手段；当前实现把短写（UART 驱动可能返回小于请求长度）变成“主机收不到任何有效帧，但 K230 认为发送成功”。T16 报告第 18/125 行和 README 第 164 行声称短写已被覆盖，实际 7 个 unittest 只验证了 `attempts` 与 `sent`，没有验证字节流中是否恰好一帧。
- 要求修复：二选一：
  1. 短写直接返回 `sent=false, reason="short_write"`，不重发完整帧，由上层重新触发/重建帧；或
  2. 记录已写字节偏移，重试只发送未写后缀，保证最终流中恰好一行。
  并新增“首次短写、第二次成功”的字节流完整性测试（校验 `validate_lines` 恰好 1 valid / 0 invalid）。
- 说明：当前真实证据走 USB CDC `stdout`，每次 `flush` 后返回完整长度，故未在板端复现；这是 UART/异常路径的潜在缺陷，不能按“短写已 PASS”验收。

### F-02（medium）`build_v1` 会构造 schema 不合法的“可上传”消息，Uploader 不再校验

- 位置：`k230/kpu_pipeline/protocol_v1.py:149-184`（`ok`/`no_detection` 分支允许 `trigger_timestamp`、`image_sha256`、`image_bytes`、`capture_latency_ms` 为 `None`）；`k230/kpu_pipeline/protocol_v1.py:271-278`（`is_uploadable` 只检查 status 与 `trigger_id`）；`k230/kpu_pipeline/serial_upload.py:80-87`（直接发送，无 schema 校验）。
- 独立探针（基于 `t13_run4.json`）：

```text
缺 trigger_timestamp     → status=ok, uploadable=True, valid=False, V007_TIMESTAMP_INVALID
缺 image_sha256          → status=ok, uploadable=True, valid=False, V014_IMAGE_HASH_INVALID
缺 image_bytes           → status=ok, uploadable=True, valid=False, V003_FIELD_MISSING
缺 timings.trigger_to_capture → status=ok, uploadable=True, valid=False, V003_FIELD_MISSING
Uploader 实际发送缺 image_sha256 的消息: sent=True, bytes=2144
```

- 影响：设备端声明“已上传”，主机端却因 strict 校验拒绝该帧；消费端若按 `sent=true` 统计会高估上传成功率。缺 `capture_latency_ms` 还会让协议必填字段为 null。
- 要求修复：`build_v1` 在返回 `ok`/`no_detection` 前校验 `trigger_timestamp`、`image_sha256`、`image_bytes`、`capture_latency_ms`（及 `trigger_id`）非空且格式合法；任一缺失/非法时降级为 `error`（带明确 `K230_*` 错误码）且 `is_uploadable=false`，或让 `Uploader.send` 调用上位机同源校验并拒绝发送。新增 4 个缺失字段的回归用例。

### F-03（medium）`message_id` 截断可丢失 `trigger_id`，导致去重键碰撞

- 位置：`k230/kpu_pipeline/protocol_v1.py:230-233`：先拼 `<device_id>:<run_id>:<trigger_id>`，再 `message_id[:80]`。
- 独立探针：`device_id` 取 64 个 `d`，`run_id` 取 48 个 `r`，`trigger_id=1` 与 `2` 得到完全相同的 80 字符 ID：

```text
long_message_id_len 80 same_for_trigger_1_2=True
id=dddddddd...dddd:rrrrrrrrrrrrrrr
```

- 影响：协议无 ACK，消费端必须按 `message_id` 去重；该碰撞会让两次不同触发被当成重复而丢弃。schema 允许 `device_id` 最长 64、`run_id` 最长 48，因此这是契约内输入，不是极端恶意值。
- 要求修复：对 `device_id`/`run_id` 做总长度预算（例如 `device_id[:24]` + `run_id[:24]` + trigger），或对超长组合追加 trigger 的稳定摘要，确保 `message_id` 唯一且保留 `trigger_id` 可辨识；新增长 ID 的碰撞回归测试。若保留截断，必须在 `docs/integration/protocol.md` 明确唯一性边界并修改消费端去重策略。

### F-04（low）`capture_latency_ms` 的测量点与协议文档“采集完成”不一致

- 位置：`k230/kpu_pipeline/t13_pipeline.py:169-187`；文档 `docs/integration/protocol.md:75`。
- 现象：`t_cap0` 在 `sensor.snapshot()` 之前取，`trigger_to_capture` 在 snapshot、RGB 转换、`sensor.stop()`、`MediaManager.deinit()` 之后才计算（第 186 行），因此该值至少包含采集开始到采集后清理的时间，不是“触发到采集完成（snapshot 完成）”的精确值；随后第 187 行原样写入 `capture_latency_ms`。
- 现有证据中 snapshot 仅 0–1 ms，数值差异小（10.0 ms），不影响 T16 主路径；但字段名和文档语义会让 T13/T37 的延迟对比产生口径歧义。
- 要求修复：明确二选一——(a) 在 `snapshot()` 返回后立即取时间并写入，语义改为“trigger→snapshot 完成”；或 (b) 保留当前测量点，但把字段/文档改为“trigger→采集阶段结束（含转换/停止）”并更新 T16 报告、T13 报告与 `docs/integration/protocol.md:75`。同时补一条时间语义测试或用例说明。

### 非阻塞观察（不作为 finding）

1. `pc_host/protocol/k230_detection.py:324-326` 的 `adapt_t13` 会把 `status=no_detection` 归一为 `error`；但该函数面向 T13 legacy（T13 只产 `ok/timeout/error`），T16 v1 不经过它。若未来用该函数桥接 v1 的 `no_detection`，需扩展映射；当前不构成本次 blocking。
2. `UartTransport` 代码存在，但 T16 明确未接线、未实测；本次不把 UART 写成 PASS。
3. `protocol_v1.build_v1` 对缺省 `roi`/`timing_ms` 使用 `[400,300]`/`0.0` 默认值；对 T13 正常路径无影响，但会掩盖上游缺字段。F-02 修复时建议一并收紧。
4. 真实光电触发仍未接线；`board_t13_v1.json` 的 `trigger_source=software`，不能作为硬件触发证据。

## 4. 验收矩阵

| 检查项 | 结论 | 证据/说明 |
| --- | --- | --- |
| v1 字段/类型与 schema 一致（正常 ok 帧） | PASS | 987 B 合成帧 strict 校验通过 |
| 真实板端 no_detection 帧 | PASS | 1182 B，`frames_ok=1/invalid=0`，`count=0` |
| timeout 不发送、错误码映射 | PASS（离线） | 7 个 T16 unittest；`timeout` → 不 uploadable |
| 上位机 strict 校验与 CLI | PASS | 40 个 T14 unittest，CLI exit 0/1 符合预期 |
| 短写/重试后字节流完整性 | **FAIL** | F-01：半帧+完整帧，`sent=true` 但主机无有效帧 |
| 异常元数据的可上传性 | **FAIL** | F-02：4 类字段缺失仍 `uploadable=true` 并实际发送 |
| `message_id` 唯一性/去重 | **FAIL** | F-03：长 device/run 下 trigger 1 与 2 碰撞 |
| `capture_latency_ms` 语义 | **FAIL（low）** | F-04：测量点晚于 snapshot，文档称“采集完成” |
| UART 物理链路 | UNVERIFIED | 未接线、未实测，T16 已声明 |
| 真实光电触发 | UNVERIFIED | 仍为 software 触发，T37 负责 |
| 可复现性 | PASS（有限） | 测试/编译可复现；T16 报告对短写覆盖的表述需修正 |

## 5. 结论

**verdict = needs_revision**。

主路径（ok / no_detection / timeout、schema 校验、真实 USB CDC 两帧）可以工作，T14/T16 的测试与证据足以支持“正常帧可上传”。但 T17 作为接口/协议质量门不能通过：

- F-01 是串口可靠性的实质缺陷：短写时重试破坏一帧一行，且 `sent=true` 掩盖失败；T16 报告“短写 PASS”的表述不成立。
- F-02 让设备端可能发送 schema 不合法的帧，违反“上传前保证契约”的基本要求。
- F-03 使无 ACK 设计依赖的去重键在契约内输入下不唯一，直接威胁触发事件不丢失。
- F-04 为低优先级语义修正，但应在 T37 延迟对比前统一。

修复后需重新运行：T16 7 个用例、T14 40 个用例、短写字节流探针、长 ID 碰撞探针、缺字段上传探针；并更新 `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md` 的“重发/短写”验收表述。UART 与真实光电触发仍由后续实机任务验证，本次不签署。

本次评审未修改 `k230/**`、`pc_host/**` 或协议文档，未 commit。