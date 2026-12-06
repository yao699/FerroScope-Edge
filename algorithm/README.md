# algorithm/ — 训练环境、数据工具链与模型

> 负责人：algorithm_agent　｜　任务：T05（环境）、T07（数据）、T08（训练/导出）、T21（对比分析）

## 1. 目录

```text
algorithm/
├── requirements/
│   ├── requirements.in              # 直接依赖（人工维护）
│   ├── requirements-lock.txt        # 全量锁定（CUDA 12.4，主方案）
│   └── requirements-cpu-lock.txt    # 全量锁定（纯 CPU 回退方案）
├── scripts/
│   ├── setup_env.ps1                # 一键建 venv + 安装锁定依赖 + smoke test
│   ├── smoke_test.py                # 环境/ONNX/数据工具链冒烟测试
│   ├── convert_annotations.py       # COCO / VOC → YOLO，YOLO → COCO
│   ├── validate_dataset.py          # 数据校验、划分泄漏检测、统计
│   ├── annotate_yolo.py             # 人工画框 / 标签审计（无框不臆造）
│   ├── split_manifest.py            # 标注前按 manifest 做 70/20/10 分组划分计划
│   ├── prepare_annotation.py        # 写入 split/label_status + 队列 + LabelImg 模板
│   └── split_dataset.py             # T07：确定性分组划分 + 触发/许可门 + 数据卡
├── tests/
│   ├── test_datatools.py            # 转换器与校验器单元测试（pytest）
│   ├── test_manifest_split.py       # 标注工具 + manifest 划分计划测试
│   ├── test_prepare_annotation.py   # 队列/状态/LabelImg 模板测试
│   └── test_split_dataset.py        # 划分构建器单元测试（合成夹具，无需实机图）
├── docs/
│   ├── env_report.md                # T05 环境核验报告（版本、GPU、ONNX、限制）
│   └── data_toolchain.md            # 标注格式、目录约定与工具用法
└── README.md
```

## 2. 一键安装

```powershell
# 主方案：CUDA 12.4（RTX 4060 Laptop 8 GB，驱动 560.94）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1
# 装有 PowerShell 7 时等价：pwsh -File algorithm/scripts/setup_env.ps1

# 纯 CPU 回退（无 GPU 机器 / 复现 CPU 路径；默认 venv 为 algorithm/.venv-cpu）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1 -CpuOnly

# 重建环境（会校验目标路径后删除 algorithm/.venv）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1 -Recreate
```

脚本优先使用 `uv`，没有 `uv` 时回退 `python -m venv` + `pip`；安装完成后自动执行
`smoke_test.py`（`-NoSmoke` 可跳过）。`-CpuOnly` 使用 `requirements-cpu-lock.txt`
并默认落在 `algorithm/.venv-cpu`，可与 CUDA 环境共存。Windows 手动等价命令：

```powershell
uv venv algorithm\.venv --python 3.12 --seed
uv pip install --python algorithm\.venv\Scripts\python.exe --link-mode=copy `
  --extra-index-url https://download.pytorch.org/whl/cu124 `
  -r algorithm\requirements\requirements-lock.txt
algorithm\.venv\Scripts\python.exe algorithm\scripts\smoke_test.py
```

## 3. 常用命令

```powershell
$py = "algorithm\.venv\Scripts\python.exe"

# 冒烟测试（可 --skip-ultralytics 离线运行）
& $py algorithm\scripts\smoke_test.py --report algorithm\artifacts\smoke_test_report.json

# 单元测试
& $py -m pytest algorithm\tests -q

# COCO → YOLO（类别顺序必须显式给出，避免按 id 排序造成的类别语义漂移）
& $py algorithm\scripts\convert_annotations.py coco2yolo `
  --annotations dataset\raw\coco\instances.json --images dataset\raw\images `
  --classes "scratch,dent,crack,stain" --copy-images copy --out dataset\processed\yolo

# Pascal VOC → YOLO
& $py algorithm\scripts\convert_annotations.py voc2yolo `
  --annotations dataset\raw\voc --images dataset\raw\images `
  --classes "scratch,dent,crack,stain" --copy-images copy --out dataset\processed\yolo

# YOLO → COCO（交付/复核用）
& $py algorithm\scripts\convert_annotations.py yolo2coco `
  --images dataset\processed\yolo\images --labels dataset\processed\yolo\labels `
  --classes "scratch,dent,crack,stain" --out dataset\processed\review.json

# 数据校验（split 布局 + 类别名，输出机器可读 JSON）
& $py algorithm\scripts\validate_dataset.py --root dataset --splits train,val,test `
  --data dataset\dataset.yaml --json dataset\stats.json

# 标注审计（68 张未画框时 exit 1，作为“尚未标注”门禁）
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\v1_20261130\images `
  --labels dataset\raw\k230_ov5647\v1_20261130\labels --summary

# 标注前的划分计划（不复制图片、不写标签）
& $py algorithm\scripts\split_manifest.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --out dataset\splits --label-status unlabelled

# 写回 split/label_status，生成标注队列 + LabelImg 模板（仍不写标签）
& $py algorithm\scripts\prepare_annotation.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --assignments dataset\splits\assignments.csv `
  --out-manifest dataset\manifests\k230_80_v1.csv `
  --queue dataset\annotation_queue.csv --labelimg-dir dataset\labelimg `
  --uncertain "scratch_004.png,good_scratch_006.png,good_scratch_009.png,good_scratch_010.png"

# T07 划分构建（t36 触发采集完成后使用；未冻结时数据卡为 DRAFT）
& $py algorithm\scripts\split_dataset.py `
  --images dataset\raw\k230_ov5647\batch01\images `
  --labels dataset\raw\k230_ov5647\batch01\labels `
  --manifest dataset\raw\k230_ov5647\batch01\manifest.csv `
  --out dataset --require-trigger --freeze --qc-pass
```

## 4. 约定

- **Python 3.12**（uv 管理），不使用 ESP-IDF 自带的 Python 3.11 解释器建环境。
- 依赖只通过 `requirements-lock.txt` / `requirements-cpu-lock.txt` 安装；
  改依赖先改 `requirements.in`，重装后重新生成 lock，并在报告中说明原因。
- 训练/导出产物、`.venv`、数据集图片一律不入库（见根 `.gitignore` 与本目录 `.gitignore`）；
  模型交付物走 manifest + 外部存储（T08 定义）。
- 随机种子固定（smoke test 用 `20261124`）；训练脚本的种子在 T08 落实。
- 类别顺序全项目唯一：`0 scratch`、`1 dent`、`2 crack`、`3 stain`，写进
  `dataset/dataset.yaml` 的 `names`，转换时必须显式传入。