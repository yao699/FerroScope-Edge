# FerroScope Edge

## 铁境智检：面向金属表面缺陷的双平台边缘 AI 检测系统

> - **项目代号**：FerroScope Edge
> - **当前版本**：`v0.1.0-demo`
> - **交付状态**：工程闭环已验证；模型精度尚未最终验收
> - **适用场景**：实验室验证、课程/项目实践、工业视觉方案演示

---

## 摘要

FerroScope Edge 是一套面向金属零件表面缺陷检测的双平台边缘 AI 系统。系统以
**CanMV-K230** 为唯一视觉前端，完成光电触发、图像采集、KPU 推理与检测结果编码；
**ESP32-P4 / ESP32-C5** 构成实时通信链路，将结构化检测结果通过本地 MQTT 上行；
**PC 上位机**基于 FastAPI、WebSocket 与 SQLite，提供实时监控、告警、来源事件、
性能统计、历史查询、报表与数据导出。

本项目的工程重点不是单一模型精度，而是验证一条**可复现、可观测、可追溯**的边缘
视觉数据链路：从传感器触发，到板端推理，再到无线传输、消息校验、持久化与可视化。
模型训练、ONNX 导出、nncase 量化与 K230 板端部署流程已经打通；最终检测精度仍需
扩充样本后重新训练与独立验收。

> **结论边界**：当前版本是可演示的工程闭环，不是经过计量认证的工业检测产品。
> 未经最终质量门确认，不得将阶段性模型指标表述为“四类检测已完成”或“精度达标”。

---

## 1. 项目定位

### 1.1 目标

针对金属零件表面的 **scratch（划痕）、dent（凹坑）、crack（裂纹）、stain（污渍）**
四类缺陷，构建一条从边缘感知到上位机监控的完整链路，并保留后续模型迭代与产线部署
所需的接口、证据和运行手册。

### 1.2 系统边界

| 组件 | 职责 | 不承担 |
| --- | --- | --- |
| CanMV-K230 | 光电触发、OV5647 采集、KPU 推理、JSON 编码 | 不承担无线/MQTT |
| ESP32-P4 | K230 UART 接入、协议校验、ACK、转发 | 不参与视觉推理 |
| ESP32-C5 | UART 接入、CRC/去重、Wi-Fi、MQTT QoS1 | 不参与视觉推理 |
| PC 上位机 | 接收、校验、存储、展示、告警、统计、导出 | 不承担板端实时推理 |

**架构决策**：K230 是唯一视觉源；P4/C5 仅作为通信桥。该决策避免在不同算力平台上
重复训练和部署同一模型，也使故障定位可以按“触发—采集—推理—传输—上位机”分层进行。

### 1.3 设计原则

- **证据优先**：所有通过结论必须对应可复现的命令、日志、产物哈希或实机记录。
- **分层解耦**：视觉、通信、上位机各自独立，单层故障不阻塞其他层验证。
- **可回滚**：已跑通基线不直接覆盖；新模型、新参数、新脚本走独立路径。
- **可观测**：消息 ID、触发 ID、时间戳、延迟、重复投递均可追踪。
- **诚实标注**：未实测项标 `UNVERIFIED`；未通过项不写成 `VERIFIED`。

---

## 2. 系统架构

```text
金属样件
   │
   ▼
E3F-DS30C4 光电传感器（NPN NO，12 V，经隔离/电平转换）
   │  GPIO52 / JP1-29
   ▼
CanMV-K230
   ├─ OV5647 采集
   ├─ YOLO11n → nncase uint8 → KPU
   └─ k230.detection.v1 JSON
   │  UART2：GPIO44 / JP1-10 → P4 GPIO23 / J2-38
   ▼
ESP32-P4（p4_k230_bridge）
   ├─ 帧边界与 JSON 校验
   ├─ ACK / 重试
   └─ UART1：GPIO10/11 ↔ C5 IO4/IO5
   ▼
ESP32-C5（c5_mqtt_bridge）
   ├─ CRC / 去重
   ├─ Wi-Fi 2.4G / 5G
   └─ MQTT QoS1 → 本地 broker
   ▼
PC 上位机（FastAPI + WebSocket + SQLite）
   ├─ 实时帧 / 详情
   ├─ 告警 / 来源事件
   ├─ 统计 / 性能 / 报表
   ├─ 用户模式 / 开发者模式
   └─ CSV / Markdown 导出
```

### 2.1 数据协议

板端输出遵循 `k230.detection.v1`，核心字段包括：

```text
message_id, device_id, timestamp, trigger_id, trigger_timestamp,
status, labels, boxes, scores, model, inference_ms, total_ms,
capture_latency_ms, image_sha256, image_bytes
```

PC 端对消息执行 schema 校验、`message_id` 去重、状态归一化与延迟统计。重复投递
不会被重复入库，但会计入 `duplicate_deliveries`，用于评估 MQTT QoS1 的重复率。

---

## 3. 关键能力

### 3.1 边缘视觉

- K230 板端完成采集、预处理、KPU 推理、NMS 与 JSON 编码；
- 默认 800×480 RGB565 采集，400×300 ROI；
- 模型输入 320×320，支持 ONNX → nncase uint8 量化流程；
- 推理延迟实测 p50 约 19 ms、p95 约 20 ms（不含冷启动与传输）。

### 3.2 确定性触发

- 光电传感器经隔离/电平转换接入 GPIO52；
- 下降沿触发，软件防抖；
- 同一遮挡只触发一次，释放后重新武装；
- 硬件触发 **50/50** 次成功，50 次上传全部 `sent=true`，0 漏触发、0 超时。

### 3.3 可靠传输

- P4 对 K230 帧做解析、校验、ACK 与重试；
- C5 对 UART 帧做 CRC、去重与 MQTT QoS1 发布；
- PC 端按 `message_id` 幂等入库；
- 本地 broker 断线后自动重连，重连后继续收帧。

### 3.4 上位机与可观测性

- Web 登录与用户/开发者双模式；
- 实时帧、告警、来源事件、统计、性能、报表；
- 延迟 p50/p95、状态分布、类别分布、小时统计；
- CSV / 告警 CSV / 小时统计 CSV / Markdown 报告导出；
- 历史分页、搜索、单帧详情、原始 JSON 查看（开发者模式）。

---

## 4. 已实测指标

以下数据来自本项目实际运行记录，证据见 `docs/RESULTS.md` 与对应报告。

| 指标 | 结果 | 说明 |
| --- | ---: | --- |
| 光电触发（50 次长跑） | **50/50** | 约 6 分 53 秒，0 漏触发/0 超时 |
| K230 上传 | **50/50** | `sent=true` |
| PC 唯一帧 | **50/50** | 0 新增重复 |
| MQTT QoS1 重复 | **3 条（历史累计）** | 已去重并计数；50 次长跑新增 0 |
| C5 本地 broker 长跑 | **31/31 有效** | 含 1 条窗口边界帧 |
| 连续 T13 运行（5 min） | **30/30 成功** | 约 7 分 41 秒 |
| 连续 T13 运行（10 min） | **40/40 成功** | 约 10 分 26 秒 |
| Broker 掉线恢复 | **9/10 收帧** | 掉线窗口丢 1 帧，PC/C5 自动重连 |
| K230 推理 p50 | **19 ms** | KPU，320 输入 |
| 触发→采集 p50 | **11 ms** | GPIO 触发到 snapshot |
| 端到端 p50 | **2398 ms** | 50 次硬件触发，冷启动 stop+load 占主导 |
| PC 测试 | **56 passed** | 7 subtests |

> **FPS 口径**：当前 0.08 帧/秒来自手动触发节奏，不是系统吞吐上限。正式 FPS、
> 功耗、温度与长时间连续运行仍需专项测试。

---

## 5. 技术栈

| 层级 | 技术 |
| --- | --- |
| 边缘视觉 | CanMV-K230、OV5647、KPU、YOLO11n、nncase、MicroPython |
| 通信桥 | ESP32-P4、ESP32-C5、ESP-IDF 5.4/5.5、UART、Wi-Fi、MQTT |
| 协议 | `k230.detection.v1`、JSON Schema、CRC、ACK/重试、QoS1 |
| 上位机 | Python 3.12、FastAPI、Uvicorn、WebSocket、SQLite、原生 HTML/CSS/JS |
| 工具链 | Ultralytics、ONNX、nncase、pytest、Git LFS |
| 运行环境 | Windows 11、COM12/COM16、本地 aedes broker |

---

## 6. 快速开始

### 6.1 PC Web 上位机（一键启动）

```powershell
cd "E:\Industrial monitoring"
.\pc_host\app\start_web.ps1
```

脚本会：

- 检查 `pc_host\.venv`；
- 若本地 `1883` 未监听，自动启动 aedes；
- 启动 `pc_host/web/server.py --auth`；
- 打开 `http://127.0.0.1:8000/login`；
- 退出时只停止由本次脚本启动的进程。

手动启动方式（可选）：

```powershell
.\pc_host\.venv\Scripts\python.exe -m pip install -r pc_host\requirements-web.txt
aedes start --host 0.0.0.0 --port 1883
.\pc_host\.venv\Scripts\python.exe pc_host\web\server.py `
  --host 0.0.0.0 --port 8000 `
  --broker 127.0.0.1 --mqtt-port 1883 --auth
```

打开：

```text
http://127.0.0.1:8000/login
```

默认演示账号：

```text
用户模式：user / user123
开发者模式：dev / dev123
```

部署或公开展示前，必须通过环境变量覆盖默认密码：

```powershell
$env:PC_HOST_USER_PASSWORD = "..."
$env:PC_HOST_DEV_PASSWORD = "..."
```

### 6.2 桌面版（回放 / 兜底）

```powershell
.\pc_host\.venv\Scripts\python.exe pc_host\app\host.py --replay pc_host\storage\host.jsonl
```

### 6.3 K230 端

```powershell
python -m mpremote connect COM16 exec "import sys;sys.path.insert(0,'/sdcard');import t13_640 as t;t.run(['--trigger','gpio','--upload','--transport','uart','--uart-id','2','--tx','44','--rx','45','--retries','0'])"
```

- 模型：`/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`
- 协议：`k230.detection.v1`
- 运行手册：`k230/docs/runbook_kpu_pipeline.md`

### 6.4 P4 / C5

```text
P4：esp32p4/comm/p4_k230_bridge
C5：esp32p4/comm/c5_mqtt_bridge
```

构建、烧录、接线与 broker 配置见：

- `esp32p4/README.md`
- `docs/esp32p4/`
- `hardware/docs/photoelectric_sensor.md`

---

## 7. 验证与证据

```powershell
# PC host 全量测试
.\pc_host\.venv\Scripts\python.exe -m pytest pc_host\tests -q

# 当前结果
56 passed, 1 warning, 7 subtests passed
```

核心证据索引：

| 内容 | 路径 |
| --- | --- |
| 20 次硬件触发 → PC | `k230/docs/evidence/t13_gpio_20_pc_20261206.md` |
| 50 次真实光电触发长跑 | `docs/pc/reports/2026-12-06_50_hw_triggers.md` |
| 5 分钟连续运行 | `docs/pc/reports/2026-12-04_5min_soak.md` |
| 10 分钟连续运行 | `docs/pc/reports/2026-12-06_10min_soak.md` |
| Broker 掉线恢复 | `docs/pc/reports/2026-12-06_broker_recovery.md` |
| PC 去重与 QoS1 | `docs/pc/reports/2026-12-04_pc_dedup.md` |
| 性能页与真实指标 | `docs/pc/reports/2026-12-04_performance_page.md` |
| Web 上位机 | `docs/pc/WEB_HOST.md` |
| P4/C5 通信 | `docs/esp32p4/evidence/` |
| 结果汇总 | `docs/RESULTS.md` |
| 最终验收清单 | `docs/ACCEPTANCE_CHECKLIST.md` |

---

## 8. 模型状态与限制

### 8.1 模型状态

| 模型 | 状态 | 结论 |
| --- | --- | --- |
| v4 板端 | 链路可用 | scratch 仍判 crack，不满足四类精度 |
| v9b 3 类 | 仅 PC 评估 | test mAP50 0.7835，未上板 |
| v9d | 板端量化失败 | 0 候选/分数塌缩，已冻结 |

**模型精度不是当前已完成项。** 当前阶段冻结模型，优先完成工程链路、上位机与
验收材料；后续扩充样本后再进行 v10 训练与板端量化验收。

### 8.2 未完成 / 未验证

- 真实光电 50 次长跑已完成；与软件触发 10 分钟长跑仍为分开测试，尚未合并为一次正式综合稳定性测试；
- 断电、断网、重复触发、异常恢复的系统级测试未完成；
- 正式 FPS 上限、功耗、温度未测量；
- 演示视频、最终答辩材料与独立质量评审未收口；
- 板端量化模型与 PC 浮点模型的一致性仍需进一步定位。

### 8.3 安全与隐私

- Wi-Fi、MQTT 凭据只保存在本地 `sdkconfig`，不提交到仓库；
- `pc_host/storage/` 下的数据库、原始帧与导出文件不入库；
- 默认账号仅用于本地演示，部署前必须修改；
- 数据集与模型权重遵循各自原始许可，不在本仓库中分发第三方权重。

---

## 9. 目录结构

```text
FerroScope-Edge/
├── hardware/          # 板卡资料、引脚表、光电传感器、接线
├── dataset/           # 数据集清单、标注、划分
├── algorithm/         # 训练、评估、导出
├── esp32p4/           # P4 bridge、C5 bridge、构建/烧录
├── k230/              # CanMV 脚本、触发、T13 流水线、证据
├── pc_host/           # PC 上位机（桌面 + Web + 协议 + 存储）
├── docs/              # 按域归档的报告、决策、运行手册
├── tests/             # 单元/集成/端到端测试
├── portable/          # 可移植归档（不含安装态工具）
├── AI_Agent_Constitution.md
└── README.md
```

---

## 10. 许可与致谢

本项目代码采用 **MIT License**，见根目录 `LICENSE`。

第三方依赖、数据集、预训练权重与转换工具遵循其各自许可：

- Ultralytics YOLO：AGPL-3.0（或商业许可）；
- nncase / NNCase：遵循其原始许可；
- CanMV / K230 SDK、ESP-IDF、FastAPI、SQLite 等遵循各自许可。

本仓库不包含第三方模型权重与原始数据集；相关来源与许可见 `dataset/`、`algorithm/`
下的 manifest、DATA_CARD 与报告。

---

## 11. 文档索引

| 文档 | 内容 |
| --- | --- |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | 20 天计划、任务依赖、质量门 |
| [DAILY_TASKS.md](DAILY_TASKS.md) | 逐日任务与检查点 |
| [AGENT_REPORTS.md](AGENT_REPORTS.md) | 成员报告汇总 |
| [docs/RESULTS.md](docs/RESULTS.md) | 结果与验收证据 |
| [docs/ACCEPTANCE_CHECKLIST.md](docs/ACCEPTANCE_CHECKLIST.md) | 最终验收清单 |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 5 分钟演示脚本 |
| [docs/pc/WEB_HOST.md](docs/pc/WEB_HOST.md) | Web 上位机启动/API/权限 |
| [docs/pc/DEMO_RUNBOOK.md](docs/pc/DEMO_RUNBOOK.md) | 演示步骤与故障处理 |
| [k230/docs/runbook_kpu_pipeline.md](k230/docs/runbook_kpu_pipeline.md) | K230 T13 运行手册 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 项目决策记录 |
| [AI_Agent_Constitution.md](AI_Agent_Constitution.md) | 项目宪法 |