# 数据卡：K230 scratch/good v0（DRAFT — NOT FOR TRAINING）

> 版本：`v0-draft`　｜　日期：2026-11-30　｜　负责人：algorithm_agent
> 状态：**DRAFT — NOT FOR TRAINING**。本批次不是最终数据集，不能用于训练、调参或对外报告精度。

## 1. 数据集概况

| 项目 | 值 |
| --- | --- |
| 名称 | K230 scratch/good v0（手工采集，非触发） |
| 采集设备 | 01Studio CanMV-K230-LP4-V3.0，OV5647 CSI2 |
| 采集方式 | 手持拍摄，CanMV 单帧保存；**不是**光电触发采集 |
| 采集日期 | 2026-11-29（scratch_001）、2026-11-30（其余 19 张） |
| 图像总数 | 20 |
| 分辨率 | 640×480，RGB PNG |
| 原始字节 | 8,727,018 B（约 8.3 MiB），不提交到 Git |
| 类别 | `scratch` 10 张；`good`（负样本）10 张 |
| 其他类别 | `dent`、`crack`、`stain` 均为 **0 张** |
| 标签状态 | good 10 张为空标签（显式负样本）；scratch 10 张**尚未标注**；框总数 0 |
| 来源/许可 | 用户提供，`user-provided-internal-use`；详见 `manifests/sources.md` |
| 清单 | `manifests/scratch_good_v0.csv`（20 行，逐文件 SHA-256） |
| 划分 | `splits/{train,val,test}.txt`、`assignments.csv`、`split_manifest.json` |

## 2. 划分（seed 20261124，70/20/10，按 `split_group` 整组）

| split | 图像数 | scratch | good | 文件 |
| --- | ---: | ---: | ---: | --- |
| train | 14 | 7 | 7 | good_001/002/003/005/006/009/010；scratch_002/004/005/006/007/008/010 |
| val | 4 | 2 | 2 | good_004/007；scratch_001/009 |
| test | 2 | 1 | 1 | good_008；scratch_003 |

- 每个 `split_group` 只含一张图，未跨 split；20 个 SHA-256 全部唯一，划分脚本已断言无哈希跨 split。
- `label_status=pending`：这是**划分计划**，不是可直接训练的标签集。
- `trigger=false`：全部为手动采集；按项目规则不能作为最终数据集。

## 3. 标签与标注状态

- 10 张 good 的 `labels/good_*.txt` 为空文件，表示“确认无缺陷”的负样本，不是漏标。
- 10 张 scratch 目前无标签文件，`algorithm/scripts/annotate_yolo.py --check` 会以 exit 1
  报告 `unlabeled=10`；这是预期状态。
- 参考反射带（good_003/007）和红点（good_006/010）按用户说明为非缺陷，已记录在
  `manifests/uncertain.csv`，不作为缺陷框。
- 标注规范见 `ANNOTATION_GUIDE.md`；标注工具见 `algorithm/scripts/annotate_yolo.py`。

## 4. 预期用途与禁止用途

**可以**：验证目录/manifest/划分/校验工具链；作为标注试点；检查 K230 图像质量与类别定义。

**禁止**：
- 训练 YOLO 或任何检测模型并报告 mAP；
- 作为 t08 的训练输入或模型选择依据；
- 声称覆盖 scratch/dent/crack/stain 四类；
- 声称是“触发采集”或“最终冻结”数据集。

## 5. 已知偏差与限制

1. 仅 2 类（scratch + good），`dent`/`crack`/`stain` 为 0，类别严重不均衡。
2. 仅 20 张、单一场景（`metal_surface_handheld`）、手持视角；不能代表产线分布。
3. 非触发采集；与未来 t36 的“一触发一图”管线在曝光、节拍、抖动上不同。
4. 未做双人标注/QC；scratch 尚未有框，IoU/框质量未知。
5. 存在强反射带与红点伪影（已按用户说明标为非缺陷），模型可能学到伪影特征。
6. 原图不在仓库；复现需用户提供同一批图片并核对 manifest 的 SHA-256。

## 6. 复现与审计

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\batch_20261129_30_manual\images `
  --labels dataset\raw\k230_ov5647\batch_20261129_30_manual\labels --summary
& $py algorithm\scripts\split_manifest.py `
  --manifest dataset\manifests\scratch_good_v0.csv `
  --out dataset\splits --label-status pending
```

审计要点：`splits/split_manifest.json` 的 `seed=20261124`、`images=20`、`warnings` 包含
“not complete”和“no trigger=true”；`manifests/scratch_good_v0.csv` 的 SHA-256 与原图一致。

## 7. 冻结条件（未满足）

只有同时满足以下条件，才允许把本数据卡改为 `FROZEN`：

- t36 触发采集完成，全部样本 `trigger=true` 且有 `trigger_id`；
- scratch 框完成并经 10% 双人复核，抽样错误率 ≤5%；
- 四类均有样本（或 Lead 明确批准类别范围变更）；
- `split_dataset.py --require-trigger --freeze --qc-pass` 通过，`validate_dataset.py` 0 error。

在此之前，任何“数据集完成/冻结”的表述都不成立。