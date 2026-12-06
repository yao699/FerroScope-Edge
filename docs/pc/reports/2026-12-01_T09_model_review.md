# T09 · 模型交付物同行评审（质量门 G1）— 评审报告

- 任务：T09（`work`，PROJECT_PLAN G1 模型质量门）
- 评审人：pc_agent（未参与 T08 实现）
- attempt：`e32761cf-1a74-4b08-b04a-ace4f4a0841a`
- 日期：2026-12-01；时间盒 30 分钟（15:31–16:01 起算）
- 被评审对象：T08 baseline（`docs/algorithm/reports/2026-12-01_T08_baseline_training.md`）及其产物
- **结论：pass（仅限工具链/交付物一致性；不是精度验收，不得写 VERIFIED、不得作为最终精度）**

> 说明：任务板 T09 交付路径为 `docs/integration/reviews/model_review.md`；captain 2026-12-01 指令改为
> `docs/pc/reports/2026-12-01_T09_model_review.md` 且只写 `docs/pc/**`，本报告按 captain 指令执行，
> 未写入 `docs/integration/`，未改训练产物，未 commit。

## 1. Preflight

| 项 | 内容 |
| --- | --- |
| 评审范围 | T08 交付物：数据划分、训练脚本/配置、run 元数据、best.pt、ONNX、指标 JSON、T08 报告 |
| 不重训 | 按 captain 指令未重训；只做加载、复算、对拍、独立复评 |
| 环境 | `algorithm\.venv\Scripts\python.exe`（Python 3.12.13，torch 2.6.0+cu124，Ultralytics 8.4.218，onnx 1.23.2，onnxruntime 1.32.0 CPU EP） |
| 数据 | `dataset/manifests/k230_80_v1.csv`（68 行）、`dataset/splits/{train,val,test}.txt`、`dataset/labelimg/classes.txt`、`algorithm/artifacts/t08_dataset/`（staging，gitignored） |
| 证据原则 | 只引用本次实际执行的命令与读取的文件；未执行的复现步骤不写成通过 |
| 环境副作用 | 尝试用 Ultralytics 对 ONNX 做 val 时，其自动更新试图 `pip install onnxruntime-gpu`；已立即终止该后台任务，复核 venv 仍为 `onnxruntime 1.32.0`（CPU），无 gpu 包被装入 |

## 2. 逐项评审

### G1-1 数据划分是否泄漏 —— **通过**

独立复算（不依赖 T08 报告）：

```text
manifest rows 68，unique sha256 68，duplicate sha rows 0
split sha sets: train=47 val=14 test=7
overlap train&val=0  train&test=0  val&test=0
split txt vs csv: train 47/47、val 14/14、test 7/7，无互相缺失
split_group: 68 组，跨 split 的组 = 0
class counts: good=30 scratch=10 dent=10 crack=10 stain=8
trigger: false=68；trigger_id 全空（无 sample_id 列）
labels: 68 个标签文件，38 框，30 个空标签（good），per_class_id {0:10, 1:10, 2:10, 3:8}
```

- 图片级 SHA-256 无跨 split 重复；`split_group` 逐图，未按试样分组的问题报告已如实写明（不能排除同试样多角度泄漏），属已知数据限制，不属本次交付的伪造。
- 68/38/30、stain 8、`trigger=false`、无 `sample_id` 与 T08 报告一致。

### G1-2 训练脚本是否可复现 —— **通过（附 1 条 low 修正项）**

- `algorithm/train/train.py` 读取 `configs/t08_yolo11n_320.yaml`，把 `model`/`data`/`project` 解析为绝对路径，写 `run_meta.json`（命令、Python/torch/Ultralytics 版本、GPU、完整 args、起止时间）。
- 主 run `run_meta.json` 实测：`command = ... train.py --config ...t08_yolo11n_320.yaml`；`seed=20261124`、`deterministic=true`、`imgsz=320`、`batch=16`、`epochs=300`、`patience=60`、`optimizer=AdamW`、`lr0=0.001`、`save_period=-1`；`started_at=2026-12-01T07:17:10Z`、`finished_at=07:22:10Z`（约 5 min，与报告一致）。
- 配置中的增强/优化参数与 `args.yaml` 一致；主 run 的 `args.yaml` 与 config 无冲突。
- 模型选择 run `t08_yolo11n_320_e300_ckpt`：`args.yaml` 记录 `save_period=1`、`name=t08_yolo11n_320_e300_ckpt`、`seed=20261124`、其余超参与主 run 相同，且 `weights/epoch0..epoch86` 齐全；`selection.json` 记录逐 epoch 的 val 指标（87 行）。
- 修正项 **F2（low）**：该 ckpt run **缺 `run_meta.json`**（目录中只有 args.yaml、results.csv、selection.json、曲线/批图），报告 §8 也未列出“iteration 2 复跑”的具体训练命令；虽然 args.yaml 足以重建命令（`train.py --config ... --name t08_yolo11n_320_e300_ckpt --save-period 1`），但缺少命令/起止时间证据。要求：报告 §8 补该命令，并说明该 run 为何没有 run_meta.json（或补生成）。

### G1-3 ONNX 是否可加载 —— **通过**

```text
file: algorithm/train/exports/t08_yolo11n_320.onnx
size: 10,540,220 B；SHA-256: D8F4A8B6009811855F13676A6F5A4598D5A51F2E6DB927D390AAF232C182F453（与报告一致）
onnx: ir_version=7，opset=12（ai.onnx），nodes=321，initializers=192
onnxruntime 1.32.0（CPU EP）加载成功
INPUT  images float32 [1, 3, 320, 320]
OUTPUT output0 float32 [1, 8, 2100]
零输入实际推理：[1, 8, 2100]，finite=True，absmax=401.6
```

- 输出通道 8 = 4 类 + 4 个框坐标（YOLO 检测头布局），与 `dataset/labelimg/classes.txt` 的 4 类（scratch/dent/crack/stain）一致；2100 = 40²+20²+10²，与 320 输入的三尺度网格一致。
- ONNX 由 `evaluate_export.py` 用 `model.export(format="onnx", imgsz=320, opset=12, simplify=True, dynamic=False)` 生成并复制到 exports/，脚本内做 ORT 加载与 50 次计时，与报告时延数字对应。

### G1-4 指标与模型文件是否对应 —— **通过**

- 权重一致性：`weights/best.pt`（主 run）与 `t08_yolo11n_320_e300_ckpt/weights/epoch32.pt` **SHA-256 完全相同**（`F3D9CDA5…2C50`，26,558,742 B）；ckpt run 的 `best.pt` 亦同哈希。selection.json：`test_split_used=false`、`winner=epoch32`、`mAP50=0.7576`，选点只用 val。
- 独立复评（本次实跑，`YOLO(best.pt).val`，GPU）：
  - val（14 图）：mAP@0.5 **0.7576**、mAP@0.5:0.95 0.3125、P 0.3653、R 0.7018 → 与报告/`metrics_val.json` 完全一致。
  - test（7 图，最终一次）：mAP@0.5 **0.2820**、mAP@0.5:0.95 0.0818、P 0.4861、R 0.25 → 与报告/`metrics_test.json` 完全一致。
- ONNX ↔ best.pt 数值对拍（同随机输入 `[1,3,320,320]`）：torch 输出 `[1,8,2100]`，ORT 输出 `[1,8,2100]`，**max abs diff 5.65e-4，mean abs diff 1.24e-5**（fp32 导出/算子融合误差量级），说明 ONNX 就是被选中的 best.pt，而非另一份权重。
- `metrics_val.json` / `metrics_test.json` 的 `overall` 与报告表格逐位一致。
- 修正项 **F1（low）**：两个 metrics JSON 中 `"images": 0`（`evaluate_export.py:57` 取 `metrics.seen`，Ultralytics 该字段为 0），与 14/7 不符；报告表格里的 images 来自 `dataset_summary.json` 而非 metrics JSON。要求改用 `len(val_set)` 或 `len(metrics.box)` 之类可靠来源，并重生成 metrics JSON。
- 修正项 **F3（low）**：参数量三处数字不同：报告 2,605,612（`evaluate_export.py` 的 `sum(p.numel())`）、Ultralytics val 摘要 2,597,780（fused）、ONNX initializer 求和 2,608,311（我实测）。均属“不同口径”，但报告只给一个数字未注明来源；要求注明口径（例如“best.pt 未融合参数，evaluate_export 计算”）。

### G1-5 模型体积是否满足边缘预算 —— **通过（附条件）**

- 交付物体积已实测：ONNX FP32 10,540,220 B（10.54 MB / 10.1 MiB）；best.pt 26,558,742 B（含优化器状态的 checkpoint，不是部署格式）；参数量约 2.6 M；6.4 GFLOPs @320（Ultralytics 摘要）。
- K230 LP4 板载 LPDDR4 1 GB（`hardware/docs/baseline.md:63`，原理图 K4F8E304HB-MGCJ 8Gb），10.54 MB 的 PC 侧 FP32 ONNX 不构成系统内存压力。
- **条件**：项目文档没有“量化 kmodel 体积/KPU 内存”的数值预算；D-011 已证明 float32 kmodel（10,477,584 B）在 K230 上走 CPU 路径 68.6 s，仅工具链证据。真正端侧预算必须在 T11（uint8 量化 kmodel）+ T13（K230 KPU 实测）给出，本评审不能替代。
- 结论：G1 的体积项按“PC 侧产物体积已记录、量级合理（<1% 系统 DRAM）、端侧预算待 T11/T13”判为通过（条件）；若 T11 量化后 kmodel 超出 KPU 内存或 T13 单帧时延不可接受，本项结论作废。

### G1-6 T08 报告真实性 —— **通过**

逐条核对报告声明（`docs/algorithm/reports/2026-12-01_T08_baseline_training.md`）：

| 声明 | 核验 |
| --- | --- |
| 68 图 / 38 框 / 30 good | 实测 68 图、38 框、30 空标签 |
| stain 仅 8 张 | manifest stain=8、label id 3 = 8 框 |
| 全部 `trigger=false`、无 sample_id | manifest 68/68 false；无 sample_id 列 |
| val 14 / test 7，test 只评估一次 | split 文件 14/7；`evaluate_export.py` 仅 `--with-test` 才读 test；selection.json `test_split_used=false`；test 指标在选点后生成（代码路径支持；历史上是否只跑过一次无法从产物证明，但产物中只有一份 test 指标） |
| val 0.7576 / test 0.2820，差距大，非最终精度 | 本次独立复跑完全一致；报告已明确写“非最终精度/不能用于产线” |
| BASELINE ONLY、T47 仍 blocked、stain 缺口 | 与 `docs/algorithm/reports/2026-12-01_T47_freeze_gate.md` 及依赖结果一致 |
| 选点只用 val（epoch 32） | 主 run 与 ckpt run 的 best.pt 均为 epoch32 哈希；selection.json 只含 val 行 |

未发现报告把未执行项写成通过、或把 test 用于调参的证据。

## 3. 问题清单（均为 low，不阻塞 G1）

| ID | 严重级别 | 问题 | 修复要求 |
| --- | --- | --- | --- |
| F1 | low | `metrics_val.json`/`metrics_test.json` 的 `images` 为 0，与 14/7 不符（`evaluate_export.py:57` 用 `metrics.seen`） | 改成可靠来源并重生成；或在报告注明该字段不可用 |
| F2 | low | 选点 run `t08_yolo11n_320_e300_ckpt` 无 `run_meta.json`，报告 §8 缺 iteration-2 训练命令 | 报告补命令（`--name ... --save-period 1`）与缺 meta 的原因；下次训练确保写 meta |
| F3 | low | 参数量 2,605,612 / 2,597,780 / 2,608,311 三处口径不同未注明 | 报告注明参数来源与口径 |
| F4 | 条件项 | 无量化 kmodel 体积/KPU 内存预算数值；ONNX FP32 10.54 MB 仅 PC 侧 | T11/T13 给出 kmodel 体积、KPU 内存占用、单帧时延；在此之前不得称“满足边缘预算”为最终结论 |

无 high/blocker 问题；无伪造、无泄漏、无指标-权重错配。

## 4. 结论

- **G1 质量门：pass** —— 数据划分无泄漏、训练/选点可复现（F2 补齐命令即可）、ONNX 可被 ORT 加载且与 best.pt 数值一致、val/test 指标可由 best.pt 精确复现、体积量级合理。
- **限制必须随结论一起传播**：本模型只在 68 张（单批次、stain 8、全部 trigger=false、无 sample_id）上训练；val mAP@0.5 0.7576 是 14 图 val 上按最大值选点，test mAP@0.5 仅 **0.2820**；**不得作为最终精度、不得写 VERIFIED、不得据此宣称产线可用**。T08 为 BASELINE ONLY，T47 仍 failed/BLOCKED。
- 允许进入 Day 8 转换（T11 量化）的前提：按 F1–F3 修正文档/指标 JSON；T11/T13 必须重新给出量化后精度与端侧时延，不能引用本报告数字作为最终验收。

## 5. 本次实际执行的命令（均在仓库根，退出码 0 除注明）

```powershell
# 1) 产物哈希（PowerShell Get-FileHash，见 §2 G1-3/G1-4 数字）
# 2) ONNX 加载 + 零输入推理（algorithm\.venv\Scripts\python.exe，exit 0）
# 3) 数据划分/泄漏复算（manifest + splits + labels，exit 0）
# 4) selection/run_meta/metrics 读取（exit 0；ckpt run 无 run_meta.json 为发现 F2）
# 5) YOLO(best.pt).val split=val / split=test（GPU，exit 0）：
#    val mAP50=0.7576 mAP50-95=0.3125 P=0.3653 R=0.7018
#    test mAP50=0.2820 mAP50-95=0.0818 P=0.4861 R=0.2500
# 6) torch best.pt vs ORT ONNX 同输入对拍（exit 0）：max abs diff 5.65e-4，mean 1.24e-5
# 7) Ultralytics 对 ONNX 做 val 时触发 onnxruntime-gpu 自动安装，已终止任务；venv 复核仍为 onnxruntime 1.32.0（CPU）
```

未 commit；未修改 `algorithm/**`、`dataset/**`、训练产物或任何他域文件；仅新增本报告（`docs/pc/**`）。