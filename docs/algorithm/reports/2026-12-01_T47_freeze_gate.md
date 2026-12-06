# T47 数据集冻结门复核报告（2026-12-01）

## 1. 目标与环境

- 任务：t47 数据集冻结门（attempt 2）；只做核查，不训练、不导出、不冻结。
- 环境：Windows 11，Python `algorithm\.venv`（3.12.13），仓库 `E:\Industrial monitoring`。
- 输入：`dataset/raw/k230_ov5647/v1_20261130/`（68 张 640×480 RGB PNG + 68 个 YOLO `.txt`）、`dataset/manifests/`、`dataset/splits/`、`docs/DECISIONS.md` D-013、`k230/datasets/raw/stain*`。
- 结论：**BLOCKED — 冻结门不通过**。标注已完成且格式 QA PASS，但 stain、uncertain、触发采集、sample/批次分组四项未满足。

## 2. Preflight

1. 任务板：t47 attempt 2，owner algorithm_agent，attempt_id `4c256b2a-5772-4423-9ae3-4b5a44c31c9b`；无其他 algorithm 域进行中写入任务。
2. 已有成果：T07 v1 intake（68 unique / 64 unlabelled / 4 uncertain / 0 boxes）、T49 标注规范与 `validate_labels.py`、D-013 baseline 例外；本次不重复 T07 的 intake 去重工作。
3. 复用：直接复用 `annotate_yolo.py --check`、`validate_labels.py`、已有 `splits/assignments.csv` 与 `split_manifest.json`；未新增脚本、未改工具。
4. 范围：只写 `dataset/FREEZE_GATE.md` 与本报告；不写 `k230/**`，不改标签、清单、划分，不 commit。
5. 冲突：`git status` 中 k230/hardware 的未跟踪文件非本任务产物，未触碰。

## 3. 执行命令与结果

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm/scripts/annotate_yolo.py --images dataset/raw/k230_ov5647/v1_20261130/images --labels dataset/raw/k230_ov5647/v1_20261130/labels --check
# exit 0; images=68 labeled=68 unlabeled=0 empty=30 boxes=38 invalid=[]

& $py algorithm/scripts/validate_labels.py --images dataset/raw/k230_ov5647/v1_20261130/images --labels dataset/raw/k230_ov5647/v1_20261130/labels --good-list dataset/raw/k230_ov5647/v1_20261130/good_list.txt --expect-size 640x480 --json "$env:TEMP\t47_labels_gate.json" --markdown "$env:TEMP\t47_labels_gate.md"
# exit 0; images=68 labels=68 boxes=38 errors=0 warnings=30; warning=empty_good_label×30
```

独立统计（只读 Python 审计）：

- 清单 68 行：scratch 10 / dent 10 / crack 10 / stain 8 / good 30；split train 47 / val 14 / test 7。
- 标签：68 文件，30 空标签（全部在 `good_list.txt`），38 框；每类框数 10/10/10/8；无重复框、无整图框，最大框面积 0.26286，`errors=0`。
- 划分：68 个 group = 68 个单图 stem；`cross_split_hashes=[]`；批次只有 `20261130_manual_80`，无 `sample_id`。
- 触发：`trigger=true` 0/68；无 `trigger_id`。
- stain：原始 10 文件、8 个唯一 SHA；`stain_009/010` 为 001/002 重复；`stain_good` 10 张与 `crack_good` 逐字节相同，已排除。

## 4. 六项门禁

| # | 条件 | 结果 |
| --- | --- | --- |
| 1 | 68 张人工 YOLO 标注；`--check` exit 0；无空框/整图框 | **PASS**（38 框，30 张确认 good 空标签） |
| 2 | `scratch_004` 裁决；`good_scratch_006/009/010` 红点确认 | **FAIL**：`uncertain.csv` 仍为 pending；D-013 明确 4 张 uncertain 未单独复核 |
| 3 | stain 补 2 张唯一图；stain_good 错误拷贝不参与 | **FAIL**：stain 仍 8/10；stain_good 10 张全部重复，已排除 |
| 4 | t36 触发采集（trigger=true）或 Lead 例外 | **FAIL**：0/68 trigger=true；D-013 仅是 baseline 训练例外，不是最终冻结例外 |
| 5 | 按 sample/批次分组，不只按单图 hash | **FAIL**：68 个单图 group，单一批次，无 sample_id |
| 6 | 输出 `dataset/FREEZE_GATE.md` | **DONE**；但因 2–5 失败，整体仍 BLOCKED |

## 5. 交付物

- `dataset/FREEZE_GATE.md`：门禁结论、数据卡版本/SHA、标注与划分统计、未完成项、复现命令。
- 本报告：`docs/algorithm/reports/2026-12-01_T47_freeze_gate.md`。
- 未生成 `dataset.yaml`、`stats.json`、`FROZEN` 数据卡；未训练/导出；未 commit。

## 6. 结论与下一步

T47 **不通过**。标注本身可复现且 QA 通过，但数据集仍不是最终冻结集。解锁顺序：

1. 用户补 2 张唯一 stain，并完成 `scratch_004` + 三张红点 good 的最终裁决；
2. 接入 t36 光电触发采集，得到 `trigger=true`/`trigger_id`，或由 Lead 记录 T47 最终冻结例外；
3. 补 `sample_id` 或真实批次分组，重划 split 并复核同试样泄漏；
4. 通过后再更新清单 `label_status` 与 `DATA_CARD.md`，运行 `split_dataset.py --require-trigger --freeze --qc-pass` 和 `validate_dataset.py`；
5. 在此之前，T08 只能按 D-013 做 v1 baseline，不能把指标写成最终精度。

**BLOCKED: 冻结门 6 项中 1 项 PASS、4 项 FAIL、1 项输出完成；缺 stain 2 张、4 张 uncertain 裁决、trigger=true 或 Lead 例外、sample/批次分组。**