# 数据工具链与标注格式约定

> 适用：T05（工具验证）、T07（数据集构建）、T08（训练）。所有脚本对 Windows / Linux
> 路径均可用，输出不含时间戳，重复执行结果稳定。

## 1. 数据集目录约定

最终训练集采用 **Ultralytics YOLO split 布局**（`dataset/` 下）：

```text
dataset/
├── dataset.yaml            # path / train / val / test / names（T07 产出，入库）
├── images/
│   ├── train/              # 图片不入库（.gitignore: dataset/**/images/*.jpg|png|bmp）
│   ├── val/
│   └── test/               # 可选，只评不调参
├── labels/
│   ├── train/              # 与图片同相对路径，扩展名 .txt（入库）
│   ├── val/
│   └── test/
├── manifests/              # 数据来源、许可、采集批次、sha256 清单（T07 产出）
└── stats.json              # validate_dataset.py 输出（T07 产出）
```

原始素材放 `dataset/raw/`（不入库），中间格式放 `dataset/processed/`（不入库）。
图片与标签**同名同相对路径**，空 `.txt` 表示已确认无目标的背景图（不是漏标）。

`dataset.yaml` 示例（类别顺序全项目唯一，改动需在报告与 T08 训练配置中同步）：

```yaml
path: dataset
train: images/train
val: images/val
nc: 3
names: {0: crack, 1: scratch, 2: dent}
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
python algorithm/scripts/validate_dataset.py --images-dir out/images --labels-dir out/labels --classes "a,b"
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
类别分布、重复组与全部错误明细，供 T07 的 `stats.md` 引用。

## 4. 数据卫生规则

1. 划分前先按 **采集批次/场景** 分组，再做 70/20/10 划分，禁止同图跨 split（校验器兜底）。
2. 测试集只评不调参；调参只用 train/val（`PROJECT_PLAN.md` 指标口径）。
3. 公开数据集必须登记来源 URL、许可、下载日期与原始 sha256，写入
   `dataset/manifests/sources.md`；许可不明的不入库、不训练。
4. 图片不入库；标签、划分清单、统计与 manifest 入库。大文件走 Git LFS 或外部存储，
   在 manifest 记录路径/大小/sha256。