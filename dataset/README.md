# dataset/ — 工业视觉缺陷检测数据集

> 负责人：algorithm_agent　｜　构建任务：T07（依赖 T05 工具链；触发采集 t35→t36→t37）

## 当前状态（2026-11-30）

| 项目 | 状态 |
| --- | --- |
| 触发采集（t36/t37） | **未完成**，尚无“一触发一图”的实机样张 |
| 当前样本 | **20 张 K230 手动采集**：scratch 10 + good 10；`trigger=false` |
| 最终数据集 | **BLOCKED** — 不冻结、不用于训练 |
| 已交付 | 目录/标注规范、标注工具、manifest、确定性划分、校验器、数据卡（DRAFT） |
| 标签状态 | good 10 张空标签（负样本）；scratch 10 张待标注；框总数 0 |
| 类别覆盖 | scratch/good 有；dent/crack/stain 均为 0 |
| 非触发数据 | 只允许放 `dataset/raw/non_trigger/`，不得进入最终训练集 |

当前 20 张图的来源、划分与限制见 [`DATA_CARD.md`](DATA_CARD.md)（`DRAFT — NOT FOR TRAINING`）。
原因与解阻路径见 `docs/algorithm/reports/2026-11-27_T07_dataset_BLOCKED.md` 和
`docs/algorithm/reports/2026-11-30_T07_dataset_v0.md`。在 t36 完成并用触发图片重建之前，
`dataset/DATA_CARD.md` 只能是 `DRAFT — NOT FOR TRAINING`。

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