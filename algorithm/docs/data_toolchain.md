# 数据工具链与标注格式约定

> 适用：T05（工具验证）、T07（数据集构建）、T08（训练）。所有脚本对 Windows / Linux
> 路径均可用，输出不含时间戳，重复执行结果稳定。

## 1. 数据集目录约定

最终训练集采用 **Ultralytics YOLO split 布局**（`dataset/` 下）：

```text
dataset/
├── images/
│   ├── train/              # 图片不入库（.gitignore: dataset/**/images/*.jpg|png|bmp）
│   ├── val/
│   └── test/               # 只评不调参
├── labels/
│   ├── train/              # 与图片同相对路径，扩展名 .txt（入库）
│   ├── val/
│   └── test/
├── splits/                 # train/val/test.txt + assignments.csv（T07 产出，入库）
├── manifests/              # 来源、许可、采集批次、sha256 清单（T07 产出）
├── dataset.yaml            # path / train / val / test / names（T07 产出，入库）
├── stats.json              # validate_dataset.py 输出（T07 产出）
└── DATA_CARD.md            # 数据卡；未冻结时显式标注 DRAFT — NOT FOR TRAINING
```

原始素材放 `dataset/raw/`（不入库），中间格式放 `dataset/processed/`（不入库）。
图片与标签**同名同相对路径**，空 `.txt` 表示已确认无目标的背景图（不是漏标）。
**最终数据必须来自 t36 触发采集（产品进入检测区一次、采集一张）**；连续帧只能进
`dataset/raw/non_trigger/`，不得作为最终训练集。

`dataset.yaml` 示例（类别顺序全项目唯一，改动需在报告与 T08 训练配置中同步）：

```yaml
path: dataset
train: images/train
val: images/val
test: images/test
nc: 4
names: {0: scratch, 1: dent, 2: crack, 3: stain}
```

## 2. `convert_annotations.py`

| 方向 | 命令 | 说明 |
| --- | --- | --- |
| COCO → YOLO | `coco2yolo --annotations instances.json --images IMG --classes "a,b" --out DIR` | 按 `--classes` 顺序映射类别；越界框裁剪并计数；退化框跳过；每张图都写标签（含空文件） |
| VOC → YOLO | `voc2yolo --annotations XML_DIR --images IMG --classes "a,b" --out DIR` | 未给 `--classes` 时按名称字典序推断，仅用于快速冒烟，正式转换必须显式给 |
| YOLO → COCO | `yolo2coco --images IMG --labels LBL --classes "a,b" --out out.json` | 用于复核/交付；缺标签或坏行计入 `skipped` |

输出目录包含 `labels/`、可选 `images/`（`--copy-images copy|hardlink`）、`data.yaml`
与 `conversion_report.json`（输入、类别、图片/框数、空图数、跳过的框及原因）。
`--overwrite` 才允许写入非空目录，避免误覆盖已标注数据。

## 3. `validate_dataset.py`

```powershell
python algorithm/scripts/validate_dataset.py --root dataset --splits train,val `
  --data dataset/dataset.yaml --json dataset/stats.json
# 单目录（转换器输出）：
python algorithm/scripts/validate_dataset.py --images-dir out/images --labels-dir out/labels --names "a,b"
```

检查项与错误码：

| 错误码 | 含义 |
| --- | --- |
| `label_missing` / `label_orphan` | 图片无标签 / 标签无图片 |
| `image_unreadable` | PIL 无法解码或校验失败 |
| `label_fields` / `label_number` / `label_class` | 行不是 5 字段 / 非数字 / 类别 id 非整数 |
| `class_out_of_range` / `class_negative` | 类别 id 超出 `names` 范围 |
| `box_degenerate` / `box_center` / `box_size` / `box_outside` | 宽高 ≤0 / 中心越界 / 宽高 >1 / 框越出图像 |
| `label_nonfinite` | NaN 或 Inf 坐标 |
| `split_leakage` | 同一图片（SHA-256）出现在不同 split —— **训练前必须为 0** |
| `split_missing` | split 无图片 |

警告（不阻塞）：`duplicate_image`（同 split 内重复）、`class_empty`（类别无实例）、
`names_missing`（未提供类别名，按标签推断）。

退出码：`0` 无错误（可有警告），`1` 有错误。`--json` 输出含每 split 图片/框/空标签数、
类别分布、重复组与全部错误明细，供 T07 的 `stats.json` 与数据卡引用。

## 4. `split_dataset.py`（T07 划分构建器）

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm\scripts\split_dataset.py `
  --images dataset\raw\k230_ov5647\batch01\images `
  --labels dataset\raw\k230_ov5647\batch01\labels `
  --manifest dataset\raw\k230_ov5647\batch01\manifest.csv `
  --out dataset --require-trigger --freeze --qc-pass `
  --qc-note "10% 双人标注，抽样错误率 2%"
```

- **分组**：按 manifest 的 `batch` 整组进出，默认 `70/20/10`，`--seed 20261124`；
  同一 `batch` 不允许映射多个 `scene`。
- **防泄漏**：输入阶段拒绝任何重复 SHA-256；输出后再跑 `validate_dataset.validate`
  （`split_leakage` 必须为 0）。
- **触发门**：`--require-trigger` 拒绝 `trigger=false`；最终冻结必须
  `--require-trigger --freeze --qc-pass` 同时满足，否则数据卡保持
  `DRAFT — NOT FOR TRAINING`。t36 未完成前不得冻结。
- **元数据门**：非 `k230_ov5647` 来源必须有 `license` + `url`；缺 manifest 行直接报错
  （`--allow-missing-metadata` 只用于本地演练，不得用于交付）。
- **输出**：`images/<split>`、`labels/<split>`、`splits/{train,val,test}.txt`、
  `splits/assignments.csv`、`dataset.yaml`、`stats.json`、`manifests/build.json`、
  `DATA_CARD.md`；`--overwrite` 只清理生成物，不动 `manifests/sources.md` 与文档。
- 退出码：`0` 构建并校验通过；`1` 校验有错误；`2` 输入/门禁错误。

## 5. `annotate_yolo.py`（人工画框与审计）

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
# 只审计：缺标签/坏标签会 exit 1，不开窗口
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\batch_20261129_30_manual\images `
  --labels dataset\raw\k230_ov5647\batch_20261129_30_manual\labels `
  --summary

# 交互画框（需要桌面；0..3 选类，拖动鼠标画框，n 保存下一张，k 跳过，q 退出）
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\batch_20261129_30_manual\images `
  --labels dataset\raw\k230_ov5647\batch_20261129_30_manual\labels `
  --filter scratch --start scratch_001.png
```

- 空 `.txt` 表示**确认负样本**，不是漏标；工具在保存空标签时会打印警告。
- `--check` 在存在 `unlabeled` 或 `invalid` 时 exit 1；`--summary` 输出
  `images/labeled/unlabeled/empty_labels/boxes_by_class/invalid`。
- 路径含中文时使用 `numpy.fromfile + cv2.imdecode` 读取，避免 Windows `cv2.imread` 的
  非 ASCII 路径问题。
- 画框规则见 `dataset/ANNOTATION_GUIDE.md`；当前 20 张图中 good 10 张为空标签，
  scratch 10 张待标注。

## 6. `split_manifest.py`（标注前划分计划）

```powershell
& $py algorithm\scripts\split_manifest.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --out dataset\splits --label-status unlabelled
```

- 输入 manifest 必须有 `file,class,width,height,sha256,split_group`；`class` 允许
  `scratch|dent|crack|stain|good`（`good` 仅作负样本，不写入 `dataset.yaml` 的 `names`）。
- 按 `split_group` 整组划分并按类别分层，默认 `70/20/10`，`--seed 20261124`；
  一组只能含一个类别；重复 `file` 或 `sha256` 直接拒绝。
- 输出 `train.txt/val.txt/test.txt`（行格式 `images/<file>`）、`assignments.csv`、
  `split_manifest.json`；不复制图片、不写标签，可在标注进行中使用。
- `--label-status` 不是 `complete` 时，`split_manifest.json` 会写
  `label_status is not complete` 警告；无 `trigger=true` 时再写一条
  “not a final dataset”警告。`--check` 只校验，`--dry-run` 打印摘要。
- 该脚本只决定“哪张图进哪个 split”；真正生成 `dataset.yaml/stats.json/DATA_CARD.md`
  仍由 `split_dataset.py` 在标签齐备后执行。

### 6.1 `prepare_annotation.py`（回写状态 + 队列 + LabelImg 模板）

```powershell
& $py algorithm\scripts\prepare_annotation.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --assignments dataset\splits\assignments.csv `
  --out-manifest dataset\manifests\k230_80_v1.csv `
  --queue dataset\annotation_queue.csv --labelimg-dir dataset\labelimg `
  --uncertain "scratch_004.png,good_scratch_006.png,good_scratch_009.png,good_scratch_010.png"
```

- 读取 manifest 与 `assignments.csv`，给每行写 `split` 与 `label_status`；
  `--uncertain` 中的文件标 `uncertain`，其余标 `unlabelled`。
- 生成 `annotation_queue.csv`（顺序、优先级、图片路径、备注）和
  `labelimg/classes.txt`；`good` 不是画框类别。
- **不写任何 `.txt` 标签**；空标签/整图框不能当作已标注。缺行/重复/未知文件直接 exit 2。

## 7. 数据卫生规则

1. 划分前先按 **采集批次/场景** 分组，再做 70/20/10 划分，禁止同图跨 split（校验器兜底）。
2. 测试集只评不调参；调参只用 train/val（`PROJECT_PLAN.md` 指标口径）。
3. 公开数据集必须登记来源 URL、许可、下载日期与原始 sha256，写入
   `dataset/manifests/sources.md`；许可不明的不入库、不训练。
4. 图片不入库；标签、划分清单、统计与 manifest 入库。大文件走 Git LFS 或外部存储，
   在 manifest 记录路径/大小/sha256。