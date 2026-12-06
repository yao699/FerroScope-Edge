# 人工标注规范与 QA 约定（T49）

> 适用对象：T07 v1 的 68 张 K230 OV5647 640×480 PNG，以及后续按同一采集协议新增的图片。
> 类别顺序全项目唯一：`0 scratch`、`1 dent`、`2 crack`、`3 stain`；`good` 是负样本目录，不是画框类别。
> 标注格式：Ultralytics YOLO，每图一个同名 `.txt`，每行 `class_id cx cy w h`，坐标归一化到 `[0,1]`。
>
> **本文件不执行任何标注。** 当前 68 张图仍为 `64 unlabelled + 4 uncertain`、0 个框；
> T47 数据集冻结门仍为 **BLOCKED**。只有用户完成人工标注并通过 QA 后，才能讨论冻结。

## 1. 先看当前批次的事实

| 项目 | 值 |
| --- | --- |
| 数据集版本 | `v1-draft`（`dataset/DATA_CARD.md`，DRAFT — NOT FOR TRAINING） |
| 图像 | 68 张，640×480 RGB PNG；手动采集，全部 `trigger=false` |
| 类别分布 | scratch 10、dent 10、crack 10、stain 8、good 30 |
| 标注状态 | 64 `unlabelled` + 4 `uncertain`；框总数 0 |
| 已知问题 | `stain` 仅 8 张唯一图；`scratch_004` 疑似无缺陷；`good_scratch_006/009/010` 右下角红点待确认 |
| 冻结门 | T47 BLOCKED；本规范只用于准备和试标，不代表数据可用 |

权威数据清单是 `dataset/manifests/k230_80_v1.csv`；标注队列是
`dataset/annotation_queue.csv`；LabelImg 类别模板是 `dataset/labelimg/classes.txt`。
本文件不复制、不改写这些清单。

## 2. 类别边界与典型/非典型示例

判定顺序：**crack > dent > scratch > stain**。同一区域只能落一个主类；跨类不确定时
不要猜，写入 `dataset/manifests/uncertain.csv` 等第二人裁决。

### 0 `scratch`（划痕）

- **典型**：细长、有方向性的材料去除/擦伤，边缘可见底部或颜色变化；可单条，也可多条平行。
- **非典型/不标**：正常刀纹、拉丝纹理、反光条、灰尘、指纹、镜头污点；这些不是缺陷。
- **易混**：浅划痕 vs 裂纹（裂纹有开口/分支、边缘更锐利）；浅划痕 vs 反光（转动视角/看阴影判断）。
- **本批注意**：`scratch_004.png` 划痕极不明显，**不得直接画框**；先按 §4 裁决。

### 1 `dent`（凹坑）

- **典型**：局部塑性凹陷/压痕，轮廓近似闭合，边缘有变形或阴影；侧光下阴影方向与凹坑一致。
- **非典型/不标**：平面污点、光照暗斑、凸起（凸起不属于四类）、纯颜色变化。
- **易混**：凹坑 vs 污渍（凹坑有几何变形/阴影，污渍是附着/变色）；凹坑 vs 划痕（凹坑是闭合区域）。

### 2 `crack`（裂纹）

- **典型**：材料开裂，边缘锐利，常呈线状并分支/延伸，长度明显大于宽度；可能有开口。
- **非典型/不标**：涂层龟裂但基材未开裂（需 Lead 裁定）；纯划痕；加工接缝。
- **易混**：裂纹 vs 划痕——优先判裂纹，但必须在 QC 记录写明依据；不确定进 `uncertain`。
- **框法**：整个连通裂纹网络一个框；互不连通的裂纹分别成框。

### 3 `stain`（污渍）

- **典型**：表面附着物/变色（油、锈、水渍、墨迹），边界较模糊，通常无材料去除。
- **非典型/不标**：反光、阴影、正常氧化色、印刷图案/标签；镜头或光源造成的固定色斑。
- **易混**：污渍 vs 反光——改变光源/视角，反光会移动或消失；污渍 vs 凹坑——无几何变形。
- **本批注意**：stain 只有 8 张唯一图，缺 2 张；补拍前不要用复制/重复图充数。

### `good`（负样本，不是类别 id）

- `good` 图像**不画任何框**；确认无缺陷后写一个**空 `.txt`**（0 字节）作为显式负样本。
- 空文件只能表示“人工已确认无缺陷”，不能表示“还没标”。未标注图必须没有 `.txt`，
  并在清单里保持 `label_status=unlabelled`。
- 若某张 good 图其实有缺陷，按真实类别画框，并从 good 清单移出；不要保留空标签。

## 3. YOLO 框规则（640×480 原图）

1. **紧贴**缺陷可见外轮廓的轴对齐矩形；四周留白 ≤2 px。
2. **贴边/截断**：框裁到图像边界内；可见部分仍满足最小尺寸才标；在 manifest/QC 记
   `truncated=true`。完全在画面外的不标。
3. **遮挡**：只标可见部分，框紧贴可见轮廓；可见面积 <30% 且类别无法确认时不标，
   记 `skipped_occluded`。
4. **极小缺陷**：任一边 <4 px 或面积 <16 px² 不标，记 `skipped_small`；
   不允许用 1 px 框或整图像素噪声充数。若项目确需微缺陷，先由 Lead 决定提高分辨率。
5. **多个相邻缺陷**：每个独立实例一个框；密集重叠且确实无法分离时才合并，并在 QC
   记 `merged=true`。不得为了“看起来整齐”把多个缺陷框成一个大框。
6. **反光/污渍混淆**：先改变光照/视角复核；仍不能判定时进 `uncertain`，不画框。
7. **坐标**：`0 <= cx,cy <= 1`，`0 < w,h <= 1`；框不得越出图像；保留 6 位小数；
   不使用像素坐标；一行一个框，不写注释以外的额外字段。
8. **禁止整图框**：`w*h >= 0.98` 且中心接近 (0.5,0.5) 的框会被 QA 判为
   `whole_image_box`。真实大缺陷应紧贴可见轮廓，不能拿整图代替。
9. **禁止空框占位**：不要写 `0 0 0 0 0`、`-1 ...` 或空文件来表示“待标”；待标就是没有文件。

## 4. `uncertain` 的裁决流程

当前 4 个待裁决对象（见 `dataset/manifests/uncertain.csv`）：

| 文件 | 现状 | 裁决步骤 | 裁决后的写法 |
| --- | --- | --- | --- |
| `scratch_004.png` | 划痕极不明显，疑似应归 good 或重拍 | 用户/第二人看原图与接触表；确认是否有可见材料去除；必要时重拍 | 有缺陷：按 scratch 画紧框并改 `label_status=labelled`；无缺陷：移入 good，写空标签；仍不确定：保持 `uncertain`，不画框 |
| `good_scratch_006.png` | 右下角红点 | 确认红点是否随视角/光源移动，是否为镜头/激光固定伪影 | 固定伪影：保留 good，空标签，记 `artifact=red_dot`；真实表面缺陷：按 stain 或 scratch 由第二人定类并画框 |
| `good_scratch_009.png` | 同上 | 同上 | 同上 |
| `good_scratch_010.png` | 同上 | 同上 | 同上 |

裁决记录必须写进 `uncertain.csv`（`status` 改为 `confirmed_defect` / `confirmed_good` /
`still_uncertain`，并写 `decided_by`、`decided_at`、`note`）。**本任务不代替用户做裁决。**

## 5. good 负样本策略

两种合法写法，二选一，不能混：

1. **进入训练集**：确认无缺陷 → 写空 `.txt` → 清单 `label_status=labelled`（负样本）。
   训练配置可以把空标签当负样本；QA 用 `--good-list` 显式放行这些空文件。
2. **不进入训练集**：不写 `.txt` → 清单 `label_status=unlabelled` → 训练配置不引用。
   这适合“尚未复核”或“不想引入负样本”的阶段，但**不能**把未标注图当负样本。

`good` 不作为类别 id；`dataset/labelimg/classes.txt` 只有四类，LabelImg 里不要新增
`good` 类别。空标签文件必须是 0 字节或仅空行，不能含框。

## 6. 禁止事项

- 禁止把整图框、全屏框、空框（`0 0 0 0 0`）当人工真值；
- 禁止把模型预标注、自动检测结果、其他工具输出直接当人工标签；预标只能作为起点，
  每个框必须由人确认/修正，并在清单记录 `prelabel_model`；
- 禁止复制其他图片的标签、按文件名猜标签、用合成图/截图/网图补数；
- 禁止把未标注图写成空标签来“凑负样本”；
- 禁止在测试集上调参；禁止用 DRAFT 数据卡报告正式 mAP；
- 禁止修改原始图；标注只写 `.txt`，不覆盖 PNG。

## 7. QA 工具与门禁

工具：`algorithm/scripts/validate_labels.py`。它只读，不修改任何标签。

```powershell
# 当前 68 张、标签目录为空：应 exit 1，并报告 68 个 label_missing
algorithm\.venv\Scripts\python.exe algorithm\scripts\validate_labels.py `
  --images dataset\raw\k230_ov5647\v1_20261130\images `
  --labels dataset\raw\k230_ov5647\v1_20261130\labels `
  --expect-size 640x480 `
  --json  $env:TEMP\t49_labels.json `
  --markdown $env:TEMP\t49_labels.md

# 人工标注完成、确认 good 空标签后（good_files.txt 由标注人维护，一行一个已确认文件名）：
... --empty-policy error --good-list <确认无缺陷清单.txt>
```

检查项：图/标签一一对应、缺标签、孤儿标签、类别 id、归一化范围、越界、空文件、
重复框、整图框、极小框、图像可读性与尺寸。退出码：`0` 无 error；`1` 有 error；
`2` 输入目录错误。JSON/Markdown 均包含统计、问题列表和 verdict。

**门禁**：`validate_labels.py` 必须 `0 error`；`annotate_yolo.py --check` 必须 exit 0；
两者都通过且 T47 的其他条件满足后，才可能讨论冻结。当前运行结果必然是失败，
这不是工具缺陷，而是“尚未人工标注”的铁证。

## 8. 与 T47 的关系

本规范与 QA 工具**不解锁 T47**，也不产生任何训练数据、`dataset.yaml` 或模型。
T47 仍缺：68 张人工框、4 个 uncertain 裁决、stain 补 2 张、`trigger=true` 或 Lead
例外、按 sample/批次整组划分。缺一项就保持 **BLOCKED**。