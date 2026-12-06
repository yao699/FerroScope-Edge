# T08 — 轻量目标检测 v1 baseline（YOLO11n @ 320）

> **BASELINE ONLY**：本目录训练结果仅用于验证“数据 → 训练 → ONNX → 量化/部署”链路。
> 数据为 68 张手工采集 K230 图（stain 仅 8 张、全部 `trigger=false`、无 `sample_id`），
> **不是最终数据集，也不是最终精度，不能替代 T47 冻结门或 T11 部署验收**。

## 1. 选型

| 候选 | 参数量/量级 | 选择判断 |
| --- | --- | --- |
| **YOLO11n** | 2.60 M（fused），6.4 GFLOPs @320 | **选用**：Ultralytics 原生最小检测模型，COCO 预训练可用；T05 已验证 opset 12 / [1,3,320,320] 导出与 ORT 加载；单栈依赖，便于 T11 量化 |
| YOLOv8n | ~3.2 M | 同类但更旧，相对 YOLO11n 无明显精度/体积优势，不额外引入 |
| NanoDet-Plus | ~1 M 级 | 更轻，但需要额外框架/导出链路；当前 68 张数据不足以体现其优势，部署工具链未在本项目验证 |

选型目标不是追求 SOTA，而是给 K230/ESP32-P4 对比提供**可复现、可导出、可量化**的同一基线。
实际边缘延迟/内存以 T11 量化后实测为准，本文 PC 数字不能直接外推。

## 2. 数据与划分

- 源数据：`dataset/raw/k230_ov5647/v1_20261130/`（68 张 640×480 PNG；38 框 + 30 张 good 空标签）。
- 划分：`dataset/splits/{train,val,test}.txt`，seed `20261124`，70/20/10：
  - train 47（26 框 + 21 good）
  - val 14（8 框 + 6 good）
  - test 7（4 框 + 3 good）
- 68 个唯一 SHA-256；`cross_split_hash_count=0`。但 `split_group` 是逐图 stem，**不能排除同试样多角度泄漏**。
- `prepare_dataset.py` 以硬链接构建 `algorithm/artifacts/t08_dataset/` 标准 YOLO 布局，源 `dataset/` 不变；不复制图片跨 split。

## 3. 训练

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm/train/prepare_dataset.py
& $py algorithm/train/train.py --config algorithm/train/configs/t08_yolo11n_320.yaml
```

- YOLO11n 预训练 `algorithm/train/weights/yolo11n.pt`（COCO，5.4 MB）。
- imgsz 320、batch 16、workers 0、seed 20261124、deterministic、AMP、AdamW、cos_lr、patience 60。
- 输出：`algorithm/train/runs/t08_yolo11n_320_e300/`（`results.csv`、`results.png`、混淆矩阵、PR/F1 曲线、`weights/best.pt`、`last.pt`、`run_meta.json`）。

## 4. 评估与导出

```powershell
# 调参阶段只跑 val
& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --skip-export
# 选定 checkpoint 后，一次性跑 test + 导出 + 时延
& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --with-test --write-md
```

- 指标：`algorithm/train/metrics.md`、`runs/.../metrics_all.json`、`metrics_val.json`、`metrics_test.json`。
- 导出：`algorithm/train/exports/t08_yolo11n_320.onnx`（opset 12、静态 [1,3,320,320]，SHA-256 见 metrics）。
- 时延：ONNX Runtime CPU（50 次，预热 10 次）+ torch CUDA raw forward；均不含前后处理/NMS。

## 5. 已知限制

1. 68 张、单一批次、手工采集，非 t36 触发采集；不能作为最终数据/产线泛化证据。
2. stain 8 张；val/test 每类仅 1–2 个实例，mAP 置信区间很宽。
3. 无试样/批次 ID，同试样多角度可能跨 split；`scratch_004`、红点图仍 uncertain。
4. 标签由人工提供；T47 仍为 failed/BLOCKED，未完成 10% 双人复核。
5. 测试集只在最终 checkpoint 上评估一次；若后续继续调参，必须重新留出或明确标注泄漏。

## 6. 相关

- 数据卡：`dataset/DATA_CARD.md`（DRAFT）
- 冻结门：`dataset/FREEZE_GATE.md`（BLOCKED）
- 报告：`docs/algorithm/reports/2026-12-01_T08_baseline_training.md`
- 环境：`algorithm/docs/env_report.md`（T05）