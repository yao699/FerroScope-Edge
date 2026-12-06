# T08 v1 baseline — YOLO11n @ 320

> **BASELINE ONLY — 8 张 stain、trigger=false、无 sample_id、非最终验收。**
> 指标只代表当前 68 张图（train 47 / val 14 / test 7），不是最终精度，也不代表产线泛化。
> T47 冻结门仍为 failed/BLOCKED；测试集仅在训练与模型选择完成后评估一次，未参与调参。

## 1. 训练结论

- 训练轮数：配置 300，patience 60，实际早停 **133 epochs**（约 5 min，results.csv 完整）
- 选点：按 **val mAP@0.5** 在每 epoch checkpoint 中选择 **epoch 32**（val 0.7576）；Ultralytics fitness-best 为 epoch 73（val mAP@0.5 0.6629），原权重保留为 `weights/best_fitness.pt`
- 模型：YOLO11n 预训练权重，imgsz 320，batch 16，workers 0，seed 20261124
- GPU：NVIDIA GeForce RTX 4060 Laptop GPU，torch 2.6.0+cu124 / CUDA 12.4，Ultralytics 8.4.218
- 最优权重：`E:\Industrial monitoring\algorithm\train\runs\t08_yolo11n_320_e300\weights\best.pt`

## 2. 数据集

| split | images | boxes | scratch | dent | crack | stain | good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 47 | 26 | 7 | 7 | 7 | 5 | 21 |
| val | 14 | 8 | 2 | 2 | 2 | 2 | 6 |
| test | 7 | 4 | 1 | 1 | 1 | 1 | 3 |

68 unique SHA-256；跨 split 重复哈希 0；本批无试样/批次 ID，不能排除同试样多角度泄漏。

## 3. 验证集（val，14 图 / 8 框）

| class | AP50 | mAP50-95 |
| --- | ---: | ---: |
| scratch | 0.9950 | 0.4002 |
| dent | 0.5167 | 0.4047 |
| crack | 0.9950 | 0.2880 |
| stain | 0.5236 | 0.1571 |

- 总体：P 0.3653，R 0.7018，mAP@0.5 **0.7576**，mAP@0.5:0.95 0.3125
- val 推理：{'preprocess': 0.08865000001735877, 'inference': 4.9773357142969745, 'loss': 0.00031428573622958666, 'postprocess': 0.8144571428536957}

## 4. 测试集（test，7 图 / 4 框，仅最终一次性评估）

| class | AP50 | mAP50-95 |
| --- | ---: | ---: |
| scratch | 0.0293 | 0.0117 |
| dent | 0.0452 | 0.0090 |
| crack | 0.9950 | 0.2985 |
| stain | 0.0585 | 0.0080 |

- 总体：P 0.4861，R 0.2500，mAP@0.5 **0.2820**，mAP@0.5:0.95 0.0818
- ⚠️ **val 0.7576 与 test 0.2820 差距很大**：val 仅 14 图/8 框，且 checkpoint 是按 val 最大值选的；测试集仅 7 图/4 框，说明当前 68 张数据上学到的特征不能泛化，不能把 val 数字当最终精度。
- 该结果只作留出集参考，未用于选模型/调参；7 图样本量下波动极大。

## 5. 模型与 ONNX

- best.pt：26558742 B，SHA-256 `f3d9cda5ff45c3f22f292e817cbc3830664b8c8bf5de4b560c0d5ae3a77d2c50`
- last.pt：5475987 B，SHA-256 `4d38cde0694f709a86c111791d7ff4e813520e06dc587794844b7e76e4b55e19`
- ONNX：10540220 B，SHA-256 `d8f4a8b6009811855f13676a6f5a4598d5a51f2e6db927d390aaf232c182f453`
- ONNX opset：[('ai.onnx', 12)]，输入 [1, 3, 320, 320]，输出 [[1, 8, 2100]]
- 参数量（best.pt）：2,605,612

## 6. PC 推理时延（batch=1，50 次，预热 10 次）

| backend | mean ms | p50 ms | p95 ms |
| --- | ---: | ---: | ---: |
| ONNX Runtime CPU | 6.044 | 5.967 | 8.183 |
| torch CUDA (raw forward) | 10.722 | 10.666 | 12.914 |

> ONNX Runtime 当前环境只有 CPU EP（onnxruntime 1.32.0）；GPU 数字为 torch raw forward，不含前后处理/NMS。

## 7. 限制与风险

- 68 张来自单一批次、手工采集，全部 `trigger=false`；不是 t36 触发采集数据。
- stain 仅 8 张；4 类共 38 个框，30 张 good 为空标签；val/test 每类仅 1–2 个实例，指标置信区间很宽。
- 无试样/批次 ID；`split_group` 逐图，无法排除同一试样不同角度的泄漏。
- 存在强反光带和右下角红点；模型可能学习伪影。`scratch_004` 仍为 uncertain。
- 不能把本结果写成最终验收精度，也不能据此冻结数据集或替代 T47。

## 8. 复现命令

```powershell
$py = "algorithm\.venv\Scripts\python.exe"
& $py algorithm/train/prepare_dataset.py
& $py algorithm/train/train.py --config algorithm/train/configs/t08_yolo11n_320.yaml
& $py algorithm/train/evaluate_export.py --run-dir algorithm/train/runs/t08_yolo11n_320_e300 --with-test --write-md
```
