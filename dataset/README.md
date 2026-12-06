# dataset/ — 工业视觉缺陷检测数据集

> 负责人：algorithm_agent　｜　构建任务：T07（依赖 T05 工具链；触发采集 t35→t36→t37）

## 当前状态（2026-11-30，v1 数据 intake）

| 项目 | 状态 |
| --- | --- |
| 触发采集（t36/t37） | **未完成**，尚无“一触发一图”的实机样张 |
| 用户交付 | **80 张 K230 手动采集 PNG**（8 目录 × 10） |
| 去重后采用 | **68 张**：scratch 10、dent 10、crack 10、stain 8、good 30 |
| 排除 | 12 张：`stain_good` 10 张与 `crack_good` 逐字节相同（错拷）；stain_009/010 为重复帧 |
| 最终数据集 | **BLOCKED** — 不冻结、不用于训练；全部 `trigger=false` |
| 已交付 | 统一 good 目录、manifest（含 split/label_status）、排除清单、确定性划分计划、标注队列、LabelImg 模板、数据卡（DRAFT） |
| 标签状态 | **64 张 `unlabelled` + 4 张 `uncertain`**；框总数 0；不把未标注图当空标签负样本 |
| 类别覆盖 | 四类都有样本，但 stain 仅 8 张（缺口 2）；dent/crack/stain 视觉复核未完成 |
| 非触发数据 | 本批全部 `trigger=false`，只用于工具链/标注试点/划分计划 |

当前 68 张的清单、划分与限制见 [`DATA_CARD.md`](DATA_CARD.md)
（`DRAFT — NOT FOR TRAINING`）。原始盘点和去除原因见
`docs/algorithm/reports/2026-11-30_T07_dataset_v1_intake.md`、`manifests/excluded_v1.csv`；
历史 v0 见 `docs/algorithm/reports/2026-11-30_T07_dataset_v0.md`。
在 t36 完成并用触发图片重建之前，`dataset/DATA_CARD.md` 只能是
`DRAFT — NOT FOR TRAINING`。

## 目录约定

```text
dataset/
├── raw/                       # 原始素材（不入库）
│   ├── k230_ov5647/<batch>/   # 触发采集：images/ + labels/ + manifest.csv
│   └── non_trigger/           # 连续帧/调试帧（不入最终数据集）
├── processed/                 # 转换中间产物（不入库）
├── images/{train,val,test}/   # 训练图片（不入库）
├── labels/{train,val,test}/   # YOLO 标签（入库），与 images 同相对路径
├── splits/                    # train/val/test.txt + assignments.csv（入库）
├── annotation_queue.csv       # 标注顺序/状态/优先级（入库）
├── labelimg/                  # classes.txt + README，不含标签（入库）
├── manifests/                 # 来源、许可、批次、sha256、build.json（入库）
├── dataset.yaml               # path/train/val/test/nc/names（入库）
├── stats.json                 # validate_dataset.py 输出（入库）
├── DATA_CARD.md               # 数据卡（构建时生成）
├── ANNOTATION_GUIDE.md        # 标注规范（入库）
└── README.md
```

## 硬性规则

1. 类别顺序全项目唯一：`0 scratch`、`1 dent`、`2 crack`、`3 stain`；以 `dataset.yaml`
   的 `names` 为准，转换与训练必须显式引用。标注细则见 `ANNOTATION_GUIDE.md`。
2. **最终数据必须是触发采集**：产品进入检测区触发一次、采集一张；连续帧/连拍不得作为
   最终训练集。每条采集记录必须带 `trigger=true` 与 `trigger_id`。
3. 同一 `batch` 整组进入同一 split；同一图片（sha256）不得跨 split；随机种子固定
   （`20261124`）并记录在 `splits/assignments.csv` 与 `manifests/build.json`。
4. 测试集只评不调参；验证集用于选模型与阈值。
5. 公开数据必须记录来源 URL、许可、下载日期、原始 sha256；许可不明不使用；混入公开
   数据需要 Lead 明确批准并在报告中单列。
6. 图片、原始数据不入库；标签、划分、统计、manifest 入库。大文件用 Git LFS 或外部
   存储，在 manifest 中记录路径、大小与 sha256。

## 标注前队列（v1，不生成标签）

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
```

这条链只产生清单/划分/队列/LabelImg 模板，**不写任何 `.txt` 标签**；空标签不能当作
“已标注负样本”。

## 构建（t36 完成后）

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm\scripts\split_dataset.py `
  --images dataset\raw\k230_ov5647\batch01\images `
  --labels dataset\raw\k230_ov5647\batch01\labels `
  --manifest dataset\raw\k230_ov5647\batch01\manifest.csv `
  --out dataset --require-trigger --freeze --qc-pass `
  --qc-note "10% 双人标注，抽样错误率 ≤5%"
```

未接 t36 的本地演练可去掉 `--freeze --qc-pass`，但数据卡会保持
`DRAFT — NOT FOR TRAINING`；演练不得作为数据集冻结证据。

工具与格式细节见 [`algorithm/docs/data_toolchain.md`](../algorithm/docs/data_toolchain.md)；
环境与依赖见 [`algorithm/docs/env_report.md`](../algorithm/docs/env_report.md)；
采集 manifest 规范见 [`manifests/README.md`](manifests/README.md)。