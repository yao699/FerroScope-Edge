# dataset/ — 工业视觉缺陷检测数据集

> 负责人：algorithm_agent　｜　构建任务：T07（依赖 T05 工具链、T04/T06 采图）

## 目录约定（T07 落地）

```text
dataset/
├── raw/                  # 原始素材（不入库）：自采图、公开数据集解压结果
├── processed/            # 转换中间产物（不入库）：YOLO 标签、裁剪图
├── images/{train,val,test}/   # 训练用图片（不入库，.gitignore 已排除常见图片后缀）
├── labels/{train,val,test}/   # YOLO 标签（入库），与 images 同相对路径
├── splits/               # 划分清单（入库，含随机种子与分组依据）
├── manifests/            # 来源、许可、采集批次、sha256（入库）
├── dataset.yaml          # 训练配置：path/train/val/nc/names（入库）
└── stats.json            # validate_dataset.py 输出（入库）
```

## 硬性规则

1. 类别顺序全项目唯一，以 `dataset.yaml` 的 `names` 为准；转换与训练必须显式引用。
2. 同一图片不得跨 split（按 sha256 检测）；划分按采集批次/场景分组，随机种子固定并记录。
3. 测试集只评不调参；验证集用于选模型与阈值。
4. 公开数据必须记录来源 URL、许可、下载日期、原始 sha256；许可不明不使用。
5. 图片、原始数据不入库；标签、划分、统计、manifest 入库。大文件用 Git LFS 或外部存储，
   在 manifest 中记录路径、大小与 sha256。

工具与格式细节见 [`algorithm/docs/data_toolchain.md`](../algorithm/docs/data_toolchain.md)；
环境与依赖见 [`algorithm/docs/env_report.md`](../algorithm/docs/env_report.md)。