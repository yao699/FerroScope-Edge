# 工业视觉双平台缺陷检测与性能对比系统（K230 / ESP32-P4 + C5）

> 20 天工程实践项目 · 边缘 AI 工业视觉缺陷检测 · 双平台横向对比

本项目在**同一光照、同一测试集、同一检测任务**下，把轻量目标检测模型分别部署到
**CanMV K230（KPU）** 与 **ESP32-P4（C5 负责联网 / MQTT）**，通过统一的 JSON 协议把
端侧检测结果上传到 Windows 上位机，完成实时展示、存储、统计与导出，并给出可复算的
精度 / 时延 / FPS / 功耗 / 内存 / 成本对比结论。

检测类别：`scratch`（划痕）、`dent`（凹坑）、`crack`（裂纹）、`stain`（污渍）。

---

## 1. 当前状态

| 项 | 值 |
| --- | --- |
| 阶段 | **Day 0 · 项目骨架与计划**（团队与任务计划已提交用户审批，开发按依赖逐项启动） |
| 已完成 | T01：目录骨架、根文档、`.gitignore` / `.gitattributes`、首个 Git 提交 |
| 进行中 | 无（T02 起由各成员按调度领取） |
| 未开始 | T02–T32（见 [PROJECT_PLAN.md](PROJECT_PLAN.md)） |

> 本仓库**不包含**任何未实际验证的联调结果或指标；文档中的数字均标注来源与采集条件。

---

## 2. 目录结构

```text
Industrial monitoring/        # 仓库根（本地路径 E:\Industrial monitoring）
├── README.md                 # 本文件：项目总览、结构与协作规范
├── PROJECT_PLAN.md           # 20 天计划、里程碑、任务依赖、质量门、风险
├── DAILY_TASKS.md            # 逐日任务与每日检查点
├── AGENT_REPORTS.md          # 各成员报告汇总（仅由 pc_agent 维护）
├── .gitignore                # 构建产物 / 权重 / 原始数据 / 日志 / 密钥 排除规则
├── .gitattributes            # 文本归一化 + Git LFS 规则
│
├── hardware/                 # 硬件基线、接线、BOM、性能与稳定性测试（hardware_agent）
│   └── docs/                 # baseline.md / wiring_draft.md / bom.csv（T02 产出）
├── dataset/                  # 数据集清单、标注、划分（algorithm_agent）
│   ├── raw/                  # 原始图片（不入库，见 .gitignore）
│   ├── annotations/          # 标注文件（YOLO 格式）
│   ├── splits/               # 70/20/10 划分清单
│   └── dataset.yaml          # 训练配置（T07 产出）
├── algorithm/                # 训练环境、训练脚本、导出、评测（algorithm_agent）
├── esp32p4/                  # ESP-IDF 工程、固件、C5 链路与 MQTT（p4_agent）
├── k230/                     # CanMV/K230 SDK 脚本、kmodel、串口上传（k230_agent）
│
├── pc_host/                  # Python 上位机（pc_agent）
│   ├── app/                  # 采集接入、界面、图表、导出
│   ├── protocol/             # 统一 JSON 协议 Schema 与校验器
│   └── storage/              # SQLite / CSV 存储层
├── tests/                    # 单元 / 集成 / 端到端测试（pc_agent）
│   ├── unit/  integration/  e2e/
│
└── docs/                     # 全部文档按域归档，报告写在 docs/<domain>/reports/
    ├── hardware/  algorithm/  esp32p4/  k230/  pc/
    └── integration/           # 协议、对比报告、评审记录
        ├── reviews/           # 5 道质量门的评审结论
        └── rfc/               # 协议/接口变更的 RFC 提案
```

> 约定：每个成员**只写自己域内目录**，跨目录修改先向 Lead 申请；
> `AGENT_REPORTS.md` 只由 `pc_agent` 汇总各成员 `docs/<domain>/reports/` 内容。

---

## 3. 系统数据流

```text
 工业相机/手机摄像头样张
        │
        ├──► CanMV K230 ── KPU 推理 ──► UART(JSON 帧) ──┐
        │                                              │
        └──► ESP32-P4 ── 推理 ──► P4 ⇄ C5(UART/SPI) ──► C5 ──MQTT──┐
                                                          │         │
                                                          └── 串口 ─┴──► Python 上位机
                                                                        ├─ 实时检测展示
                                                                        ├─ SQLite/CSV 存储
                                                                        ├─ 统计图表
                                                                        └─ 报告导出（漏检/误检）
```

统一协议字段（草案，最终以 T14 交付的 JSON Schema 为准）：
`device_id`、`timestamp`、`frame_id`、`image_size`、
`detections[{class_id, class_name, confidence, bbox_xyxy}]`、
`latency_ms`、`fps`、`model_version`、`error`。

---

## 4. 快速开始（当前可执行部分）

```powershell
# 1) 克隆并入位 Git LFS（仓库含 LFS 管理的参考资料）
git clone <repo-url>
cd "industrial-monitoring"
git lfs install --local
git lfs pull

# 2) 查看当前计划与任务状态
Get-Content .\PROJECT_PLAN.md -TotalCount 60
Get-Content .\DAILY_TASKS.md -TotalCount 60
```

上位机可运行环境与一键脚本在 **T20** 交付（`pc_host/requirements.lock`、
`pc_host/run.ps1`），届时本节将补全：

```powershell
# 计划中的形态（T20 完成后生效，当前尚未提供）
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r pc_host\requirements.lock
python -m pc_host.app --port COM5 --baud 115200
```

嵌入式侧构建 / 烧录命令分别见 `esp32p4/README.md`（T03 起）与 `k230/README.md`（T04 起）。

---

## 5. 文档索引

| 文档 | 内容 | 责任 / 任务 |
| --- | --- | --- |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | 20 天计划、里程碑、任务依赖、5 道质量门、风险与交付物 | pc_agent / T01 |
| [DAILY_TASKS.md](DAILY_TASKS.md) | 逐日任务、每日检查点、当前进度 | pc_agent / T01 |
| [AGENT_REPORTS.md](AGENT_REPORTS.md) | 各成员报告汇总与阻塞跟踪 | pc_agent / 持续 |
| docs/hardware/ | 硬件基线、接线、BOM、性能与稳定性 | hardware_agent / T02、T18、T23 |
| docs/algorithm/ | 数据与模型、指标、对比分析 | algorithm_agent / T05–T08、T21 |
| docs/esp32p4/ | P4 环境、采集、转换、推理、MQTT | p4_agent / T03、T06、T10、T12、T19 |
| docs/k230/ | K230 环境、采集、kmodel、推理 | k230_agent / T04、T11、T13、T16 |
| docs/pc/ | 上位机设计、运行说明、排障 | pc_agent / T20、T26、T28 |
| docs/integration/protocol.md | 统一 JSON 协议与校验器说明 | pc_agent / T14 |
| docs/integration/reviews/ | 5 道质量门评审记录 | 各评审人 / T09、T17、T22、T27、T31 |
| docs/integration/comparison_report.md | 双平台性能对比报告 | algorithm_agent / T21 |

---

## 6. 协作与提交规范

- **分支**：主干 `main` 保持可构建；个人改动可用 `feat/Txx-<domain>-<slug>`
  短分支，完成后合入主干，禁止 `git reset --hard`、`git clean -fd` 等破坏性操作。
- **提交信息**：`[Txx][domain] 摘要`，例如 `[T14][pc] 新增统一协议 JSON Schema 与校验器`；
  正文写验证方式（命令 + 结果）。
- **提交前自检**：`git status` 干净、无大文件、无密钥、无原始数据、无构建产物；
  新增依赖需锁定版本并说明。
- **模型权重 / 原始数据 / 演示视频**：不入库，用
  `git add -f` 仅在必要时走 LFS；数据集与模型须提供 `manifest`（来源、许可、sha256）。
- **密钥**：`.env` / 证书 / Wi-Fi 与 MQTT 凭据一律不入库；示例值写在 `.env.example`。
- **协议变更**：任何字段增删改先提 RFC（`docs/integration/rfc/`），通知 Lead 与双平台负责人，
  再改 Schema 与两端实现。
- **报告制度**：每个任务结束在 `docs/<domain>/reports/YYYY-MM-DD_Txx_<slug>.md` 写报告，
  写明目标、命令、原始输出、结论、阻塞与下一步；不伪造未实测结果。

---

## 7. 参考资料（根目录，已纳入 Git LFS）

| 文件 | 说明 | 大小 |
| --- | --- | --- |
| `SCH_CanMV-K230-LP4-V3.0_20240509_2026-11-24.pdf` | CanMV K230 LP4 核心板原理图（V3.0） | 约 950 KB |
| `WTDKP4C5-S1_IO引脚资源与项目分配表.xlsx` | ESP32-P4/C5 开发板 IO 引脚资源与项目分配表 | 约 15 KB |

引用硬件结论时必须注明依据上述资料的具体页码 / 引脚号（见 docs/hardware/baseline.md）。

---

## 8. 许可与致谢

本项目代码仅用于课程 / 项目实践与作品集展示。第三方数据集、预训练权重与其转换工具
遵循各自原始许可，来源与许可在 T07 / T08 的 `manifest` 与文档中逐项登记。