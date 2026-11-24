# T05 算法训练环境与数据工具链核查

- 日期：2026-11-24
- 负责人：algorithm_agent
- 代码基线：`0078382`
- 状态：**完成**（CUDA 与 CPU 双路径均通过）

## 目标

为算法侧建立可复现的训练/导出环境，锁定依赖版本，验证 CPU 与 GPU(CUDA) 两条路径、
ONNX 导出闭环、标注格式转换与数据校验脚本，并确保环境与数据不进入仓库。

验收标准：依赖可一键安装；smoke test 通过；记录 CUDA/驱动或纯 CPU 方案；
不把超大依赖或数据提交到仓库。

## 环境与输入

| 项目 | 值 |
| --- | --- |
| OS | Windows 11 家庭版 10.0.26200（PowerShell 5.1，无 pwsh） |
| CPU / 内存 | i7-13650HX（14C/20T）/ 23.8 GB |
| GPU / 驱动 | RTX 4060 Laptop 8188 MiB，sm_89 / 560.94（驱动侧 CUDA 12.6） |
| Python | 3.12.13（uv 托管）；未使用 PATH 上的 ESP-IDF Python 3.11.15 |
| uv | 0.10.11 |
| 关键版本 | torch 2.6.0+cu124、torchvision 0.21.0+cu124、ultralytics 8.4.218、opencv-python 4.11.0.86、numpy 1.26.4、onnx 1.23.2、onnxruntime 1.32.0 |
| 输入依赖 | T01 仓库骨架（`0078382`）；无任务依赖其它前置产出 |

设计决策：Python 3.12 + uv；CUDA 12.4 轮子（驱动 560.94 支持）；numpy 固定 1.26.4（<2，
兼容 K230/NNCase 生态）；双 venv（`.venv` CUDA、`.venv-cpu` CPU）用同一份
`requirements.in`；ONNX opset 12；标注类别顺序必须显式传入。

## 执行与命令

```powershell
# 1) CUDA 主环境（uv 建 3.12 venv + 安装 52 个锁定包 + 自动 smoke test）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1
#    exit 0；重复执行输出 "Checked 52 packages ... Would make no changes"

# 2) 纯 CPU 回退环境
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1 -CpuOnly -NoSmoke
#    exit 0；torch 2.6.0+cpu，cuda_available False

# 3) 冒烟测试（两个环境各一次）
& algorithm\.venv\Scripts\python.exe algorithm\scripts\smoke_test.py
& algorithm\.venv-cpu\Scripts\python.exe algorithm\scripts\smoke_test.py --report algorithm\artifacts\smoke_test_cpu_report.json
#    两次均 overall: PASS (7 passed, 0 failed, 0 skipped)

# 4) 数据工具链单元测试
& algorithm\.venv\Scripts\python.exe -m pytest algorithm\tests -q
#    10 passed in 0.68s

# 5) 锁文件可解析性（不改动环境）
uv pip install --python algorithm\.venv\Scripts\python.exe --dry-run -r algorithm\requirements\requirements-lock.txt
#    Checked 52 packages / Would make no changes

# 6) 确认忽略规则
git check-ignore -v algorithm\.venv algorithm\.venv-cpu algorithm\artifacts\smoke_test_report.json
```

产物文件：

- `algorithm/requirements/requirements.in`（14 个直接依赖）
- `algorithm/requirements/requirements-lock.txt`（52 包，CUDA 12.4）
- `algorithm/requirements/requirements-cpu-lock.txt`（52 包，CPU）
- `algorithm/scripts/setup_env.ps1`、`smoke_test.py`、`convert_annotations.py`、`validate_dataset.py`
- `algorithm/tests/test_datatools.py`（10 用例）
- `algorithm/docs/env_report.md`、`algorithm/docs/data_toolchain.md`、`algorithm/README.md`
- `dataset/README.md`（T07 数据目录契约）
- `algorithm/artifacts/smoke_test_report.json`、`smoke_test_cpu_report.json`（本地产物，已忽略）

## 结果与数据

| 检查项 | 结果 |
| --- | --- |
| CUDA 可用性 | 可用；matmul 预热后 GPU 0.37 ms vs CPU 3.17 ms（1024² FP32，10/3 次均值），max_err 6.48e-05 |
| 确定性 | seed=20261124 下 torch/numpy 重复运行完全一致 |
| 微型 ONNX 回环 | opset 12，7.4 KiB，ORT 与 torch 输出 max_err 5.96e-08 |
| YOLO11n 导出 | opset 12 @320，2,616,248 参数 / 1.6 GFLOPs，10.1 MiB；输入 [1,3,320,320]，输出 [1,84,2100] |
| CPU 回退 | 7/7 通过；导出产物与 CUDA 环境一致（10.1 MiB，形状相同） |
| 数据转换 | COCO→YOLO 3 框、VOC→YOLO 2 框、YOLO→COCO 回环误差 0.0000 px |
| 数据校验 | 负样例正确报出 `box_size`、`class_out_of_range`、`label_missing`、`split_leakage` |
| 仓库卫生 | `.venv`（5.03 GiB）、`.venv-cpu`（1.76 GiB）、artifacts 均被忽略；无 `.pt/.onnx` 入库 |

完整数据、限制与复现步骤见 `algorithm/docs/env_report.md`。

## 结论

T05 验收项全部满足：

1. **依赖可一键安装**：`setup_env.ps1` 在 CUDA/CPU 两条路径均 exit 0，重复执行幂等，
   lock 解析 dry-run 无变更；
2. **smoke test 通过**：两个环境各 7/7，单元测试 10 passed；
3. **CUDA/驱动与纯 CPU 方案均记录**：RTX 4060 Laptop 8 GiB / 驱动 560.94 / CUDA runtime 12.4，
   CPU 回退环境可复现；
4. **大依赖与数据未入库**：venv、权重、ONNX、图片均被 `.gitignore` 覆盖，仅提交脚本/配置/文档。

对下游的关键约束：numpy 保持 <2；ONNX 用 opset 12；onnxruntime 目前仅有 CPU EP；
8 GiB 显存需在 T08 实测 batch/imgsz；lock 仅适用于 Windows x86_64 + CPython 3.12。

## 阻塞与下一步

无阻塞。

- T07（数据）：按 `dataset/README.md` 契约采集/标注/划分，转换用 `convert_annotations.py`，
  入库前用 `validate_dataset.py` 检查泄漏与非法框；数据不入库，manifest 记录来源与许可。
- T08（训练）：固定随机种子，用 `.venv` 训练 YOLO11n/s，val mAP@0.5 口径写入配置；
  导出 ONNX opset 12 并记录尺寸，测试集只在最终评测使用。
- T11/T21：若需 GPU 侧 ONNX 延迟，先安装匹配 CUDA 12.x 的 `onnxruntime-gpu` 并重跑 smoke；
  K230 侧依赖由 T11 单独锁定。

## Preflight（治理激活后追溯补录，2026-11-24）

> 本段按 D-005 于治理激活后补录，仅记录 T05 开工前的实际检查与决策，不改动上方任何结果，
> 也未重跑测试。T05 原始证据时间戳见各命令输出与提交 `60ae78d`。

- **任务板**：t5 由共享任务板派发，前置依赖仅 t1（已完成，commit `0078382`）；确认 t5 未被
  他人认领、无重复任务、无进行中的同域 `writeScopes` 冲突。
- **现有成果**：阅读根 `README.md`、`PROJECT_PLAN.md`、`AGENT_REPORTS.md` 的汇总规则与
  `docs/pc/reports/2026-11-24_T01_scaffold.md`；用 glob/git log 确认 `algorithm/` 下仅有
  `.gitkeep` 占位，没有可复用的训练/数据脚本，也无既有环境文档。
- **复用判断**：不重写模型与训练代码——YOLO11n 使用 ultralytics 官方实现与官方 ONNX 导出；
  Python 环境使用 uv + PyTorch 官方 cu124 轮子。自研 `convert_annotations.py` /
  `validate_dataset.py` 的理由：ultralytics 只消费 YOLO txt，COCO/VOC 转换需显式类别顺序
  （避免按 category_id 排序导致语义漂移），且项目需要背景图空标签、SHA-256 划分泄漏检测等
  ultralytics 不提供的能力；属工具补齐，不涉及核心模型重复实现。
- **文件范围**：仅写 `algorithm/**`、`dataset/README.md`、`docs/algorithm/**`；未触碰
  `hardware/`、`esp32p4/`、`k230/`、`pc_host/`、`tests/` 及根文档。
- **时间盒**：原任务描述未显式声明时间盒；实际执行区间约 11:31–11:53（含两次 venv 安装与
  双路径验证），按 20 天计划节奏未超期。后续任务建议在任务描述中补明确时间盒。
- **冲突检查**：`git status` 显示 hardware_agent 的未跟踪/已暂存文件；提交时使用 pathspec
  仅提交本任务 14 个文件，未把他人的 staged rename 纳入提交，也未修改/删除他人文件。
- **遗留说明**：T05 的 kind 为 `work`，未走原生 review 质量门；按 D-005，`completed` 不等于
  `VERIFIED`，最终以 Lead 验收与 t34 抽查为准。