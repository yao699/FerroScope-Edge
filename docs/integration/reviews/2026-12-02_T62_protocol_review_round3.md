# T62 — T54/T61 协议修复独立复审（round 3）

- 任务：t62（kind=review），reviewed task t61，attempt 1 `05e6b6a3-b279-4464-a31c-a28929c81aaf`
- 日期：2026-12-02
- 复审对象：`k230/kpu_pipeline/protocol_v1.py`、`serial_upload.py`、`t13_pipeline.py`、`k230/kpu_pipeline/tests/test_t16_protocol.py`、`k230/kpu_pipeline/README.md`、T16/T61 报告
- 环境：`E:\Industrial monitoring\algorithm\.venv\Scripts\python.exe`（Python 3.12.13）
- 结论：**NEEDS_REVISION**。R-01、R-03 通过，R-02 的主要 tamper 用例通过，但 Uploader 的“二次校验”仍只依赖 `is_uploadable()`；该函数会归一化/放行部分原始类型非法的 capture 字段，导致篡改后的 schema 非法消息仍可被写出。另有一个 bool 回归测试缺失和范围登记偏差观察。
- 未修改任何代码；未 commit。

## 1. Preflight

- 任务板：t62 已 claim 并置 in_progress；reviewed task 为 t61（repair round 3），前序 t58 的 R-01 high / R-02 medium / R-03 low 是本轮核对基线。
- 现有成果：T54 已修 F-01~F-04；T61 报告称 R-01/R-02/R-03 已修，20 个离线测试 PASS。
- 复审边界：只读代码、测试、报告与证据；只写 `docs/integration/reviews/`；不改 `k230/`、`pc_host/`、`tests/`、协议文档，不 commit。
- 既有证据：`k230/docs/evidence/t16/board_t13_upload.log` 为真实板端历史日志；本轮未上板，不把离线结果写成硬件 PASS。

## 2. 实际执行的验证命令

| 命令 | 退出码 | 关键输出 |
|---|---|---|
| `algorithm\.venv\Scripts\python.exe -m unittest k230.kpu_pipeline.tests.test_t16_protocol -v` | 0 | `Ran 20 tests in 0.027s` / `OK` |
| `algorithm\.venv\Scripts\python.exe -m py_compile k230/kpu_pipeline/protocol_v1.py k230/kpu_pipeline/serial_upload.py k230/kpu_pipeline/t13_pipeline.py k230/kpu_pipeline/host/validate_t16_log.py` | 0 | `PYCOMPILE_EXIT=0` |
| `algorithm\.venv\Scripts\python.exe k230/kpu_pipeline/host/validate_t16_log.py --file k230/docs/evidence/t16/board_t13_upload.log` | 0 | `frames_ok=1`, `frames_invalid=0`, `T16_LOG_OK` |
| `algorithm\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p "test_k230_detection_protocol.py" -v` | 0 | `Ran 40 tests` / `OK`（T14 校验器回归） |

独立探针（未改仓库文件，stdin 脚本）结果：

- F-01 短写：`sent=True attempts=2 newlines=1 valid=1 invalid=0`；最终流恰好 `to_line(msg)+"\n"`。
- R-01：5 个缺字段（`trigger_timestamp`、`image_sha256`、`image_bytes`、`timings_ms.trigger_to_capture`、`roi`）全部 `status=error`、`capture.trigger_id=None`、`validate_message(strict=True).ok=True`、`is_uploadable=False`。
- R-02 已覆盖项：`image_bytes=0/-1` 与 `"2025-13-40T08:11:48+00:00"` 均 `is_uploadable=False`、schema 失败（V003/V007）、`Uploader` 不调用 transport。
- F-03 长 ID：`device_id=64` + `run_id=48` 时 trigger 1/2 的 `message_id` 长度 51、分别以 `:1`/`:2` 结尾、互不相等、schema 合法。

## 3. R-01（error 清空 trigger_id + schema 合法）— PASS

代码 `protocol_v1.py:324-331` 在 `status=="error"` 分支同时置空 `trigger_id`、`trigger_timestamp`、`capture_latency_ms`、`image_sha256`、`image_bytes`，与 V013 一致。测试 `test_t16_protocol.py:169-190` 的 `_assert_missing_capture_field` 确实调用了 `validate_message(msg, strict=True)` 并断言 `.ok`，不是只测 `is_uploadable`；5 个字段均通过独立探针确认。

## 4. R-02（image_bytes / timestamp 严格校验）— 主要用例 PASS，Uploader 二次校验仍有缺口

### 4.1 已通过的严格化

- `_positive_int_or_none()`（`protocol_v1.py:45-49`）拒绝 bool、非 int、0；`_capture_problem()`（`:226-246`）直接检查原始 `image_bytes` 为 `int`、非 bool、`>=1`。
- `_canonical_timestamp()`（`:83-157`）按年月日/闰年/时分秒/偏移/小数严格解析；`2025-13-40`、`2024-02-30`、`2025-02-29`、`not-a-timestamp` 均被拒绝。
- 测试 `test_t16_protocol.py:216-239` 对 0、-1、非法日期断言 `is_uploadable=False`、`validate_message` 失败且 code 正确、`Uploader` 不调用 transport。

### 4.2 仍未闭合：`is_uploadable()` 归一化原始值，Uploader 会写出 schema 非法消息

`Uploader.send()`（`serial_upload.py:79-87`）唯一的准入检查是 `protocol_v1.is_uploadable(message)`。`is_uploadable()`（`protocol_v1.py:414-430`）虽然不再归一化 `image_bytes`，但仍然：

- `trigger_id = _int_or_none(capture.get("trigger_id"))`（`:422`）把字符串 `"1"` 归一化为 1；
- `ts = _canonical_timestamp(...)`（`:425`）把无时区的 `"2025-01-01 08:11:48"` 规范化为 `+00:00`；
- `latency = _finite_or_none(...)`（`:428`）把字符串 `"10"` 归一化为 10；
- `sha = _sha_or_none(...)`（`:426`）把大写 SHA 转成小写后放行。

这些归一化值让 `is_uploadable=True`，但原始 `message` 仍不符合 `pc_host/protocol/schema.json`；`Uploader` 不调用 `validate_message`，于是把非法行写出。独立探针（在 `build_v1` 成功后直接篡改 `capture` 字段）：

| 篡改 | is_uploadable | validate_message(strict) | Uploader |
|---|---|---|---|
| `trigger_timestamp="2025-01-01 08:11:48"`（无时区） | True | False, `V007_TIMESTAMP_INVALID` | **sent=True, calls=1** |
| `trigger_id="1"`（字符串） | True | False, `V015_TRIGGER_ID_INVALID` + `V003_FIELD_MISSING` | **sent=True, calls=1** |
| `capture_latency_ms="10"`（字符串） | True | False, `V003_FIELD_MISSING` | **sent=True, calls=1** |
| `image_sha256="A"*64`（大写） | True | False, `V014_IMAGE_HASH_INVALID` | **sent=True, calls=1** |

这正是 T54 F-02/T61 R-02 要防的“篡改后仍发送”类别，只是换成了 timestamp/id/latency/sha 的类型与格式变体。正常路径 `build_v1` 会生成合法值，因此这不是当前板端正常采集的必现故障；但 Uploader 的“二次校验”承诺未成立，属于防御性校验缺口。

## 5. R-03（文档语义统一）— PASS

- `k230/kpu_pipeline/README.md:188-190` 明确 T54 当前语义为“触发→快照完成”，旧 T16 10 ms 为“触发→采集阶段结束（含转换/停止）”，并写明两者不可直接比较。
- `k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md:55-60` 给出同样的 T54 语义修正，并说明旧 10 ms 数值是旧语义。
- `t13_pipeline.py:169-178` 在 `sensor.snapshot()` 返回后立即取 `t_snap_done`，再写 `trigger_to_capture`，与文档一致；未发现旧表达式残留。
- `test_t16_protocol.py:269-279` 用源码顺序断言 snapshot < t_snap_done < latency 且旧表达式不存在，属于有效回归而非空断言。

## 6. 测试覆盖检查

- R-01：5/5 缺字段均有 schema 合法断言；覆盖充分。
- R-02：0、-1、非法日期有回归；**bool `image_bytes` 没有测试**。代码行为正确（独立探针 `True` → `is_uploadable=False`、schema V003、transport 0 次），但 captain 明确要求的 bool 用例未被测试固定。
- Uploader 二次校验：只有 `image_sha256=None` 的篡改用例（`test_t16_protocol.py:241-250`）；没有 timestamp/id/latency/sha 类型篡改用例，故 4.2 的缺口不会被现有测试发现。
- F-03 长 ID、F-04 snapshot 取值点均有回归；覆盖充分。

## 7. 范围与变更登记观察

- T61 报告 §7 列出的实际文件：`protocol_v1.py`、`tests/test_t16_protocol.py`、`README.md`、`k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md`、T61 报告。
- 任务 changedPaths 只登记了 `k230/kpu_pipeline/protocol_v1.py` 与 `k230/kpu_pipeline/README.md`；测试与两份报告未登记。Captain 已说明这是质量门 `/**` 匹配缺陷的同类问题，本轮作为观察记录，不因此直接判代码失败。
- 文件时间与范围：`protocol_v1.py` 11:18:03、`test_t16_protocol.py` 11:18:11、`README.md` 11:18:35、T16 报告 11:20:47、T61 报告 11:20:16；`pc_host/protocol/schema.json` 仍为 2026-12-01 17:11:59，`docs/integration/protocol.md` 仍为 2026-12-01 17:14:54，未发现 T61 改写 `pc_host/**` 或协议文档。
- 仓库 HEAD 仍为 `4cda1ef`；T61 相关文件均为未跟踪（`k230/kpu_pipeline/`、`k230/docs/` 整体 `??`），无 commit。

## 8. Findings

### F-01（medium，阻塞）— Uploader 二次校验仍可被归一化绕过

- 文件/行：`k230/kpu_pipeline/serial_upload.py:79-87`；`k230/kpu_pipeline/protocol_v1.py:414-430`（`:422`、`:425-428`）。
- 问题：`is_uploadable()` 对 `trigger_id`、`trigger_timestamp`、`capture_latency_ms`、`image_sha256` 做归一化后返回 True，`Uploader` 又只信这个布尔值，导致无时区 timestamp、字符串 trigger_id、字符串 latency、大写 SHA 等 schema 非法消息实际写出（见 4.2 表）。
- 影响：篡改/上游异常消息可能以“已发送”状态进入主机，违反 T54/T61 的“Uploader 二次校验”承诺。
- 修复要求：在 `is_uploadable()` 中对**原始 capture 值**做线格式检查（`trigger_id` 为 int 且非 bool；timestamp 必须含显式 `Z`/`±HH:MM` 且通过严格解析；latency 为 int/float 且非 bool；sha 为 64 位小写 hex；roi 为 int 列表），或让 Uploader 调用 schema 校验（板端不具备 `pc_host` 时可复制最小校验）；新增上述四类 tamper 回归，断言 `is_uploadable=False`、schema 失败、`transport.calls=0`。

### F-02（low，测试缺口）— bool `image_bytes` 无回归

- 文件/行：`k230/kpu_pipeline/tests/test_t16_protocol.py:216-239`。
- 问题：代码已拒绝 bool（`_positive_int_or_none`/`_capture_problem`），但测试只覆盖 0、-1、非法日期；captain 要求的 bool tamper 没有固定。
- 修复要求：增加 `test_bool_image_bytes_tamper_is_not_sent`，断言 `is_uploadable=False`、schema V003、`transport.calls=0`。

### F-03（low，范围登记观察，不因它判失败）

- 文件/行：任务 changedPaths 与 T61 报告 §7。
- 问题：`tests/test_t16_protocol.py`、`k230/docs/reports/2026-12-01_T16_k230_v1_serial_upload.md`、T61 报告实际修改但未登记 changedPaths。
- 影响：审计追溯不完整；代码改动本身在 `k230/kpu_pipeline`、`k230/docs` 范围内，T61 报告 §7 也列出了实际文件。
- 要求：后续任务把测试/报告加入 changedPaths，或由 Captain 在任务板补记；本轮不据此判代码失败。

## 9. 结论

- R-01：PASS；R-02：主要用例 PASS，但 Uploader 二次校验仍有 F-01 缺口；R-03：PASS；F-01 短写 PASS；F-03 长 ID PASS；F-04 取值点 PASS。
- 由于 F-01 是 T54/T61 明确要求的“篡改后不发送”防线，仍可复现 schema 非法行被写出，**本轮 verdict=needs_revision**，t61 不应标记完成/VERIFIED。
- 未改代码、未 commit；未上板，不声称 UART/真实光电触发 PASS。