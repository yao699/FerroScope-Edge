# 工业视觉边缘 AI 监测系统（K230 + ESP32-P4/C5 + PC 上位机）

> 20 天工程实践项目 · K230 板端视觉检测 · P4/C5 无线通信 · PC 统一监控台

本项目以 **CanMV K230** 作为唯一视觉源，完成光电触发、OV5647 采集、KPU 推理与
JSON 输出；**ESP32-P4 / C5** 作为通信桥，把检测结果通过本地 MQTT 送到 Windows
PC；PC 上位机负责接收、校验、存储、展示、告警、统计、报表与导出。

> 当前交付定位：**可演示的完整数据链路 + 可复现的 PC 监控台**。
> 模型精度仍不是最终状态，v4/v9 只作为阶段性模型，后期重训后再替换。

---

## 1. 当前状态

| 项 | 状态 |
| --- | --- |
| PC Web 上位机 | 可用：登录、双模式、实时帧、详情、告警、事件、统计、性能、报表、CSV、去重 |
| K230 → P4 → C5 → PC | 已打通：20/20 次光电触发端到端成功 |
| C5 本地 MQTT | 已打通：30 帧长跑 31 条全部有效（含 1 条边界帧） |
| 光电触发 | 20/20 次挡/松触发成功 |
| 连续运行 | 30/30 次 T13，PC 30/30 唯一帧，约 7 分 41 秒 |
| PC 测试 | `56 passed, 7 subtests passed` |
| 模型 | **未最终验收**：v4 板端 scratch 仍判 crack；v9b 仅 PC 可用 |
| 最终验收 | 未完成：正式性能报告、演示视频、最终评审 |

### 已完成的关键指标

```text
光电触发：20/20
K230 上传：20/20
PC 唯一帧：20/20
MQTT QoS1 重复：2 条（已去重统计，不重复入库）

C5 本地 broker 30 帧：31 条有效 / 0 无效
连续运行：30/30 次 T13，PC 30/30 唯一帧（约 7 分 41 秒）
PC 推理 p50：19 ms
触发→采集 p50：11 ms
端到端 p50：2212 ms（每次冷启动 stop+load 占主导）
```

> FPS 不能直接引用“20 帧 / 2 分钟”；当前 0.08 帧/秒是手动触发节奏，
> 不是系统上限。详见 `docs/pc/reports/2026-12-04_performance_page.md`。

---

## 2. 系统结构

```text
金属样件
   │
   ▼
E3F-DS30C4 光电传感器（NPN NO，12V，经隔离/电平转换）
   │  GPIO52 / JP1-29
   ▼
CanMV K230（OV5647 → KPU → k230.detection.v1 JSON）
   │  UART2：GPIO44/JP1-10 → P4 GPIO23/J2-38
   ▼
ESP32-P4（p4_k230_bridge：校验、转发、ACK）
   │  UART1：GPIO10/11 ↔ C5 IO4/IO5
   ▼
ESP32-C5（c5_mqtt_bridge：CRC、去重、MQTT QoS1）
   │  Wi-Fi 5G / 本地 MQTT
   ▼
PC Web 上位机（FastAPI + SQLite + WebSocket）
   ├─ 实时帧 / 详情
   ├─ 告警 / 来源事件
   ├─ 统计 / 性能 / 报表
   └─ CSV / Markdown 导出
```

**架构决策**：P4/C5 不参与视觉推理；K230 是唯一视觉源。
历史双平台视觉对比已取消，避免在不同硬件上重复训练/部署同一模型。

---

## 3. 快速开始

### 3.1 PC Web 上位机

```powershell
cd "E:\Industrial monitoring"
.\pc_host\.venv\Scripts\python.exe -m pip install -r pc_host\requirements-web.txt

# 启动本地 MQTT broker（若未运行）
aedes start --host 0.0.0.0 --port 1883

# 启动 Web 上位机
.\pc_host\.venv\Scripts\python.exe pc_host\web\server.py `
  --host 0.0.0.0 --port 8000 `
  --broker 127.0.0.1 --mqtt-port 1883 --auth
```

打开：

```text
http://127.0.0.1:8000/login
```

默认账号：

```text
用户模式：user / user123
开发者模式：dev / dev123
```

生产/演示前用环境变量覆盖：

```powershell
$env:PC_HOST_USER_PASSWORD = "..."
$env:PC_HOST_DEV_PASSWORD = "..."
```

用户模式只显示结果、缺陷率、设备状态和最近结果；开发者模式才有原始帧、
告警、事件、统计、性能、报表和导出。

### 3.2 桌面版（回放/兜底）

```powershell
.\pc_host\.venv\Scripts\python.exe pc_host\app\host.py --replay pc_host\storage\host.jsonl
```

### 3.3 K230 端

```powershell
python -m mpremote connect COM16 exec "import sys;sys.path.insert(0,'/sdcard');import t13_640 as t;t.run(['--trigger','gpio','--upload','--transport','uart','--uart-id','2','--tx','44','--rx','45','--retries','0'])"
```

- 模型：`/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`
- 协议：`k230.detection.v1`
- 详细步骤见 `k230/docs/runbook_kpu_pipeline.md`、`docs/k230/`。

### 3.4 P4 / C5

```text
P4：esp32p4/comm/p4_k230_bridge
C5：esp32p4/comm/c5_mqtt_bridge
```

构建、烧录、接线和 broker 配置见：

- `esp32p4/README.md`
- `docs/esp32p4/`
- `hardware/docs/photoelectric_sensor.md`

---

## 4. 目录结构

```text
industrial-monitoring/
├── hardware/          # 板卡资料、引脚表、光电传感器、接线
├── dataset/           # 数据集清单、标注、划分
├── algorithm/         # 训练、评估、导出
├── esp32p4/            # P4 bridge、C5 bridge、构建/烧录
├── k230/               # CanMV 脚本、触发、T13 流水线、证据
├── pc_host/            # PC 上位机（桌面 + Web + 协议 + 存储）
├── docs/               # 按域归档的报告、决策、运行手册
├── tests/              # 单元/集成/端到端测试
├── portable/           # 可移植归档（不含安装态工具）
└── README.md
```

---

## 5. 验证命令

```powershell
# PC host 全量测试
.\pc_host\.venv\Scripts\python.exe -m pytest pc_host\tests -q

# 当前结果
56 passed, 1 warning, 7 subtests passed
```

```powershell
# Web 登录与汇总
curl -c cookies.txt -X POST http://127.0.0.1:8000/api/login `
  -H "Content-Type: application/json" `
  -d '{"username":"dev","password":"dev123"}'
curl -b cookies.txt http://127.0.0.1:8000/api/summary
```

---

## 6. 证据与限制

### 已验证

- 20 次硬件触发 → 20 次上传 → PC 20 个唯一帧；
- MQTT QoS1 重复投递 2 条，PC 已按 `message_id` 去重并计数；
- C5 本地 broker 30 帧长跑全部有效；
- PC 推理 p50 19 ms、采集 p50 11 ms；
- Web 登录、用户/开发者双模式、性能页、告警/事件/报表/导出。

### 未验证 / 未完成

- **模型精度不是最终结果**：板端 v4 把 scratch 判成 crack；
- v9b/v9d 只完成 PC 侧评估，未上板；
- 真实光电触发长跑、掉电/断线恢复、重复触发统计未形成正式报告；
- 功耗、温度、正式 FPS 对比未完成；
- 最终演示视频、简历描述、最终质量门未收口。

### 安全 / 隐私

- Wi-Fi、MQTT 凭据只放本地 `sdkconfig`，不提交；
- `pc_host/storage/` 下数据库、原始帧、导出文件不入库；
- 默认账号仅用于本地演示，部署前必须改密码。

---

## 7. 文档索引

| 文档 | 内容 |
| --- | --- |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | 20 天计划、任务依赖、质量门 |
| [DAILY_TASKS.md](DAILY_TASKS.md) | 逐日任务与检查点 |
| [AGENT_REPORTS.md](AGENT_REPORTS.md) | 成员报告汇总 |
| [docs/pc/WEB_HOST.md](docs/pc/WEB_HOST.md) | Web 上位机启动/API/权限 |
| [docs/pc/DEMO_RUNBOOK.md](docs/pc/DEMO_RUNBOOK.md) | 演示步骤与故障处理 |
| [docs/pc/reports/2026-12-04_performance_page.md](docs/pc/reports/2026-12-04_performance_page.md) | 性能页与真实指标 |
| [docs/pc/reports/2026-12-04_pc_dedup.md](docs/pc/reports/2026-12-04_pc_dedup.md) | QoS1 去重与重复投递统计 |
| [k230/docs/runbook_kpu_pipeline.md](k230/docs/runbook_kpu_pipeline.md) | K230 T13 运行手册 |
| [docs/esp32p4/](docs/esp32p4/) | P4/C5 通信与 MQTT |
| [docs/RESULTS.md](docs/RESULTS.md) | 结果与验收证据 |
| [docs/ACCEPTANCE_CHECKLIST.md](docs/ACCEPTANCE_CHECKLIST.md) | 最终验收清单 |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 5 分钟演示脚本 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 项目决策记录 |
| [AI_Agent_Constitution.md](AI_Agent_Constitution.md) | 项目宪法 |

---

## 8. 许可与致谢

本项目代码仅用于课程 / 项目实践与作品集展示。第三方数据集、预训练权重与
转换工具遵循各自原始许可；来源与许可见 `dataset/`、`algorithm/` 下的
manifest 与报告。