# A 方案：真实 K230 ROI 上的 PC v9d 复测（2026-12-03）

## 目的

验证 PC 端 v9d 在**真实 K230 采集的 ROI** 上是否仍能检出 scratch；这些图不是训练用的参考图，而是 K230 实际保存的 `_roi.jpg`。

## 数据

从 K230 `/sdcard/kpu_pipeline/runs/` 拷回：

- `t13_20250101_154757_17923832_roi.jpg`
- `t13_20250101_154804_17930861_roi.jpg`
- `t13_20250101_154837_17964310_roi.jpg`

本地目录：`pc_host/samples/k230_v4_scratch/`

## 命令

```powershell
algorithm\.venv\Scripts\python.exe -m pc_host.app.v9d_demo --headless `
  --source pc_host\samples\k230_v4_scratch `
  --out pc_host\storage\k230_v4_scratch_v9d.jsonl
```

## 结果

| 图片 | v9d PC 输出 | 分数 |
|---|---|---|
| 154757 | scratch | 0.903 |
| 154804 | scratch | 0.907 |
| 154837 | scratch | 0.904 |

3/3 检出 scratch，CPU 单帧约 48 ms（首帧模型加载约 4 s）。

## 对照

同一批 K230 ROI 在板端 v9d deploy kmodel 上是 **0 框**；PC float v9d 是 3/3。

结论：

- 模型权重本身可用；
- 板端 uint8 量化/运行时仍有问题；
- PC v9d 可以作为 A 方案的精度演示；
- 不能把 PC 结果写成板端结果。

## 交付物

- `pc_host/storage/k230_v4_scratch_v9d.jsonl`
- `pc_host/samples/k230_v4_scratch/`（真实 K230 JSON + ROI JPEG）
- `pc_host/app/v9d_demo.py`（同一 UI 可直接打开该目录查看）