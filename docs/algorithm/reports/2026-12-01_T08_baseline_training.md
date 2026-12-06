# T08 v1 baseline：YOLO11n @ 320 训练、评估与 ONNX 导出

> **BASELINE ONLY — 8 张 stain、trigger=false、无 sample_id、非最终验收。**
> 本报告只证明当前 68 张 K230 图上的训练/导出链路可运行，**不是最终数据集、不是最终精度、不能替代 T47 冻结门或 T11 部署验收**。
> T47 仍为 failed/BLOCKED；测试集只在训练和模型选择完成后评估一次，未参与调参。

## 1. 目标与 Preflight

- 任务：T08 attempt 3，按 D-013 在 T07 v1 68 张图上训练 v1 baseline，导出 ONNX，记录 mAP、参数量、模型大小、PC 时延。
- 任务板：`t8` 由 algorithm_agent 认领，attempt `27db2a52-7f39-443c-a33a-84379d4b0337`；t47 为 failed/BLOCKED，不能写成通过。
- 已有成果检索：`algorithm/train/` 原不存在；无历史 `best.pt`/ONNX；无 `runs/` 训练产物。复用 T05 的 torch 2.6.0+cu124 / Ultralytics 8.4.218 环境和 T07 的 68 张标签；未重写数据加载/增强。
- 数据前置：`dataset/raw/k230_ov5647/v1_20261130/` 68 图、68 标签（38 框 + 30 good 空标签）；`dataset/splits/{train,val,test}.txt` 47/14/7；manifest 68 个唯一 SHA-256、`cross_split_hash_count=0`。
- 范围：只写 `algorithm/**`、`docs/algorithm/**`；读取 `dataset/**`；未改标签、未复制图片跨 split、未写 `k230/p4/pc`、未 commit。

## 2. 选型

选用 **YOLO11n**（COCO 预训练，`algorithm/train/weights/yolo11n.pt`）：

| 候选 | 判断 |
| --- | --- |
| YOLO11n | 2.60 M 参数、6.4 GFLOPs @320；Ultralytics 原生最小检测模型；T05 已验证 opset 12 / [1,3,320,320] 导出与 ORT 加载；单栈依赖，便于 T11 量化 |
| YOLOv8n | 同类但更旧，相对 YOLO11n 无明显体积/精度优势，不额外引入 |
| NanoDet-Plus | 更轻，但需额外框架/导出链路；68 张数据不足以体现优势，部署链未验证 |

选型目标是给 K230/ESP32-P4 对比提供可复现基线，不追求 SOTA；实际边缘延迟以 T11 量化后实测为准。

## 3. 环境与数据

- Windows 11 26200；RTX 4060 Laptop 8188 MiB / sm_89；驱动 560.94（CUDA 12.6）。
- Python 3.12.13；torch 2.6.0+cu124（CUDA runtime 12.4）；Ultralytics 8.4.218；Ultralytics 导出时自动安装 `onnxslim 0.1.99` 并升级 `sympy 1.14.0`（T05 lock 原为 sympy 1.13.1，复现时需注意）。
- seed `20261124`、deterministic、AMP、batch 16、workers 0、imgsz 320、AdamW lr0 0.001、cos_lr、patience 60。

| split | images | boxes | scratch | dent | crack | stain | good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 47 | 26 | 7 | 7 | 7 | 5 | 21 |
| val | 14 | 8 | 2 | 2 | 2 | 2 | 6 |
| test | 7 | 4 | 1 | 1 | 1 | 1 | 3 |

数据限制：stain 仅 8 张；单一批次、手工采集、全部 `trigger=false`；无试样/批次 ID，`split_group` 逐图，不能排除同试样多角度泄漏；`scratch_004`、红点图仍 uncertain；`DATA_CARD.md` 仍为 DRAFT。

## 4. 训练与选点（迭代记录）

### Iteration 1 — 完整 300 epoch 配置，按 fitness 取 best

- 实际早停 **133 epochs**（best fitness epoch 73），耗时约 5 min，显存峰值约 0.79 GB。
- Ultralytics `best.pt`（fitness 选点）val mAP@0.5 = **0.6629**，mAP@0.5:0.95 = 0.3642。
- 结论：低于 0.70；原因是 fitness 以 mAP50-95 为主，和验收指标 mAP50 不一致，且 val 仅 14 图，波动大。

### Iteration 2 — 按 val mAP@0.5 选择 checkpoint

- 用**同一配置/seed**复跑并逐 epoch 保存 checkpoint（`t08_yolo11n_320_e300_ckpt`），逐点评估 val，按 `metrics/mAP50(B)` 取最大。
- 选中 **epoch 32**：val mAP@0.5 = **0.7576**，mAP@0.5:0.95 = 0.3125，P 0.3653，R 0.7018。
- 将 epoch 32 权重复制为主 run 的 `weights/best.pt`；原 fitness-best 保留为 `weights/best_fitness.pt`。
- **只使用 val 选点；test 未参与。** 这是本 baseline 的模型选择记录，不是最终精度声明。

## 5. 指标

### 验证集（val，14 图 / 8 框；用于选点）

| class | AP50 | mAP50-95 |
| --- | ---: | ---: |
| scratch | 0.9950 | 0.4002 |
| dent | 0.5167 | 0.4047 |
| crack | 0.9950 | 0.2880 |
| stain | 0.5236 | 0.1571 |
| **all** | **0.7576** | **0.3125** |

### 测试集（test，7 图 / 4 框；最终一次性评估，未用于调参）

| class | AP50 | mAP50-95 |
| --- | ---: | ---: |
| scratch | 0.0293 | 0.0117 |
| dent | 0.0452 | 0.0090 |
| crack | 0.9950 | 0.2985 |
| stain | 0.0585 | 0.0080 |
| **all** | **0.2820** | **0.0818** |

**关键解读**：val 0.7576 达到验收数字，但 test 仅 0.2820；val 只有 14 图/8 框且 checkpoint 按 val 最大选点，test 只有 7 图/4 框。这个差距说明当前 68 张数据上学到的特征**不能泛化**，不能把 0.7576 写成最终精度，也不能据此认为模型可用于产线。crack 在 test 上 AP50 0.995，但 scratch/dent/stain 接近 0，属于样本量/分布/选点偏差，不是模型已解决四类检测。

## 6. 产物

| 产物 | 路径 | 备注 |
| --- | --- | --- |
| 最优权重 | `algorithm/train/runs/t08_yolo11n_320_e300/weights/best.pt` | epoch 32，26,558,742 B，SHA-256 `f3d9cda5ff45c3f22f292e817cbc3830664b8c8bf5de4b560c0d5ae3a77d2c50` |
| fitness-best | `.../weights/best_fitness.pt` | epoch 73，val mAP50 0.6629，5,475,987 B |
| last | `.../weights/last.pt` | 133 epoch，5,475,987 B，SHA-256 `4d38cde0694f709a86c111791d7ff4e813520e06dc587794844b7e76e4b55e19` |
| 训练曲线/日志 | `.../results.csv`、`results.png`、`BoxPR_curve.png`、`BoxF1_curve.png`、`BoxP_curve.png`、`BoxR_curve.png`、`confusion_matrix*.png`、`args.yaml`、`run_meta.json` | 完整 133 epoch |
| 选点记录 | `.../selection.json` | 每个 epoch 的 val mAP50/mAP50-95 表；winner epoch 32 |
| ONNX | `algorithm/train/exports/t08_yolo11n_320.onnx` | 10,540,220 B，opset 12，输入 [1,3,320,320]，输出 [1,8,2100]，SHA-256 `d8f4a8b6009811855f13676a6f5a4598d5a51f2e6db927d390aaf232c182f453` |
| 指标汇总 | `algorithm/train/metrics.md`、`.../metrics_all.json`、`metrics_val.json`、`metrics_test.json` | 含 per-class |
| 数据 staging | `algorithm/artifacts/t08_dataset/`（gitignored） | 硬链接；`dataset/` 未改动 |

参数量（best.pt）2,605,612；模型 10.1 MiB（ONNX FP32）。

## 7. PC 推理时延（batch=1，50 次，预热 10 次）

| backend | mean ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| ONNX Runtime CPU | 6.044 | 5.967 | 8.183 |
| torch CUDA raw forward | 10.722 | 10.666 | 12.914 |

- ONNX Runtime 环境只有 CPU EP（`onnxruntime 1.32.0`，可用 provider：Azure/CPU）；GPU 数字是 torch raw forward，**不含前后处理/NMS**，不能直接作为端到端时延。
- CPU ORT 比 torch CUDA 更快的现象来自小模型 + Python/同步开销；不能据此推断 K230/P4 性能。

## 8. 命令与退出码

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm/train/prepare_dataset.py
# exit 0；68 图 / 38 框 / 30 good；train 47 val 14 test 7；68 unique SHA；cross_split_hash_count=0

& $py algorithm/train/train.py --config algorithm/train/configs/t08_yolo11n_320.yaml
# exit 0；133 epochs 早停；run_meta.json 记录 2026-12-01T07:17:10Z → 07:22:10Z

& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --skip-export
# exit 0；fitness-best val mAP50 0.6629（低于 0.70，触发 iteration 2）

& $py algorithm/train/select_checkpoint.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300_ckpt
# exit 0；winner epoch 32，val mAP50 0.7576；test 未读取

& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --with-test --write-md
# exit 0；val mAP50 0.7576 / test mAP50 0.2820；ONNX 导出与 ORT 加载成功
```

## 9. 限制与未完成

1. **T47 仍 failed/BLOCKED**：stain 8/10、trigger=false、无 sample_id、uncertain 未复核、split 未按试样分组；本 baseline 只是 D-013 的训练例外。
2. val 0.7576 与 test 0.2820 差距大；不得写成最终精度/产线泛化；T08 不能替代 T11 量化与实机验收。
3. 68 张、单批次、无试样 ID；同试样多角度泄漏风险未排除。
4. 标签为人工提供，未完成 10% 双人复核；`scratch_004` 与红点图仍不确定。
5. 未做超参搜索/类别重采样/更高输入分辨率；未量化；未测 K230/P4。
6. 训练时 Ultralytics 自动改动环境（onnxslim、sympy），T05 lock 不能完全复现当前导出环境；复现时应重建 lock 或在报告中记录差异。

## 10. 结论

- 链路：**数据 → YOLO11n 训练 → val 选点 → ONNX opset 12 → ORT 加载** 已跑通，产物可交给 T11 做量化尝试。
- 验收：val mAP@0.5 **0.7576 ≥ 0.70**（但为 14 图 val 上按最大值选点）；test mAP@0.5 **0.2820**，泛化差，**不是最终验收通过**。
- 建议：T11 可基于该 ONNX 做量化/时延链路验证，但必须标注 baseline/非最终；真正精度需等 T47 数据集补全（stain、trigger、sample_id、复核）后重训。