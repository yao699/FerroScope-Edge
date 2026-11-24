# 项目计划 · 工业视觉双平台缺陷检测与性能对比（20 天）

- 版本：v0.1（Day 0 基线，随实际执行滚动更新）
- 维护：`pc_agent`（根文档责任人）；任务与依赖以团队任务清单为唯一事实来源
- 状态：框架已定，任务计划待用户批准后按依赖启动

---

## 1. 目标与成功标准

在**同一光照、同一相机参数、同一测试集**条件下，对比 K230 与 ESP32-P4 两套边缘平台
的工业表面缺陷检测能力与工程代价，产出一份**可复算**的对比结论。

| 维度 | 目标 / 口径 | 验证方式 |
| --- | --- | --- |
| 检测精度 | 验证集 `mAP@0.5 ≥ 0.70`（四类：scratch/dent/crack/stain） | T08 评测脚本 + 固定随机种子；未达标须给出迭代记录与原因 |
| 分类完整性 | 四类缺陷均可输出，含类别、置信度、bbox | T12/T13 实机日志 + T20 上位机记录 |
| 端到端时延 | 每平台 ≥ 3 轮 × 100 帧，记录均值 / P95 | T18 统一脚本与原始 CSV |
| 吞吐 | 实测 FPS（含预处理与后处理） | T18，同一分辨率下对比 |
| 资源 | 峰值内存（PSRAM/KPU 内存）、模型体积、功耗、板温 | T18，注明仪器与方法 |
| 稳定性 | 连续运行 ≥ 2 小时；上位机 30 分钟；双平台同时接入 | T23 + T20 |
| 可复现 | 新机器按 README 可在 Windows 复现上位机；双平台构建/烧录步骤完整 | T28 复现指南 + T30 验收 |
| 一致性 | 同一帧双平台输出的类别与 bbox 可对照解释 | T20 双平台同测试集 + T21 差异分析 |

---

## 2. 系统架构

```text
┌───────────────────────────── 数据与模型 ─────────────────────────────┐
│ 公开金属缺陷数据集（许可核验） + K230/P4 自采样本                      │
│   → 四类标注(YOLO) → 70/20/10 划分(防泄漏) → 轻量检测模型训练           │
│   → ONNX → (NNCase→kmodel) / (ESP-DL 转换)                            │
└──────────────────────────────────────────────────────────────────────┘
              │ kmodel                              │ 量化模型
              ▼                                     ▼
┌──────────────────────┐              ┌───────────────────────────────┐
│ CanMV K230 (KPU)     │              │ ESP32-P4 (推理) + ESP32-C5    │
│ 摄像头 → 推理 → LCD  │              │ 摄像头 → 推理 → P4⇄C5 → MQTT  │
└──────────┬───────────┘              └───────────────┬───────────────┘
           │ UART: 统一 JSON 帧（长度/CRC/帧号）        │ MQTT + 串口
           └──────────────────┬───────────────────────┘
                              ▼
                  ┌───────────────────────────┐
                  │ Python 上位机 (Windows)   │
                  │ 接入 → 校验 → 展示/存库   │
                  │ → 图表 → CSV/报告导出     │
                  └───────────────────────────┘
```

关键设计点：

1. **单一协议**：两端只实现 `/protocol` 定义的一套 JSON，PC 端校验器是唯一裁判，
   双平台字段映射差异写在协议文档里，避免"各说各话"。
2. **同测试集**：T20 用固定 100 张/平台同一批图片跑两端，漏检/误检按同口径统计。
3. **原始数据留痕**：时延、FPS、功耗的原始 CSV 与日志保留在 `hardware/perf/`、
   `hardware/stability/`，报告结论必须能回溯到原始记录。

---

## 3. 平台分工

| 平台 | 硬件 | 推理后端 | 联网 | 展示 | 主要风险 |
| --- | --- | --- | --- | --- | --- |
| A | CanMV K230 LP4 V3.0 + 摄像头 + LCD | KPU（NNCase 量化） | 无（串口经 PC 转发） | 板载 LCD | 算子支持、KPU 内存上限 |
| B | ESP32-P4 + ESP32-C5 + 摄像头 + LCD | P4 端 ESP-DL / 量化推理 | C5 Wi-Fi → MQTT | 板载 LCD + 上位机 | PSRAM 带宽、模型转换工具链成熟度 |

---

## 4. 里程碑

| 里程碑 | 日期区间 | 主题 | 出口条件 |
| --- | --- | --- | --- |
| M0 | Day 0 | 团队与计划 | 任务清单、根文档骨架、仓库初始化（T01） |
| M1 | Day 1–4 | 硬件基线与两平台环境 | T02 基线评审通过；T03/T04/T05 环境可复现，采集链路可用 |
| M2 | Day 5–9 | 数据与模型 | T07 数据集达标（≥1800 样本、抽查错误率 ≤5%）；T08 精度达标；T09 质量门 1 = pass |
| M3 | Day 10–14 | 双平台部署与协议 | T10/T11 转换结论明确；T12/T13 实机推理稳定；T14 协议定稿；T17 质量门 2 = pass |
| M4 | Day 15–18 | 联调、性能与对比 | T18 基准数据完整；T19 MQTT 通链；T20 上位机双平台联调；T21 对比报告；T22 质量门 3 = pass |
| M5 | Day 19–20 | 稳定性、文档与交付 | T23 稳定性结论；T27 质量门 4 = pass；T28/T29/T30 完成；T31 质量门 5 = pass；T32 总结 |

---

## 5. 任务分解（T01–T32）

依赖列为任务解锁条件；同一成员不并行持有两个未完成任务。

| ID | 任务 | 负责人 | 依赖 | 关键交付 |
| --- | --- | --- | --- | --- |
| T01 | 项目骨架、Git 初始化与根文档脚手架 | pc_agent | — | 目录树、根文档、`.gitignore`/`.gitattributes`、首次提交 |
| T02 | 硬件基线与接口资料核验 | hardware_agent | T01 | `hardware/docs/baseline.md`、`wiring_draft.md`、`bom.csv` |
| T03 | ESP32-P4 开发环境、工程骨架与 PSRAM 测试 | p4_agent | T01,T02 | `esp32p4/docs/env_report.md`、`psram_test/`、构建与启动日志 |
| T04 | K230 开发环境、摄像头采集与 LCD 实时显示 | k230_agent | T01,T02 | `k230/docs/env_report.md`、`camera_lcd/`、30 张样张 |
| T05 | 算法训练环境与数据工具链核查 | algorithm_agent | T01 | 环境报告、依赖锁定、smoke test |
| T06 | ESP32-P4 摄像头采集与存图 | p4_agent | T03 | `esp32p4/camera/`、样张、帧率与内存记录 |
| T07 | 数据集构建、标注与划分 | algorithm_agent | T05,T04,T06 | `dataset/` 清单、标注、划分、`stats.md` |
| T08 | 轻量目标检测模型训练与导出 | algorithm_agent | T07 | 训练脚本、`best.pt`/`onnx`、`metrics.md` |
| T09 | 模型交付物同行评审（质量门 1） | pc_agent | T08 | `docs/integration/reviews/model_review.md` |
| T10 | ESP32-P4 模型转换与内存可行性 | p4_agent | T08,T09 | 转换脚本、可加载模型或阻塞报告 |
| T11 | K230 KPU 模型转换与内存可行性 | k230_agent | T08,T09 | `k230/model_convert/`、kmodel 或阻塞报告 |
| T12 | ESP32-P4 实机推理与端侧输出 | p4_agent | T10,T06 | `esp32p4/inference/`、固件、串口日志、20 张结果 |
| T13 | K230 KPU 实机推理与 LCD 显示 | k230_agent | T11,T04 | `k230/inference/`、脚本/固件、20 张结果 |
| T14 | 统一检测输出 JSON 协议与校验器 | pc_agent | T12,T13 | `docs/integration/protocol.md`、`pc_host/protocol/schema.json`、`tests/test_protocol.py` |
| T15 | ESP32-P4 统一协议适配与上传 | p4_agent | T14,T12 | `esp32p4/protocol/`、示例报文、日志 |
| T16 | K230 统一协议适配与串口上传 | k230_agent | T14,T13 | `k230/protocol/`、`k230/uart_upload/`、日志 |
| T17 | 接口与协议同行评审（质量门 2） | algorithm_agent | T15,T16 | `docs/integration/reviews/interface_review.md` |
| T18 | 性能基准测试：时延、FPS、功耗、温度、内存 | hardware_agent | T15,T16,T17 | `hardware/perf/`、原始 CSV、测试报告 |
| T19 | ESP32-P4 与 C5 通信及 MQTT 上传 | p4_agent | T15 | `esp32p4/c5_link/`、`esp32p4/mqtt/`、抓包/日志 |
| T20 | Python 上位机与双平台统一测试集评测 | pc_agent | T14,T18,T19,T16 | `pc_host/app/`、`tests/e2e/`、`results/`、运行说明 |
| T21 | 双平台性能对比分析报告 | algorithm_agent | T20 | `docs/integration/comparison_report.md`、图表 |
| T22 | 对比报告评审（质量门 3） | hardware_agent | T21 | `docs/integration/reviews/comparison_review.md` |
| T23 | 稳定性与异常场景测试 | hardware_agent | T18,T20 | `hardware/stability/`、日志、问题清单 |
| T24 | ESP32-P4 问题修复与回归 | p4_agent | T23 | 修复提交、回归记录、`docs/esp32p4/troubleshooting.md` |
| T25 | K230 问题修复与回归 | k230_agent | T23 | 修复提交、回归记录、`docs/k230/troubleshooting.md` |
| T26 | 上位机与集成问题修复 | pc_agent | T23 | 修复提交、测试报告、`docs/pc/troubleshooting.md` |
| T27 | 稳定性修复评审（质量门 4） | algorithm_agent | T24,T25,T26 | `docs/integration/reviews/stability_review.md` |
| T28 | 项目文档整合与复现指南 | pc_agent | T22,T27 | `README.md`、`docs/integration/`、`docs/archive/` |
| T29 | 演示视频与演示脚本 | hardware_agent | T22,T27 | `demo/`、演示脚本、视频 |
| T30 | 最终验收与交付归档 | pc_agent | T28,T29 | `docs/integration/final_acceptance.md`、tag |
| T31 | 最终独立评审（质量门 5） | algorithm_agent | T30 | `docs/integration/reviews/final_review.md` |
| T32 | 简历描述与项目总结 | pc_agent | T31 | `docs/integration/resume_bullets.md`、`project_summary.md` |

---

## 6. 质量门

每道门**只认 pass**；`needs_revision` / `reject` 必须带编号问题、严重级别与修复要求，
下游任务不得先行开工。

| 门 | 任务 | 评审人 | 通过标准 |
| --- | --- | --- | --- |
| G1 模型 | T09 | pc_agent | 划分无泄漏、训练可复现、ONNX 可加载、指标与模型文件对应、体积满足边缘预算 |
| G2 接口 | T17 | algorithm_agent | 协议语义完整、双平台字段映射一致、异常帧可诊断、校验器与样例交叉通过 |
| G3 对比报告 | T22 | hardware_agent | 测试条件一致、数据统计可回溯、结论不过度外推、原始数据可复算 |
| G4 稳定性 | T27 | algorithm_agent | 问题清单闭环、回归证据齐全、剩余风险有规避说明 |
| G5 最终 | T31 | algorithm_agent | 验收证据真实、文档与代码版本一致、命令可复跑、无夸大指标 |

---

## 7. 指标口径（统一）

- **时延**：单帧从取图开始到产生检测结构体的时间（含前处理+推理+后处理），
  不含串口/MQTT 传输；传输时延单独记录。报告均值、P50、P95。
- **FPS**：连续 ≥300 帧的稳态吞吐，剔除首帧预热。
- **内存**：P4 记 PSRAM 峰值与内部 RAM 余量；K230 记 KPU 内存与系统内存余量。
- **精度**：验证集 `mAP@0.5`，同一 IoU 阈值与 NMS 参数；测试集只评不调参。
- **漏检/误检**：以上位机记录与人工复核为准，按类别统计并给混淆矩阵。
- **功耗/温度**：注明仪器（USB 功率计 / 红外测温）与测量点，每平台 ≥3 次取中位。

---

## 8. 风险与应对

| 风险 | 影响 | 概率 | 应对 |
| --- | --- | --- | --- |
| 模型算子不被 KPU/ESP-DL 支持 | 部署失败 | 中 | T10/T11 提前验证；预留更小模型（YOLOv5n/NanoDet）与纯 CPU 回退方案 |
| PSRAM 带宽不足导致 FPS 偏低 | 指标不达预期 | 中 | 降低分辨率/单帧双缓冲；如实记录并写入结论 |
| 自采样本不足 1800 张 | 数据集不达标 | 中 | 公开数据集补充并标注来源与许可；不足则如实说明规模与置信度 |
| 串口/MQTT 丢帧或粘包 | 数据不一致 | 中 | 帧头+长度+CRC+帧号；断连重连与本地缓存；PC 端丢弃可诊断 |
| 硬件损坏或缺件 | 进度受阻 | 低 | 备件清单 + 替代方案；阻塞立即上报而非等待 |
| 20 天工期紧 | 文档/演示缩水 | 高 | 里程碑硬门槛；性能对比优先于锦上添花功能；范围变更有记录 |

---

## 9. 交付物清单

1. 可构建固件与工程：`esp32p4/`（含 PSRAM/摄像头/推理/协议/MQTT）、`k230/`（含采集/推理/协议/上传）。
2. 模型与数据：`dataset/`（清单+标注+划分）、`algorithm/`（训练与导出脚本、指标）。
3. 上位机：`pc_host/`（可运行、依赖锁定）、`tests/`（单元/集成/e2e）。
4. 性能与稳定性：`hardware/perf/`、`hardware/stability/` 原始数据与报告。
5. 文档：`README.md`、`docs/integration/`（协议、对比报告、5 份评审、验收、总结）、各域报告目录。
6. 演示：`demo/` 视频与演示脚本。
7. 归档：Git tag（`v1.0-accepted`）+ 最终验收记录。

---

## 10. 变更管理

- **协议变更**：先写 RFC 到 `docs/integration/rfc/RFC-xxx.md`（动机、字段、兼容策略、影响面），
  通知 Lead 与 p4/k230/pc 三方，批准后改 Schema、校验器、两端实现与测试。
- **任务变更**：仅由 Lead 通过任务工具调整；成员不自行拆分/改派。
- **跨目录修改**：先向 Lead 申请，说明原因与影响范围；禁止直接改他人域内文件。
- **计划调整**：里程碑延期或范围裁剪写入本文件"变更记录"，并在当日报告中说明原因。

### 变更记录

| 日期 | 版本 | 变更 | 说明 |
| --- | --- | --- | --- |
| 2026-11-24 | v0.1 | 初始版本 | Day 0 骨架与 32 项任务计划 |