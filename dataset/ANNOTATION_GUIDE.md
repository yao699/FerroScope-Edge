# 数据集标注规范（四类工业表面缺陷）

> 适用：T07 数据集构建、T08 训练、T20 评测。类别顺序全项目唯一：
> `0 scratch`、`1 dent`、`2 crack`、`3 stain`（与根 `README.md` 一致）。
> 标注格式：Ultralytics YOLO（每图一个同名 `.txt`，每行
> `class_id cx cy w h`，坐标归一化到 `[0,1]`）。
>
> **触发采集约束（2026-11-27 新增）**：最终训练/验证/测试集只能来自
> “产品进入检测区 → 光电传感器触发一次 → 采集一张”的图像；连续帧/录像抽帧
> 只能作为临时调试数据，目录与 manifest 必须标 `trigger=false`，不得进入最终划分。
> 在 t36 触发采集完成前，本规范用于准备与试标，不代表数据集已冻结。
>
> **当前批次（2026-11-30，v1-draft）**：用户交付 80 张 K230 640×480 PNG；逐字节去重后
> 采用 68 张（scratch 10、dent 10、crack 10、stain 8、good 30），排除 10 张
> `stain_good` 错拷和 2 张 stain 重复帧。全部为手动采集、`trigger=false`；
> **68 张均未标注**，不把未标注图当空标签负样本。它只用于验证工具链、标注试点与
> 划分计划，不是最终数据集。明细见 `dataset/DATA_CARD.md` 和
> `dataset/manifests/excluded_v1.csv`。`scratch_004` 疑似无缺陷，待用户确认后再画框。

## 1. 类别定义与边界

| id | 名称 | 中文 | 判据 | 不标的情况 |
|---|---|---|---|---|
| 0 | `scratch` | 划痕 | 表面线状材料去除/擦伤，通常细长、有方向性，可见底部或颜色变化 | 正常加工纹理、刀纹、反光条、灰尘、指纹 |
| 1 | `dent` | 凹坑 | 局部塑性凹陷/压痕，边缘有变形或阴影，轮廓近似闭合 | 平面上的污点、光照暗斑、凸起（凸起不属四类） |
| 2 | `crack` | 裂纹 | 材料开裂，边缘锐利、可能分支/延伸，长度通常大于宽度数倍 | 划痕（无开口）、涂层龟裂若仅在涂层且无材料开裂需与 Lead 确认 |
| 3 | `stain` | 污渍 | 表面附着物/变色区域（油、锈、水渍、墨迹），边界较模糊，无材料去除 | 反光、阴影、正常氧化色、标签/印刷图案 |

判定优先级：`crack` > `dent` > `scratch` > `stain`。同一区域同时满足多类时，
按优先级标一类，并在 QC 记录中写明；不得为同一缺陷重复标多个类别框。
跨类不确定（如划痕 vs 裂纹）→ 进入 `uncertain` 复核清单，由第二人裁决，
不得凭猜测写入训练标签。

## 2. 框的规则

1. **紧贴**缺陷可见外轮廓的轴对齐矩形；四周留白不超过 2 px（按原图 640×480 计）。
2. 包含缺陷整体；分支裂纹用一个框包住整个连通裂纹网络，独立裂纹分别成框。
3. 缺陷被图像边界截断时，框裁到边界内，但必须在 manifest 标 `truncated=true`；
   可见部分小于最小尺寸（见下）则不标，记 `skipped_small`。
4. 最小框：任一边 ≥4 px 且面积 ≥16 px²（640×480 原图）。更小的点状缺陷不标，
   避免把噪声当目标；若项目需要微缺陷，先由 Lead 决定是否提高采集分辨率。
5. 遮挡：只标可见部分，框仍紧贴可见轮廓；可见面积 <30% 且类别无法确认时不标。
6. 一图多个同类缺陷：每个独立实例一个框；密集重叠且无法分离时合并为一个框，
   在 QC 记录 `merged=true`。
7. 坐标保留 6 位小数；`w/h > 0`；框不得越出 `[0,1]`；不使用像素坐标。
8. 空标签文件表示“已确认无缺陷”的背景图，必须由标注人显式确认；未标注的图
   不得用空文件冒充。

## 3. 文件与目录

原始触发采集批次放在（不入库）：

```text
dataset/raw/k230_ov5647/<batch_id>/
├── images/<batch_id>__<seq:04d>__t<seq:04d>.jpg
├── labels/<batch_id>__<seq:04d>__t<seq:04d>.txt
└── manifest.csv
```

- `<batch_id>`：`YYYYMMDD_<scene>_<light>`，例如 `20261201_plateA_top`；同一批次
  同一场景/光照/试样，便于按组划分。
- 文件名不得含空格/中文；`t<seq>` 与触发序号一致，便于追溯“一次触发一张”。
- `manifest.csv` 必填列：
  `file,batch,scene,trigger,trigger_id,captured_at,width,height,exposure_us,gain_db,source,license,url,annotator,reviewed`。
  其中 `trigger` 必须是 `true/false`；`source` 为 `k230_ov5647` 或公开数据集 id；
  公开数据必须填 `license` 与 `url`，否则拒绝入库。
- 连续帧/录像抽帧放 `dataset/raw/non_trigger/`，manifest 标 `trigger=false`；
  构建脚本在 `--require-trigger` 下会拒绝这些行。
- v1 把 30 张唯一 good 图统一到 `k230/datasets/raw/good/`（硬链接，不复制字节）：
  `good_scratch_001..010`、`good_dent_001..010`、`good_crack_001..010`。
  `stain_good/` 的 10 张与 `crack_good/` 逐字节相同，已整体排除，不得改名后混入。

## 4. 标注流程与质量门

1. **预标**：可用模型预标加速，但每个框必须人工确认/修正；预标模型版本写入
   manifest 的 `prelabel_model` 列（可空）。
2. **一标**：按第 2 节规则画框；不确定项写入 `dataset/manifests/uncertain.csv`
   （`file,reason,annotator`），不写入标签。没有人工框的图在 manifest 标
   `label_status=unlabelled`；待裁决图标 `uncertain`，不得用空框/整图框冒充标签。
   标注按 `dataset/annotation_queue.csv` 顺序进行，`priority=review` 的先裁决。
3. **模板**：LabelImg 选 YOLO 格式，`classes.txt` 取自 `dataset/labelimg/classes.txt`
   （`scratch,dent,crack,stain`，`good` 不是画框类别）；该目录不预置任何标签。
4. **二核**：随机抽 10% 图片由第二人复核；类别/框 IoU<0.5 视为不一致，进入裁决。
5. **全检**：`validate_dataset.py` 必须 0 error；`split_leakage=0`。
6. **抽查**：按 `PROJECT_PLAN.md` 要求随机抽 5% 图片人工检查，错误率 ≤5%。
   错误率 = 错标/漏标图片数 ÷ 抽查图片数；记录到数据卡。
7. **冻结**：只有 t36 触发采集完成、`--require-trigger --freeze --qc-pass` 通过、抽查达标后，
   才能把数据卡状态改为 `FROZEN` 并交给 T08。

## 5. 划分规则

- 先按 `batch_id`（采集批次/场景/光照/试样）分组，再按组做 70/20/10 划分；
  同一批次（含同一试样的不同帧）只能落在一个 split。
- v1 例外：用户交付的 80 张没有试样/工位 ID，`split_group` 只能设为单张图；
  因此当前划分只能保证 **SHA-256 逐字节重复不跨 split**，不能排除同一试样不同角度
  的泄漏。冻结前必须补 sample ID，或改按真实批次整组重划。
- 固定随机种子 `20261124`；划分脚本输出 `splits/assignments.csv` 记录
  `split,group,file,sha256,trigger,source,batch,scene,width,height`，任何人可复现。
- 测试集只评不调参；验证集用于选模型/阈值。测试集冻结后不得再改标签，
  除非走 Lead 批准的修订并重新版本化数据卡。
- 任何 SHA-256 相同的图片不得跨 split；重复图在构建阶段直接报错，不静默去重。

## 6. 公开数据（如获批准）

任务当前限定“仅 K230 图像”。若 Lead 按 `PROJECT_PLAN.md:157` 书面批准公开数据补充：

- 在 `dataset/manifests/sources.md` 登记 `source_id,url,license,license_url,downloaded_at,sha256,local_path`；
- 许可不明/禁止商用的数据不得入库；
- 转换到 YOLO 时显式给出类别映射，不得重排四类顺序；
- 公开数据与 K230 实拍数据在 manifest 中分开 `source`，数据卡分别统计；
- 不得把公开数据宣称为 K230 实拍证据。

## 7. 禁止事项

- 不用合成图、截图、网图、其他板卡图片冒充 K230 采集；
- 不用连续帧/录像抽帧冒充触发采集；
- 不伪造标签、不复制标签、不把未标注图当背景图；
- 不在测试集上调参；不把 `DRAFT` 数据卡用于正式训练结论。