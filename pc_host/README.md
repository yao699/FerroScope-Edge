# pc_host · Python 上位机

Windows 可运行的检测结果接入与展示端，覆盖串口 / MQTT 接入、协议校验、实时展示、
SQLite/CSV 存储、统计图表与报告导出。

- 负责人：`pc_agent`
- 状态：**协议 v1 已交付（T14）**；**串口接入/回放层已交付（T55，OFFLINE/REPLAY ONLY，真实串口未验证）**；
  **统一 PC Host 入口已落地（A 方案，2026-12-03）**；`app/mock_ui.py` 为 T50 mock UI 原型。

## 统一 PC Host（主线入口）

`pc_host/app/host.py` 是当前主线入口，模型无关：

- 输入：回放 JSONL / 串口 / MQTT；
- 校验：`k230.detection.v1`，并自动适配 K230 T13 的 flat legacy JSON；
- 存储：SQLite（`pc_host/storage/host.db`）+ JSONL（`pc_host/storage/host.jsonl`）；
- 界面：最近 500 条、状态/类别过滤、CSV 导出；
- 无模型推理、无 v4/v9 对比，模型名只是消息字段。

```powershell
# 回放真实 K230 v1 JSON（离线验证）
python -m pc_host.app.host --replay pc_host\samples\k230_v4_scratch_v4\v1_all.jsonl --headless

# 统一 UI
python -m pc_host.app.host --replay pc_host\samples\k230_v4_scratch_v4\v1_all.jsonl

# 串口（headless；真实 K230 CDC 待现场验证）
python -m pc_host.app.host --serial COM16 --headless

# MQTT（headless；C5 上线后启用）
python -m pc_host.app.host --mqtt --broker test.mosquitto.org --headless

# 导出 CSV
python -m pc_host.app.host --replay <jsonl> --headless --export-csv pc_host\storage\frames.csv

# 测试
python -m pytest pc_host\tests -q
```

**已实测**：回放真实 K230 v1 JSON 4/4 通过；flat legacy JSON 4/4 自动适配；CSV 导出；UI 冒烟；`pc_host` 37 tests passed。
**未实测**：真实 K230 USB CDC 连续流、真实 MQTT 长时间订阅、真实断线重插。

## 串口接入与回放（T55，OFFLINE/REPLAY ONLY）

`pc_host/app/serial_ingest.py`：字节流 → 半行/粘包拼接 → UTF-8 解码 → `k230.detection.v1` 校验 →
合法帧追加写入 JSONL（`received_at` + `raw` + `message`），非法行计数不中断；断线（`ClearCommError` /
`PermissionError` / `OSError`）按 0.5/1/2/5 s 退避重连。

```powershell
# 回放 T16 真实证据（OFFLINE；不接硬件）
python -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_t13_upload.log --headless --out pc_host\samples\t56_replay.jsonl
python -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_smoke.log --headless
# Tkinter 回放窗口（REPLAY ONLY；--smoke-ui 自动关闭用于冒烟）
python -m pc_host.app.serial_ingest --replay k230\docs\evidence\t16\board_smoke.log --smoke-ui --smoke-ms 700
# 单元测试（fake transport 模拟断线；无真实串口）
python -m unittest discover -s pc_host\tests -v
```

**未验证**：真实 K230 USB CDC 串口（pyserial 未锁定依赖）、真实断线重插、连续流吞吐、MQTT。
UI 窗口标题与横幅固定标注 `REPLAY ONLY — OFFLINE, NOT LIVE`，不显示相机画面。

## 协议（k230.detection.v1）

- 结构契约：`pc_host/protocol/schema.json`；语义校验器：`pc_host/protocol/k230_detection.py`；
  人读文档：`docs/integration/protocol.md`。
- 校验命令：

```powershell
python -m pc_host.protocol.k230_detection --file tests\data\k230_t13_run1.json --legacy
python -m pc_host.protocol.k230_detection --file <msg.json> --json
python -m unittest discover -s tests\unit -v
```

## 目录约定

```text
pc_host/
├── app/        # 入口与界面：接入、展示、图表、导出
├── protocol/   # 统一 JSON 协议：schema.json + 校验器 + 双平台字段映射示例
├── samples/    # 显式标记的模拟数据（MOCK ONLY，非实测）
├── storage/    # 存储层：SQLite 建表/写入、CSV 导出
└── tests/      # 单元测试（标准库 unittest，可无显示环境运行）
```

## 约定

1. **单一协议来源**：字段定义只在 `pc_host/protocol/schema.json`；
   设备端实现与之对齐，任何变更先走 RFC（见根 `PROJECT_PLAN.md` 第 10 节）。
2. **依赖锁定**：`requirements.lock` 记录精确版本，Windows 上可一键安装；
   不引入未锁定依赖。
3. **可测试**：解析、校验、存储、统计逻辑与界面解耦，能在 `tests/` 里无硬件跑通。
4. **不伪造数据**：无设备时用显式标记的模拟报文（`--replay` 模式）演示，
   报告中标明是回放而非实测。
5. **输出不入库**：`results/`、`exports/`、`*.sqlite` 已被 `.gitignore` 排除。

## 旧入口说明

`python -m pc_host.app` 是早期计划入口，**未实现**；请使用上面的 `python -m pc_host.app.host`。
`pc_host/app/serial_ingest.py`、`mqtt_monitor.py`、`v9d_demo.py`、`k230_replay.py` 保留为底层/验证工具，不再是主线入口。

## T50 mock UI 骨架（MOCK ONLY）

用于提前打通“结果展示 + 过滤 + 统计”的界面结构，**不替代 T20**。

- 环境：Python 3.11（Windows 自带 `tkinter` 8.6），**只用标准库**，无需 pip 安装任何包。
- 模拟数据：`pc_host/samples/mock_results.jsonl`，24 条手写记录（scratch 6 / dent 5 /
  crack 4 / stain 4 / good 5），每行 `mock_only: true`。字段对应 D-007 触发元数据
  （`trigger_id` / `trigger_timestamp` / `capture_latency_ms`）；`good` 行无缺陷，
  `confidence = 0.0`、`bbox = []`。
- 界面：左侧 640×480 坐标占位画布（无真实图片，选中行时绘制 bbox 框），右侧结果表
  （image / class / confidence / bbox / trigger_id / capture_latency_ms / trigger_timestamp），
  顶部类别与最小置信度过滤，底部状态栏（总数、各类计数、缺陷数、延迟均值、当前文件），
  “加载 mock 数据 / 清空”按钮，Esc 关闭。

```powershell
# 图形界面（需要桌面显示）
python pc_host/app/mock_ui.py

# 无显示环境：仅解析并打印统计，不弹窗
python pc_host/app/mock_ui.py --headless
python pc_host/app/mock_ui.py --headless --class crack --min-confidence 0.8 --limit 3

# 界面冒烟：建窗、加载、自动关闭（证明窗口能构建）
python pc_host/app/mock_ui.py --smoke-ui --smoke-ms 900

# 单元测试（13 个，标准库 unittest）
python -m unittest discover -s pc_host/tests -v
```

**明确未做**：未接串口/MQTT/相机/推理引擎；未实现协议校验、SQLite 存储、图表与导出；
未读取真实图片（预览区只画占位框）；模拟数据不是实测结果，界面与报告均标注 MOCK ONLY。