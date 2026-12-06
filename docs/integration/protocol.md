# K230 检测结果统一协议（k230.detection.v1）

- 版本：**v1**
- 状态：**T14 交付，待独立验证与端到端联调**；本文档不是 `VERIFIED`，未接入真实 MQTT 桥。
- 结构契约：`pc_host/protocol/schema.json`（JSON Schema 2020-12）
- 语义校验器：`pc_host/protocol/k230_detection.py`
- 证据与上游事实：`k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md`、`k230/docs/evidence/t13/`

## 1. 范围与边界

1. 本协议只覆盖 **K230 → Python 上位机 / 通信桥** 的**单次触发检测结果**。
2. **P4/C5 不产生视觉结果**（D-006：K230 为唯一视觉源）。C5 仅做 MQTT 转发，转发时必须原样保留
   `schema` 与全部字段，不得新增/改写视觉语义；P4/C5 不定义第二套检测字段。
3. 一次触发对应一条消息（D-007：触发一次、采集一张）。**不包含**视频流、FPS 统计、原始图片二进制；
   图片以 `image_sha256` + `image_bytes` 关联，文件落地由 T20 存储层负责。
4. 协议不承诺准确率；`result`/`detections` 只陈述设备端输出，精度结论只能在标注测试集上单独评测。

## 2. 传输与封装

| 项 | 约定 |
| --- | --- |
| 编码 | UTF-8，无 BOM（**输出禁止 BOM**；校验器读取时容忍 BOM，避免 Windows 编辑器误伤） |
| 串口/USB CDC | 每行一个完整 JSON 对象，`\n` 结尾；单行上限 **16384 字节**（`MAX_FRAME_BYTES`），超限判 `V017` |
| MQTT | 主题 `industrial/k230/<device_id>/detection`；QoS 1；`retain=false`；payload 为同一 JSON 对象 |
| 时间 | `capture.trigger_timestamp` 必须是 **带时区偏移的 RFC 3339**（如 `2026-12-01T15:30:00.123+08:00`）；板端未校时时置 `clock_synced=false` 并使用 `+00:00` 的**未同步本地时间**，消费端不得据此跨设备对齐 |
| 大小 | `message_id` ≤80 字符；`detections` ≤1000 条；`error.message` ≤200 字符 |

## 3. 顶层结构与字段

顶层 `required`：`schema`、`message_id`、`device`、`model`、`capture`、`timing_ms`、`result`、`detections`、`error`；
`additionalProperties=false`（未知字段判 `V018`，可用 `strict=False` 放宽）。

```json
{
  "schema": "k230.detection.v1",
  "message_id": "k230-lp4-01:1",
  "device":  { "device_id": "k230-lp4-01" },
  "model":   { "class_names": ["scratch", "dent", "crack", "stain"] },
  "capture": { "trigger_source": "gpio", "trigger_id": 7, "trigger_timestamp": "2026-12-01T15:30:00.123+08:00",
               "capture_latency_ms": 11.2, "image_sha256": "<64 hex>", "image_bytes": 26388, "roi": [400, 300] },
  "timing_ms": { "inference": 20, "total": 1856 },
  "result":  { "status": "ok", "count": 1, "max_score": 0.4126, "is_defect": true },
  "detections": [ { "class_id": 2, "label": "crack", "score": 0.4126, "bbox": [232, 156, 26, 26], "bbox_space": "roi" } ],
  "error": null
}
```

### 3.1 `device`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `device_id` | string `^[A-Za-z0-9._-]{1,64}$` | 是 | 设备唯一标识，如 `k230-lp4-01`；MQTT 主题使用同一值 |
| `board` | string ≤64 | 否 | 板卡型号，如 `01Studio CanMV-K230-LP4-V3.0` |
| `firmware` | string ≤64 | 否 | 固件/镜像版本，如 `CanMV v1.8-85` |
| `run_id` | string ≤64 | 否 | 设备端运行批次标识 |

### 3.2 `model`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `class_names` | string[]（≤32，唯一） | 是 | 类别顺序即 `class_id`；v1 为 `scratch/dent/crack/stain` |
| `name` | string ≤64 | 否 | 模型名，如 `yolo11n-k230-uint8` |
| `version` | string ≤64 | 否 | 训练/导出批次，如 `t08-v1` |
| `input_size` | `[h,w]` 整数 | 否 | 与 T13 `model_input` 同序；当前 320×320 无法区分，非方形模型必须在此显式确认并记录 |
| `quantization` | `uint8`/`int8`/`float32` | 否 | 端侧量化方式 |

### 3.3 `capture`（触发与图像元数据，D-007）

| 字段 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `trigger_source` | `gpio`/`software` | 是 | 真实光电触发用 `gpio`；台架/脚本= `software`（不是真实触发） |
| `trigger_id` | integer ≥1 或 null | 是 | 设备端自增；`timeout` 时为 null |
| `trigger_timestamp` | RFC 3339 或 null | 是 | 见 §2 时间约定 |
| `clock_synced` | boolean | 否 | 板端时钟是否已同步；缺省视为 false |
| `capture_latency_ms` | number `0..60000` 或 null | 是 | 触发到采集完成的延迟 |
| `conf_threshold` | number `0..1` | 否 | 本帧使用的置信度阈值（检测 `score` 必须 ≥ 阈值−1e-6） |
| `nms_iou` | number `0..1` | 否 | NMS IoU 阈值 |
| `image_sha256` | 64 位小写 hex 或 null | 是 | 采集图像哈希；`timeout` 时 null |
| `image_bytes` | integer ≥1 或 null | 是 | 图像字节数 |
| `image_path` | string ≤160 或 null | 否 | 设备端落盘路径（消费端不得依赖） |
| `roi` | `[w,h]` 整数 | 是 | 实际推理 ROI；`bbox_space=roi` 的越界判定依据 |

### 3.4 `timing_ms`

`inference`、`total` 必填；其余可选（`load/preprocess/postprocess/save/trigger_to_capture`）。
所有值必须为 ≥0 的有限数；`total` 是设备端整次触发链路耗时，**不是**推理 FPS。

### 3.5 `result`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | `ok`/`no_detection`/`timeout`/`error` | 是 | 见 §4 |
| `count` | integer `0..1000` | 是 | 必须等于 `len(detections)` |
| `max_score` | number `0..1` 或 null | 否 | 必须等于检测最高分（±1e-4）；无检测时为 null |
| `is_defect` | boolean | 是 | **严格等于** `status=="ok" and count>0` |

### 3.6 `detections[]`

| 字段 | 类型 | 必填 | 约束 |
| --- | --- | --- | --- |
| `class_id` | integer `0..31` | 是 | 必须落在 `class_names` 下标内（否则 `V009`） |
| `label` | string `^[a-z][a-z0-9_]{0,31}$` | 是 | 必须等于 `class_names[class_id]`（否则 `V010`） |
| `score` | number `0..1` | 是 | 有限数；≥ `conf_threshold`−1e-6（若给出阈值） |
| `bbox` | `[x,y,w,h]` number≥0 | 是 | **宽高必须 >0**；`bbox_space=roi` 时 `x+w ≤ roi_w+1`、`y+h ≤ roi_h+1` |
| `bbox_space` | `roi`/`model` | 否 | 缺省 `roi`；`model` 需同时给出 `model.input_size`，按该尺寸越界判定 |

### 3.7 `error`

`null` 或 `{code, message}`。`code` 取值见 §5。`status=ok/no_detection` 必须为 null；
`timeout` 必须为 `K230_TRIGGER_TIMEOUT`；`error` 必须为某个 `K230_*` 错误码。

## 4. 状态语义（必须同时满足）

| `status` | 条件 | 运行时字段 |
| --- | --- | --- |
| `ok` | `count ≥ 1`，`is_defect=true`，`error=null` | 触发/图像元数据齐全 |
| `no_detection` | `count=0`，`detections=[]`，`max_score=null`，`is_defect=false`，`error=null` | 图像已采集 |
| `timeout` | `count=0`，`error.code=K230_TRIGGER_TIMEOUT` | `trigger_id/timestamp/latency/sha/bytes` 必须为 null |
| `error` | `count=0`，`error.code∈K230_*` 且非 TIMEOUT | 视失败阶段为空 |

违规统一判 `V013_STATUS_INCONSISTENT`。`ok` 但零检测、`timeout` 却带触发号，都是协议错误而非“边缘情况”。

## 5. 运行错误码（设备端写入 `error.code`）

| 码 | 含义 |
| --- | --- |
| `K230_TRIGGER_TIMEOUT` | 等待触发超时（当前台架 1.000 s；真实传感器未接线） |
| `K230_DEBOUNCE_REJECT` | 去抖窗口内被拒的抖动 |
| `K230_CAMERA_FAIL` | 采集/快照失败 |
| `K230_MODEL_LOAD_FAIL` | kmodel 加载失败 |
| `K230_INFERENCE_FAIL` | 预处理/推理/后处理失败 |
| `K230_STORAGE_FAIL` | 图像/结果落盘失败 |
| `K230_USB_WRITE_FAIL` | USB CDC 写失败 |
| `K230_UNKNOWN` | 未分类错误（必须附 message） |

## 6. 校验错误码（`pc_host/protocol/k230_detection.py`）

| 码 | 含义 |
| --- | --- |
| `V000_JSON_INVALID` | JSON 解析失败 / 文件不可读 |
| `V001_SCHEMA_MISSING` | 缺 `schema` |
| `V002_SCHEMA_UNSUPPORTED` | `schema` 不是 `k230.detection.v1` |
| `V003_FIELD_MISSING` | 必填字段缺失 |
| `V004_FIELD_TYPE` | 字段类型错误 |
| `V005_ENUM_INVALID` | 枚举值非法 |
| `V006_RANGE_INVALID` | 数值越界（延迟、阈值等） |
| `V007_TIMESTAMP_INVALID` | 时间戳非带时区 RFC 3339 |
| `V008_BBOX_INVALID` | bbox 结构/宽高/越界错误 |
| `V009_CLASS_UNKNOWN` | `class_id` 超出 `class_names` |
| `V010_CLASS_LABEL_MISMATCH` | `label` 与 `class_names[class_id]` 不一致 |
| `V011_COUNT_MISMATCH` | `count≠len(detections)` 或 `max_score` 不一致 |
| `V012_NON_FINITE` | NaN/Infinity |
| `V013_STATUS_INCONSISTENT` | 状态与字段矛盾（§4） |
| `V014_IMAGE_HASH_INVALID` | sha256 非 64 位小写 hex |
| `V015_TRIGGER_ID_INVALID` | 触发号/顺序错误 |
| `V016_TIMING_INVALID` | timing 值非法 |
| `V017_STREAM_LINE_INVALID` | 单行超 16 KB |
| `V018_UNKNOWN_FIELD` | 严格模式下存在未知字段 |

## 7. 示例

### 7.1 正常检测（`ok`）

```json
{
  "schema": "k230.detection.v1",
  "message_id": "k230-lp4-01:7",
  "device": { "device_id": "k230-lp4-01", "board": "01Studio CanMV-K230-LP4-V3.0" },
  "model": { "name": "yolo11n-k230-uint8", "version": "t08-v1",
             "class_names": ["scratch", "dent", "crack", "stain"], "input_size": [320, 320], "quantization": "uint8" },
  "capture": {
    "trigger_source": "gpio", "trigger_id": 7,
    "trigger_timestamp": "2026-12-01T15:30:00.123+08:00", "clock_synced": true,
    "capture_latency_ms": 11.2, "conf_threshold": 0.25, "nms_iou": 0.45,
    "image_sha256": "63a4dd5b13b5321f3b2a4e9cc41901846e266a0836c3f8bd7faf4805f89e91f2",
    "image_bytes": 26388, "roi": [400, 300]
  },
  "timing_ms": { "load": 742, "preprocess": 1, "inference": 20, "postprocess": 1, "save": 46, "trigger_to_capture": 11, "total": 1856 },
  "result": { "status": "ok", "count": 1, "max_score": 0.4126, "is_defect": true },
  "detections": [
    { "class_id": 2, "label": "crack", "score": 0.4126, "bbox": [232, 156, 26, 26], "bbox_space": "roi" }
  ],
  "error": null
}
```

### 7.2 触发超时（`timeout`）

```json
{
  "schema": "k230.detection.v1",
  "message_id": "k230-lp4-01:8",
  "device": { "device_id": "k230-lp4-01" },
  "model": { "class_names": ["scratch", "dent", "crack", "stain"] },
  "capture": { "trigger_source": "gpio", "trigger_id": null, "trigger_timestamp": null,
               "capture_latency_ms": null, "image_sha256": null, "image_bytes": null, "roi": [400, 300] },
  "timing_ms": { "inference": 0, "total": 1001 },
  "result": { "status": "timeout", "count": 0, "max_score": null, "is_defect": false },
  "detections": [],
  "error": { "code": "K230_TRIGGER_TIMEOUT", "message": "no trigger event within 1.000 s" }
}
```

## 8. 与 T13 现有输出的差异（legacy 适配）

T13 的 `k230/kpu_pipeline` 实际输出为**扁平结构**（`status/trigger_id/trigger_timestamp/pin/conf/nms/
image_sha256/image_bytes/roi/labels/model_input/kmodel/detections/timings_ms/hardware_trigger`），
与 v1 的嵌套结构不同。**K230 侧新发射器尚未按 v1 重写**；当前用适配器桥接：

| T13 字段 | v1 字段 | 说明 |
| --- | --- | --- |
| `status` | `result.status` | 同名枚举子集 |
| `trigger_id` | `capture.trigger_id` | 1 起 |
| `trigger_timestamp`（`YYYY-MM-DD HH:MM:SS`，无时区） | `capture.trigger_timestamp` | 适配为 `…T…+00:00`，并置 `clock_synced=false`（板端时钟未校时） |
| `timings_ms.trigger_to_capture` | `capture.capture_latency_ms` | 数值相同 |
| `image_sha256` / `image_bytes` | `capture.image_sha256` / `capture.image_bytes` | 原样 |
| `roi` | `capture.roi` | 原样 |
| `conf` / `nms` | `capture.conf_threshold` / `capture.nms_iou` | 原样 |
| `labels` | `model.class_names` | 原样（4 类） |
| `model_input` | `model.input_size` | 原样 |
| `kmodel` 路径含 `uint8` | `model.quantization` | 推断为 uint8 |
| `detections[{score,x,y,w,h,label,class_id}]` | `detections[{class_id,label,score,bbox:[x,y,w,h]}]` | 数值直通，**不做坐标换算** |
| `timings_ms.inference/total/...` | `timing_ms.*` | 原样 |
| `hardware_trigger` | **丢弃** | 真实触发与否由 `capture.trigger_source` 表达 |
| `pin` | **丢弃** | 设备接线细节不进入协议 |
| — | `schema/message_id` | 适配器生成 `legacy:<run_id>` |

命令行（用真实 T13 证据验证）：

```powershell
python -m pc_host.protocol.k230_detection --file tests\data\k230_t13_run1.json --legacy
python -m pc_host.protocol.k230_detection --file tests\data\k230_t13_gpio_timeout.json --legacy --json
```

## 9. 校验入口

```powershell
# 单条消息（v1 原生；legacy 见 §8）
python -m pc_host.protocol.k230_detection --file tests\data\k230_t13_run1.json --legacy
& $py -c "from pc_host.protocol.k230_detection import validate_lines; print(validate_lines(['{bad']))"
# 单元测试（标准库 unittest，无需硬件）
python -m unittest discover -s tests\unit -v
```

Python API：`validate_message(obj, strict=True)`、`validate_json(text)`、`validate_lines(lines)`、
`validate_file(path, legacy=False)`、`adapt_t13(payload)`；结果对象含 `ok`、`issues[]`（`code/path/message`）、`codes`。

## 10. 变更策略

1. **破坏性变更**（改必填/类型/枚举/语义）：新增 `k230.detection.v2` 并保留 v1 双读窗口；先提 RFC 到
   `docs/integration/rfc/`，Lead 批准后实施（宪法第 9/12/23 条）。
2. **兼容性新增**（仅新增**可选**字段，且消费端可忽略）：允许在 v1 内追加，但必须同步更新
   `schema.json`、`VALIDATION_CODES` 与本节；`additionalProperties=false` 意味着旧消费端会判 `V018`，
   因此**新增字段仍按 v2 处理**，除非所有消费端已升级。
3. 任何变更不得让 `count`/`max_score`/`is_defect`/状态一致性规则失效。

## 11. 未覆盖 / 未验证

- 未实现真实 MQTT 桥（C5 转发）与串口接收端到端测试；仅离线校验与 T13 回放。
- K230 端**尚未**按 v1 发射（仍是 T13 扁平格式 + `adapt_t13`）。
- 未定义 P4/C5 侧字段（按 D-006 不存在视觉字段）；未定义多帧/视频流。
- 未做时钟同步协议；`clock_synced=false` 时时间不可跨设备对齐。
- 精度、FPS、漏检/误检指标不在本协议范围。

## 12. 参考

- `AI_Agent_Constitution.md`：第 9/12/23 条（架构与协议变更需 RFC）、第 20 条（独立 Review）。
- `docs/DECISIONS.md`：D-006（K230 唯一视觉源）、D-007（触发元数据）、D-011（量化路径）。
- `k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md`（真实输出与字段来源）。
- `pc_host/protocol/schema.json`、`pc_host/protocol/k230_detection.py`、`tests/unit/test_k230_detection_protocol.py`。