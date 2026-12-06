# 数据卡：K230 80 张 intake v1（DRAFT — NOT FOR TRAINING）

> 版本：`v1-draft`　｜　日期：2026-11-30　｜　负责人：algorithm_agent
> 状态：**DRAFT — NOT FOR TRAINING**。本批不是最终数据集，不能用于训练、调参或对外报告精度。
> t7 原终态仍为 failed / BLOCKED；本文件记录用户新交付 80 张后的去重、清单与划分计划。

## 1. 数据集概况

| 项目 | 值 |
| --- | --- |
| 名称 | K230 scratch/dent/crack/stain/good v1（手工采集，非触发） |
| 采集设备 | 01Studio CanMV-K230-LP4-V3.0，OV5647 CSI2 |
| 采集方式 | 手持拍摄，CanMV 单帧保存；**不是**光电触发采集 |
| 采集日期 | 2026-11-29（scratch_001）、2026-11-30（其余 67 张） |
| 用户交付文件 | **80**（8 个目录 × 10 张） |
| 去重后采用 | **68** |
| 排除 | **12**（10 张 `stain_good` 错拷 + 2 张 stain 重复帧） |
| 分辨率 | 640×480，RGB PNG |
| 采用图片原始字节 | 30,221,278 B（约 28.8 MiB），不提交到 Git |
| 类别 | scratch 10、dent 10、crack 10、stain 8、good（负样本）30 |
| 标签状态 | **64 张 `unlabelled` + 4 张 `uncertain`**；框总数 0；没有空标签负样本 |
| 来源/许可 | 用户提供，`user-provided-internal-use`；详见 `manifests/sources.md` |
| 清单 | `manifests/k230_80_v1.csv`（68 行，含 `split`、`label_status`、逐文件 SHA-256） |
| 排除清单 | `manifests/excluded_v1.csv`（12 行，含重复对象） |
| 划分 | `splits/{train,val,test}.txt`、`assignments.csv`、`split_manifest.json` |
| 标注队列 | `annotation_queue.csv`（68 行，`priority=review` 4 行） |
| LabelImg 模板 | `labelimg/classes.txt`（四类，不含 good）、`labelimg/README.md` |

## 2. 去重与排除（关键）

| 排除项 | 数量 | 原因 |
| --- | ---: | --- |
| `stain_good/crack_001..010.png` | 10 | 与 `crack_good/crack_001..010.png` **逐字节相同**（SHA-256 相同），错误拷贝；不能当 stain 负样本，也不能进 split |
| `stain/stain_009.png` | 1 | 与 `stain_001.png` 相同 |
| `stain/stain_010.png` | 1 | 与 `stain_002.png` 相同 |

因此 stain 实际只有 **8 张唯一图**，缺口 2 张；本轮**不复制补齐**，等待用户重拍
或由 Lead 决定是否弃用 stain。`stain_good/` 整体不使用，原始文件未删除。

## 3. 划分（seed 20261124，70/20/10，按 `split_group` 整组）

| split | 图像数 | scratch | dent | crack | stain | good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 47 | 7 | 7 | 7 | 5 | 21 |
| val | 14 | 2 | 2 | 2 | 2 | 6 |
| test | 7 | 1 | 1 | 1 | 1 | 3 |
| **合计** | **68** | **10** | **10** | **10** | **8** | **30** |

- 68 个 `split_group`（每张图一组），组不跨 split；68 个 SHA-256 全部唯一，
  独立复核 `cross_split_hashes=[]`。
- `label_status=pending`：这是**划分计划**，不是可直接训练的标签集。
- `trigger=false`：全部为手动采集；按项目规则不能作为最终数据集。
- **泄漏限制**：本批没有试样/工位 ID，`split_group` 只能按单张图设置；因此只保证
  逐字节重复不跨 split，**不能排除同一试样不同角度的泄漏**。冻结前必须补 sample ID
  或改按真实批次整组重划。

## 4. 标签与标注状态

- **68 张全部未标注**：`annotate_yolo.py --summary` 输出 `labeled=0, unlabeled=68,
  boxes=0`；`--check` 按设计 exit 1。没有把未标注图写成空标签负样本。
- manifest 的 `label_status`：**64 张 `unlabelled`，4 张 `uncertain`**：
  `scratch_004.png`（划痕极不明显，疑似应归 good 或重拍）、
  `good_scratch_006/009/010.png`（右下角红点，待确认是否固定干扰）。
- `good_scratch_003/007.png` 强反射带，用户已说明为非缺陷，保留为 good。
- `dent`/`crack`/`stain` 的视觉复核因视觉后端限流未完成；本轮不宣称这些类别的
  标签或视觉质量有效。
- 标注规范见 `ANNOTATION_GUIDE.md`；工具见 `algorithm/scripts/annotate_yolo.py`；
  队列与模板见 `annotation_queue.csv`、`labelimg/`。
- 复核依据（不重复生成）：`k230/datasets/raw/_review/dataset_review_v0.md` 与
  `docs/DECISIONS.md` D-008。

## 5. 预期用途与禁止用途

**可以**：验证目录/manifest/去重/划分/标注工具链；作为标注试点；检查 K230 图像质量
和类别定义；为后续触发采集数据提供结构。

**禁止**：
- 训练 YOLO 或任何检测模型并报告 mAP；
- 作为 t08 的训练输入或模型选择依据；
- 声称覆盖四类且样本充足（stain 仅 8 张，且全部未标注）；
- 声称是“触发采集”“已视觉复核”或“最终冻结”数据集；
- 用 `stain_good` 的 10 张错拷贝作为 stain 负样本。

## 6. 已知偏差与限制

1. 全部手动采集、`trigger=false`，与 t36 “一触发一图”管线在曝光、节拍、抖动上不同。
2. stain 只有 8 张唯一图，缺口 2 张；不复制补齐。
3. 30 张 good 来自三个“good”目录，没有试样 ID；不能证明与缺陷图不是同一试样。
4. 全部未标注，无框、无 QC、无 10% 双人复核。
5. 存在强反射带和右下角红点伪影，模型可能学到伪影特征；红点是否固定干扰待确认。
6. `scratch_004` 疑似误分类；`dent`/`crack`/`stain` 视觉复核未完成。
7. 原图不在仓库；复现需用户提供同一批图片并核对 manifest 的 SHA-256。

## 7. 复现与审计

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm\scripts\split_manifest.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --out dataset\splits --label-status unlabelled
& $py algorithm\scripts\prepare_annotation.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --assignments dataset\splits\assignments.csv `
  --out-manifest dataset\manifests\k230_80_v1.csv `
  --queue dataset\annotation_queue.csv --labelimg-dir dataset\labelimg `
  --uncertain "scratch_004.png,good_scratch_006.png,good_scratch_009.png,good_scratch_010.png"
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\v1_20261130\images `
  --labels dataset\raw\k230_ov5647\v1_20261130\labels --summary
```

审计要点：`splits/split_manifest.json` 的 `seed=20261124`、`images=68`、`groups=68`，
warnings 包含 “not complete” 和 “no trigger=true”；`manifests/k230_80_v1.csv` 的
68 个 SHA-256 与原始文件一致；`excluded_v1.csv` 的 12 行均能对应到重复对象。
独立复核脚本（报告 §4）应输出 `cross_split_hashes=[]`。

## 8. 冻结条件（未满足）

只有同时满足以下条件，才允许把本数据卡改为 `FROZEN`：

- 用户确认 `scratch_004` 归类；红点是否为固定干扰有结论；
- stain 缺口补齐（或 Lead 明确批准 8 张范围），四类均有足够样本；
- 全部图片完成标注并通过 10% 双人复核，抽样错误率 ≤5%；
- 有真实试样 ID 或批次分组，重新划分并证明无同试样泄漏；
- t36 触发采集完成，全部样本 `trigger=true` 且有 `trigger_id`；
- `split_dataset.py --require-trigger --freeze --qc-pass` 通过，
  `validate_dataset.py` 0 error。

在此之前，任何“数据集完成/冻结/可用于训练”的表述都不成立。