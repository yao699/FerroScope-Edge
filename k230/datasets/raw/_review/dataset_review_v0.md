# K230 数据集 v0 复核报告

- 日期：2026-11-30
- 范围：`k230/datasets/raw` 全部 80 张 PNG
- 状态：DRAFT / 不可用于最终训练
- 依据：`dataset_validation_v0.json`、`good/sources.csv`、4 张 contact sheet

## 1. 总量与唯一性

| 项目 | 数值 |
|---|---:|
| 文件总数 | 80 |
| 唯一 SHA-256 | 68 |
| 重复文件 | 12 |
| 分辨率 | 全部 640×480 |
| 色彩 | 全部 RGB |
| 白图/黑图 | 未发现 |

## 2. 分类计数（原始目录）

| 目录 | 数量 | 备注 |
|---|---:|---|
| scratch | 10 | 1 张疑似过弱（scratch_004） |
| scratch_good | 10 | 3 张右下红点待确认 |
| dent | 10 | 视觉复核未完成 |
| dent_good | 10 | 视觉复核未完成 |
| crack | 10 | 视觉复核未完成 |
| crack_good | 10 | 视觉复核未完成 |
| stain | 10 | 实际唯一 8 张（009=001，010=002） |
| stain_good | 10 | **错误拷贝**：与 crack_good 字节相同，文件名仍为 crack_001..010 |

## 3. 重复明细

### 3.1 stain_good 整组错误

`stain_good/crack_001.png` … `crack_010.png` 与 `crack_good/crack_001.png` … `crack_010.png` 的 SHA-256 完全一致。  
结论：`stain_good/` 不是 stain 负样本，不能参与训练/划分；保留原目录仅作证据，不删除。

### 3.2 stain 组内重复

- `stain/stain_009.png` = `stain/stain_001.png`
- `stain/stain_010.png` = `stain/stain_002.png`

结论：stain 正样本只有 8 张唯一图，需补 2 张不同角度/位置的真实图。

## 4. 统一负样本

已建立 `k230/datasets/raw/good/`，只从唯一图复制：

- `good_scratch_001..010.png`（来自 scratch_good）
- `good_dent_001..010.png`（来自 dent_good）
- `good_crack_001..010.png`（来自 crack_good）
- 共 30 张，30 个唯一 SHA-256
- `good/sources.csv` 记录每张的来源与 SHA-256

`stain_good/` 不进入 `good/`。

## 5. 质量标记

| 文件 | 问题 | 建议 |
|---|---|---|
| `scratch/scratch_004.png` | 划痕极不明显，肉眼接近 good | 标 `uncertain`；重拍或归 good，不能直接当正样本 |
| `scratch_good/scratch_good_006/009/010.png` | 右下红点（激光/反光） | 确认是否固定干扰；若固定，作为域特征保留但单独标注 |
| `stain/stain_009/010.png` | 与 001/002 重复 | 不进入唯一集；补 2 张新图 |
| `stain_good/*` | 整组错误拷贝 | 不作为 stain 负样本；保留证据 |

dent/crack/stain 的视觉复核因视觉后端限流未完成，不能宣称这三类合格。

## 6. 对 T07 的输入要求

1. manifest 以唯一 SHA-256 为主键，记录 `class/source/sha256/width/height/split/label_status`。
2. split 必须按唯一 hash 分组，禁止同图跨 train/val/test；`stain_good` 不参与。
3. 标注：没有人工框的图标 `unlabelled`，不得用空框/整图框冒充真实标签。
4. 先出标注队列与 LabelImg YOLO 模板；人工完成后再训练。
5. 数据卡必须写明：80 文件、68 unique、12 dup、stain 仅 8 唯一、T07 不训练。

## 7. 结论

当前数据可以用于**数据管线/标注工具/划分脚本**验证，但**不能作为最终训练集**。下一步是 T07 重开：去重、统一负样本、manifest、split、标注队列；补 stain 2 张与 dent/crack/stain 视觉复核后再谈 T08。