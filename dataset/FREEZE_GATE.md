# T47 数据集冻结门（FREEZE GATE）

- **日期**：2026-12-01
- **负责人**：algorithm_agent
- **结论**：**BLOCKED — 不通过，禁止宣布数据集冻结或可用于最终训练**
- **范围**：只读核查 `dataset/raw/k230_ov5647/v1_20261130/`、`dataset/manifests/`、`dataset/splits/`；本文件是 T47 唯一新增的冻结门记录。
- **未做**：未训练、未导出模型、未改 k230/**、未 commit、未把任何 `uncertain` 图写成确定标签。

## 1. 输入与版本

| 项目 | 值 |
| --- | --- |
| 数据集批次 | `v1_20261130`（K230 OV5647，640×480 RGB PNG） |
| 原始交付 | 80 张；去重后 68 张（另 12 张排除，见 `manifests/excluded_v1.csv`） |
| 数据卡 | `dataset/DATA_CARD.md`，版本 `v1-draft`，SHA-256 `971e570c7d48f5bc87de6926e6fed71d75135c57a0f017302146ae32cb7b53d2` |
| 清单 | `dataset/manifests/k230_80_v1.csv`，68 行；SHA-256 `668dbcc799c1a10ce316ad60893464df64132967faae19135f6e6624374435a5` |
| 排除清单 | `dataset/manifests/excluded_v1.csv`，12 行；SHA-256 `a175ed772eb8330bf7c1c62ba0674981e61d47a79672805ba2d5e94a79be184b` |
| 人工标注 | `dataset/raw/k230_ov5647/v1_20261130/labels/`，68 个 `.txt`；标签归档 SHA-256 `1eaa0a0c7db7b9e996003725a7fa8aa0ce972cbc1c176577095e34adc1c8efbc` |
| 划分 | `dataset/splits/`；`split_manifest.json` SHA-256 `48a43dfb7934da9a546ff6243e9f0b120491e323640961a146161bd008f06b51` |
| 原始标注备份 | `_review/labels_before_remap_20261201_150447/`（LabelImg 15/16/17/18 机械重映射为 2/1/0/3 前） |

> 说明：`k230_80_v1.csv` 的 `label_status` 仍是 T07 intake 时的历史值（64 `unlabelled` + 4 `uncertain`）。本次门禁以 `labels/` 实际文件与 `labels_after_annotation.json` 为准，未重写 T07 清单/数据卡；更新清单状态应在冻结门通过时与数据卡一起做，不能在未通过时伪装成完成。

## 2. 六项门禁逐项结论

| # | 条件 | 结论 | 证据/缺口 |
| --- | --- | --- | --- |
| 1 | 68 张完成人工 YOLO 标注；`annotate_yolo.py --check` exit 0；无空框/整图框 | **PASS（仅此一项）** | 68 个标签文件：38 个缺陷图各 1 框（scratch 10/dent 10/crack 10/stain 8），30 个 `good_*` 为空标签（经 `good_list.txt` 确认为负样本）。`--check` exit 0，`invalid=[]`；`validate_labels` errors=0；最大框面积 0.263，无整图框。 |
| 2 | `scratch_004` 分类裁决；`good_scratch_006/009/010` 红点确认 | **FAIL** | `manifests/uncertain.csv` 仍为 `pending_user_confirmation` / `pending_confirmation`；`scratch_004.png` 当前虽有 scratch 标签，但 `uncertain` 状态未改。D-013 明确“4 张 uncertain 未单独复核”；不能把“保持 good 空标签”当成红点裁决已完成。 |
| 3 | `stain` 补 2 张唯一图；`stain_good` 错误拷贝不参与 | **FAIL** | `k230/datasets/raw/stain/` 仍为 8 张唯一图（`stain_009/010` 是 001/002 重复，已排除）；`stain_good/` 10 张与 `crack_good/` 逐字节相同，已全部排除。没有新增 2 张唯一 stain。 |
| 4 | 最终数据集为 t36 光电触发采集（`trigger=true`），或有 Lead 例外 | **FAIL** | 清单中 `trigger=true` 数量为 **0/68**；全部为手动采集。D-013 只批准“v1 baseline 首版训练”，不是 T47 最终冻结例外；未发现针对 T47 的 `trigger=true` 例外批准。 |
| 5 | 划分按 sample/批次分组，不能只按单图 hash | **FAIL** | `split_manifest.json` 的 `groups=68`，68 个 `split_group` 全部等于单图 stem；批次只有 `20261130_manual_80` 一个值，清单没有 `sample_id`。当前只能证明“逐字节重复不跨 split”，不能证明同一试样不同角度不泄漏。 |
| 6 | 输出 `dataset/FREEZE_GATE.md`，记录数据卡版本、SHA-256、split/标注统计、未完成项 | **DONE（但门禁整体仍 FAIL）** | 本文件即输出；统计和未完成项见下。 |

## 3. 标注统计（实际文件）

- 图像：68 张，全部 640×480 RGB。
- 标签文件：68；空标签 30（全部在 `good_list.txt` 中）；非空标签 38；框总数 38。
- 每类框数：`scratch=10`、`dent=10`、`crack=10`、`stain=8`。
- 框质量：`errors=0`；无类别越界、无坐标越界、无重复框、无整图框（`w*h>=0.98` 无命中）；框面积最小 0.00631、最大 0.26286（归一化面积）。
- 类别重映射：LabelImg 原 class_id 15/16/17/18 已机械重映射为 2/1/0/3；原文件完整保留在 `_review/labels_before_remap_20261201_150447/`。

## 4. 划分与泄漏核查

| split | 图像数 | scratch | dent | crack | stain | good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 47 | 7 | 7 | 7 | 5 | 21 |
| val | 14 | 2 | 2 | 2 | 2 | 6 |
| test | 7 | 1 | 1 | 1 | 1 | 3 |
| **合计** | **68** | **10** | **10** | **10** | **8** | **30** |

- `seed=20261124`，70/20/10；68 个 group、68 个唯一 SHA-256。
- 独立复核 `assignments.csv`：`rows=68`、`unique_sha=68`、`cross_split_hashes=[]`（仅证明字节级重复不跨 split）。
- 分组失败点：group 是单图 stem，不是 sample/批次；同一试样多角度可能跨 split，见第 2 节第 5 项。

## 5. 触发采集与样件缺口

- `trigger=true`：0/68；无 `trigger_id`；全部是 CanMV 手动单帧，不是 t36 光电触发采集。
- `stain`：8/10 唯一图，缺 2 张；`stain_good` 的 10 张错误拷贝全部不参与。
- 4 张 uncertain（`scratch_004`、`good_scratch_006/009/010`）仍未完成单独裁决/确认。
- 30 张 `good_*` 无试样 ID；不能证明与缺陷图不是同一试样，也不能证明无同试样泄漏。

## 6. 通过本门禁还缺什么（未完成项）

1. 补 2 张唯一 `stain` 图；`stain_good` 错误拷贝继续保持排除。
2. 完成 `scratch_004` 与 `good_scratch_006/009/010` 的最终裁决，并更新 `uncertain.csv` / 清单状态。
3. 接入 t36 光电触发采集并给出 `trigger=true`、`trigger_id`；或由 Lead 在任务/决策文件中给出**针对 T47 最终冻结**的明确例外。
4. 为每张图补 `sample_id`（或真实批次分组），按 sample/批次重划 train/val/test，重新计算泄漏。
5. 冻结门通过后，再更新清单 `label_status`、`DATA_CARD.md`，并用 `split_dataset.py --require-trigger --freeze --qc-pass` 与 `validate_dataset.py` 做最终校验。
6. 在以上完成前，T08 只能按 D-013 训练“v1 baseline”，不得把结果写成最终精度或最终数据集结论。

## 7. 复现命令与结果

```powershell
$py = "algorithm\.venv\Scripts\python.exe"

# 1) 标注格式/边界/空标签检查：exit 0，68 labeled，30 empty，38 boxes，invalid=[]
& $py algorithm/scripts/annotate_yolo.py `
  --images dataset/raw/k230_ov5647/v1_20261130/images `
  --labels dataset/raw/k230_ov5647/v1_20261130/labels --check

# 2) 标签 QA（good-list 允许 30 张确认负样本）：exit 0，errors=0 warnings=30
& $py algorithm/scripts/validate_labels.py `
  --images dataset/raw/k230_ov5647/v1_20261130/images `
  --labels dataset/raw/k230_ov5647/v1_20261130/labels `
  --good-list dataset/raw/k230_ov5647/v1_20261130/good_list.txt `
  --expect-size 640x480 `
  --json "$env:TEMP\t47_labels_gate.json" `
  --markdown "$env:TEMP\t47_labels_gate.md"
```

实测结果：

- `annotate_yolo.py --check`：exit **0**；`images=68, labeled=68, unlabeled=0, empty_labels=30, boxes_by_class={scratch:10,dent:10,crack:10,stain:8}, invalid=[]`。
- `validate_labels.py`：exit **0**；`images=68, labels=68, empty=30, boxes=38, errors=0, warnings=30`；warning 全部是 `empty_good_label`。
- 门禁判定：六项中仅第 1 项通过；第 2–5 项失败，故 **BLOCKED**，不生成 `FROZEN` 数据卡、不生成 `dataset.yaml`/`stats.json`、不宣布可训练为最终数据集。

## 8. 声明

- 没有用空标签或自动整图框冒充完成；30 个空标签只对应 `good_list.txt` 中的确认负样本。
- 没有用测试集调参，没有训练/导出，没有修改 `k230/**`，没有 commit。
- 本文件只记录事实；任何“数据集已冻结/可用于最终训练/达到最终精度”的表述在门禁通过前都不成立。