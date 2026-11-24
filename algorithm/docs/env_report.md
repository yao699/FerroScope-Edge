# 算法训练环境核验报告（T05）

- 日期：2026-11-24
- 负责人：algorithm_agent
- 任务：T05 算法训练环境与数据工具链核查
- 代码基线：`0078382`（T01 骨架完成后的文档提交）
- 结论：**通过**。CUDA 12.4 主环境与纯 CPU 回退环境均可一键重建，7 项 smoke test 全通过，
  YOLO11n → ONNX（opset 12）导出并在 onnxruntime 中加载成功，数据工具链 10 个单元测试通过。

## 1. 目标与范围

本任务只回答"算法侧能不能稳定开工"，不做模型训练、不做数据集采集与标注（T07）、不做精度指标（T08）：

1. 固定 Python / torch / ultralytics / opencv / numpy 等版本，产出可复现的锁定文件；
2. 验证 CPU 与 GPU（CUDA）两条路径都可用，并记录驱动、CUDA runtime、算力等级；
3. 验证 PyTorch → ONNX 导出与 onnxruntime 推理闭环（含 opset 与输入输出形状）；
4. 验证标注格式转换（COCO/VOC → YOLO、YOLO → COCO）与数据校验脚本；
5. 确保环境、权重、数据图片不进入 Git 仓库。

不在本任务范围：数据集获取/标注（T07）、训练与调参（T08）、K230 端 NNCase 转换（T11）、
双平台性能对比（T21）。

## 2. 硬件与操作系统基线

| 项目 | 实测值 | 来源 |
| --- | --- | --- |
| 操作系统 | Windows 11 家庭版 中文版，10.0.26200 | `Win32_OperatingSystem` |
| Shell | Windows PowerShell 5.1.26100.9818（本机无 `pwsh` 7） | `$PSVersionTable` |
| CPU | 13th Gen Intel Core i7-13650HX，14 核 / 20 逻辑线程 | `Win32_Processor` |
| 内存 | 23.8 GB | `Win32_ComputerSystem` |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU，8188 MiB，sm_89 | `nvidia-smi` / torch |
| 显卡驱动 | 560.94，驱动侧最高 CUDA 12.6 | `nvidia-smi` |
| E: 可用空间 | 97.5 GB（两个 venv 安装完成后） | `Get-PSDrive` |
| Python | 3.12.13（uv 托管 CPython，MSC v.1944 64-bit） | `python -VV` |
| uv | 0.10.11 | `uv --version` |

说明：

- 系统 PATH 上默认 `python` 是 ESP-IDF 自带的 `C:\Espressif\tools\python\python.exe`（3.11.15），
  **本任务刻意不使用**，避免训练环境与 ESP-IDF 工具链互相污染。
- `py` 启动器注册表已损坏：`py -3.13` 指向不存在的 `D:\Python\python.exe`，`py -3.12` 也无法解析
  （uv 的 3.12 以 `Astral/CPython3.12.13` 标签注册）。因此环境统一用 **uv** 创建；
  `setup_env.ps1` 在无 uv 时才回退 `py -3.12`，并在失败时给出明确提示。

## 3. 关键决策与理由

| 决策 | 选择 | 理由 |
| --- | --- | --- |
| Python 版本 | 3.12.13 | ultralytics 8.4.x / torch 2.6 官方支持；3.13 生态（尤其 onnx 相关）仍偏新；3.11 会与 ESP-IDF 解释器混淆 |
| 环境管理 | uv 0.10.11 + `python -m venv` 回退 | uv 安装快、锁定解析严格、可直接指定解释器；回退路径保证无 uv 机器可用 |
| torch 版本/渠道 | 2.6.0+cu124（`download.pytorch.org/whl/cu124`） | 驱动 560.94 支持 CUDA 12.6，cu124 是 2.6.0 的成熟官方组合；与后续可能用到的 ORT/TensorRT 兼容面更稳 |
| 双环境 | `.venv`（CUDA） + `.venv-cpu`（CPU） | 纯 CPU 方案不是口头承诺，必须实际跑通；两环境共用同一份 `requirements.in` |
| numpy | 1.26.4（<2） | K230/NNCase 及部分边缘导出工具仍按 1.x ABI 构建；升 2.x 需单独验证，留到 T11 再评估 |
| ONNX opset | 12 | K230 NNCase 对高 opset 支持有限；opset 12 足够覆盖 YOLO11 检测头且 ORT 可直接执行 |
| 类别顺序 | 转换时必须显式 `--classes`，禁止按 COCO id 排序 | 防止两次转换类别语义漂移（COCO 的 category_id 常不连续） |

## 4. 环境布局与一键安装

```text
algorithm/
├── requirements/
│   ├── requirements.in              # 16 个直接依赖（人工维护的唯一入口）
│   ├── requirements-lock.txt        # 52 个全量锁定包，CUDA 12.4
│   └── requirements-cpu-lock.txt    # 52 个全量锁定包，CPU
├── scripts/
│   ├── setup_env.ps1                # 一键建环境 + 安装 lock + smoke test
│   ├── smoke_test.py                # 7 步冒烟测试（可生成 JSON 报告）
│   ├── convert_annotations.py       # COCO/VOC → YOLO，YOLO → COCO
│   └── validate_dataset.py          # 数据校验 + split 泄漏检测
└── tests/test_datatools.py          # 10 个 pytest 用例
```

一键安装（本机实测命令，Windows PowerShell 5.1）：

```powershell
# CUDA 主环境 → algorithm/.venv
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1

# 纯 CPU 回退 → algorithm/.venv-cpu（-NoSmoke 可跳过冒烟测试）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1 -CpuOnly -NoSmoke

# 重建（删除前校验路径必须位于 algorithm/ 内）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1 -Recreate
```

脚本行为：

1. 定位 `algorithm/requirements/requirements-{,-cpu-}lock.txt`，缺失即报错退出；
2. 已有 venv 则复用（`uv venv --allow-existing`），`-Recreate` 才删除；
3. 用 lock 文件安装，torch 走 PyTorch 官方索引，其它包走 PyPI；
4. 校验 `import torch, torchvision` 与 `torch.cuda.is_available()`；
5. 默认运行 `smoke_test.py`，失败则脚本以非零码退出。

实测可重复执行：第二次运行输出 `Checked 52 packages ... Would make no changes`，
CUDA / CPU 两条路径退出码均为 0。环境体积：`.venv` 5.03 GiB、`.venv-cpu` 1.76 GiB，
均被 `algorithm/.gitignore` 忽略。

## 5. 锁定版本

直接依赖（`algorithm/requirements/requirements.in`）：

| 包 | 版本 | 用途 |
| --- | --- | --- |
| torch | 2.6.0+cu124 | 训练/导出 |
| torchvision | 0.21.0+cu124 | 数据增强、算子 |
| ultralytics | 8.4.218 | YOLO11 训练、验证、ONNX 导出 |
| opencv-python | 4.11.0.86 | 图像读写、预处理 |
| numpy | 1.26.4 | 数组基础（<2，见决策表） |
| onnx | 1.23.2 | 导出与图检查 |
| onnxruntime | 1.32.0 | ONNX 推理闭环 |
| pyyaml | 6.0.4 | data.yaml 读写 |
| pillow | 13.0.0 | 图像后端 |
| pandas | 3.0.6 | 评测结果汇总 |
| matplotlib | 3.11.2 | 曲线/对比图 |
| scipy | 1.17.1 | 指标计算辅助 |
| tqdm | 4.70.1 | 进度条 |
| pytest | 9.2.0 | 单元测试 |

关键传递依赖：`sympy==1.13.1`、`networkx==3.7`、`filelock==4.2.4`、`jinja2==3.1.6`、
`polars==2.1.0`、`psutil==7.2.2`、`ultralytics-thop==2.2.5`、`ultralytics-platform==0.1.121`。

运行时确认：`torch.version.cuda=12.4`、`torch.backends.cudnn.version()=90100`、
`torch.cuda.get_device_capability()=(8, 9)`。完整 52 包见两个 lock 文件；lock 由
`uv pip freeze` 生成，安装时以 lock 为准，`requirements.in` 只作为变更入口。

## 6. 验证结果

### 6.1 smoke test — CUDA 主环境（7/7 通过）

命令：`algorithm\.venv\Scripts\python.exe algorithm\scripts\smoke_test.py`

| 步骤 | 结果 | 关键数据 |
| --- | --- | --- |
| environment | pass 0.38s | Python 3.12.13，venv=True，Windows 11，cpu=20 |
| imports | pass 4.87s | torch 2.6.0+cu124、torchvision 0.21.0+cu124、ultralytics 8.4.218、opencv 4.11.0、numpy 1.26.4、onnx 1.23.2、onnxruntime 1.32.0 |
| devices | pass 0.24s | CUDA OK：RTX 4060 Laptop 8.0 GiB，sm_89；1024² FP32 matmul 预热后均值 GPU 0.37 ms vs CPU 3.17 ms，`max_err=6.48e-05` |
| determinism | pass 0.00s | seed=20261124 下 torch/numpy 两次结果完全一致 |
| onnx_roundtrip | pass 0.06s | 微型检测头 opset 12，7.4 KiB，ORT 与 torch 输出 `max_err=5.96e-08` |
| ultralytics_export | pass 1.04s | YOLO11n(yaml) → ONNX opset 12 @320，2,616,248 参数 / 1.6 GFLOPs，10.1 MiB；ORT 输入 `[1,3,320,320]` → 输出 `[1,84,2100]` |
| data_toolchain | pass 0.07s | COCO→YOLO 3 框、VOC→YOLO 2 框、YOLO→COCO 回环误差 0.0000 px；校验器正确捕获 `box_size / class_out_of_range / label_missing / split_leakage` |

总体：`overall: PASS (7 passed, 0 failed, 0 skipped)`，JSON 报告
`algorithm/artifacts/smoke_test_report.json`（已 gitignore）。

说明：matmul 数字只用于证明 CUDA 真的在算且数值正确，不作为性能结论；GPU 计时已包含
3 次预热 + 10 次平均，CPU 为 3 次平均。

### 6.2 smoke test — 纯 CPU 回退环境（7/7 通过）

命令：`algorithm\.venv-cpu\Scripts\python.exe algorithm\scripts\smoke_test.py --report algorithm\artifacts\smoke_test_cpu_report.json`

| 步骤 | 结果 | 关键数据 |
| --- | --- | --- |
| environment | pass 0.37s | Python 3.12.13，venv=True |
| imports | pass 25.59s | torch 2.6.0+**cpu**、torchvision 0.21.0+cpu（首次冷启动导入较慢） |
| devices | pass 0.03s | 无 CUDA 设备，自动走 CPU 路径，matmul 3.36 ms |
| determinism | pass 0.01s | seed=20261124 一致 |
| onnx_roundtrip | pass 0.15s | 与 CUDA 环境相同的 `max_err=5.96e-08` |
| ultralytics_export | pass 3.34s | 同样导出 10.1 MiB opset 12，ORT 加载形状一致 |
| data_toolchain | pass 0.16s | 与 CUDA 环境一致 |

总体：`overall: PASS`。结论：无 GPU 成员/CI 机器可直接用 `-CpuOnly` 复现全部环境与
导出流程，训练速度另计（T08 记录）。

### 6.3 单元测试

```powershell
& algorithm\.venv\Scripts\python.exe -m pytest algorithm\tests -q
# 10 passed in 0.68s
```

覆盖：COCO 归一化与 skip/crowd 处理、VOC 解析、YOLO→COCO 回环、校验器的干净数据集/
泄漏/孤儿标签/非法框/JSON 报告输出。

### 6.4 ONNX 导出基线

- 导出对象：`yolo11n.yaml` 随机初始化（不下载预训练权重，避免仓库出现 `.pt`）；
- 固定输入 320×320，opset 12，导出与 ORT 加载均成功；
- 输入 `[1,3,320,320]`，输出 `[1,84,2100]`（4 类场景下 84 = 4 + 80 占位，T08 会改为真实类别数）；
- 文件 10.1 MiB，作为后续 K230 NNCase 转换（T11）与双平台对比（T21）的尺寸基线；
- 导出在临时目录进行，仓库无任何权重文件残留。

### 6.5 数据工具链

- 支持 COCO JSON、Pascal VOC XML、YOLO txt 三种标注互换；
- 转换器输出 `conversion_report.json`（框数、裁剪、退化、未映射类别、crowd 跳过）与 `data.yaml`；
- 校验器错误码：`label_missing`、`label_orphan`、`image_unreadable`、`label_fields`、
  `label_number`、`label_class`、`class_negative`、`class_out_of_range`、`box_degenerate`、
  `box_center`、`box_size`、`box_outside`、`label_nonfinite`、`split_leakage`、`split_missing`；
  警告：`duplicate_image`、`class_empty`、`names_missing`；
- 用 SHA-256 做跨 split 重复检测，直接服务 G1"无划分泄漏"；
- 详细用法见 `algorithm/docs/data_toolchain.md`，数据目录契约见 `dataset/README.md`。

## 7. CPU 回退方案

| 维度 | CUDA 方案 | CPU 方案 |
| --- | --- | --- |
| venv | `algorithm/.venv` | `algorithm/.venv-cpu` |
| lock | `requirements-lock.txt`（torch 2.6.0+cu124） | `requirements-cpu-lock.txt`（torch 2.6.0+cpu） |
| 安装 | `setup_env.ps1` | `setup_env.ps1 -CpuOnly` |
| smoke test | 7/7 通过 | 7/7 通过 |
| 适用 | 训练（T08）、GPU 侧导出 | 无 GPU 机器、CI、代码正确性复核 |

两条路径共用同一份 `requirements.in` 与同一套脚本，差异只在 torch wheel 与 lock 文件，
避免"CPU 环境行为不一致"导致的隐性 bug。

## 8. 已知限制与风险

1. **onnxruntime 无 CUDA EP**：PyPI 的 `onnxruntime==1.32.0` 只提供 `AzureExecutionProvider`
   与 `CPUExecutionProvider`。T21 若需要 GPU 侧 ONNX 延迟基线，需另装 `onnxruntime-gpu`
   （CUDA 12.x 对应版本）并重跑 smoke test；在此之前，ONNX 推理结论只代表 CPU。
2. **8 GiB 显存**：batch size / imgsz 组合需在 T08 实测，不能照搬 24 GB 卡配置；
   OOM 时优先降 batch，不降输入分辨率（保持与 K230 输入一致）。
3. **驱动上限 CUDA 12.6**：torch cu124 可用；若后续升级到 cu126/cu128 轮子，必须先确认
   驱动版本，且重新生成 lock 并重跑 smoke。
4. **`py` 启动器损坏**：`py -3.13` / `py -3.12` 在本机不可用，无 uv 的回退路径无法在本机验证；
   `setup_env.ps1` 会给出可操作的错误信息，推荐安装 uv。
5. **lock 的平台性**：lock 由 Windows x86_64 + CPython 3.12 冻结，不适用于 K230 Linux
   交叉编译环境；K230 侧依赖由 T11 单独锁定。
6. **numpy 1.x 约束**：升级到 numpy 2.x 前必须验证 NNCase / ultralytics 导出链路，
   本任务不做升级。
7. **仓库体积**：两个 venv 共 6.79 GiB、数据集图片、`.pt` / `.onnx` 均不入库；
   `git check-ignore` 已确认 `.venv`、`.venv-cpu`、`artifacts/*.json` 被忽略。

## 9. 复现步骤（新机器）

```powershell
git clone <repo>; cd <repo>
# 1) 安装 uv（https://docs.astral.sh/uv/），确保 uv --version 可用
# 2) 一键安装（自动下载 Python 3.12 + 依赖 + 跑 smoke test）
powershell -NoProfile -ExecutionPolicy Bypass -File algorithm/scripts/setup_env.ps1
# 3) 复核锁定版本
uv pip freeze --python algorithm/.venv/Scripts/python.exe
# 4) 单独重跑测试
& algorithm/.venv/Scripts/python.exe -m pytest algorithm/tests -q
```

离线/受限网络：先在一台可联网机器上 `uv pip download` 或使用 uv 缓存
（`UV_CACHE_DIR`），再拷贝 lock 与 wheelhouse；本任务未做离线包，列入 T07 风险。

## 10. 验收对照

| 验收项 | 证据 | 结论 |
| --- | --- | --- |
| 依赖可一键安装 | `setup_env.ps1` CUDA/CPU 均 exit 0；重复执行 `Would make no changes`；dry-run `Checked 52 packages` | 通过 |
| smoke test 通过 | CUDA 7/7、CPU 7/7；pytest 10 passed | 通过 |
| 记录 CUDA/驱动或纯 CPU 方案 | 本报告 §2、§7；`smoke_test_report.json` 与 `smoke_test_cpu_report.json` | 通过 |
| 不提交超大依赖或数据 | `algorithm/.gitignore` + 根 `.gitignore`；git 仅跟踪脚本/配置/文档；venv 6.79 GiB 未入库 | 通过 |

## 11. 参考与产物索引

- 一键脚本：`algorithm/scripts/setup_env.ps1`
- 冒烟测试：`algorithm/scripts/smoke_test.py`
- 锁定文件：`algorithm/requirements/requirements-lock.txt`、`requirements-cpu-lock.txt`
- 数据工具说明：`algorithm/docs/data_toolchain.md`
- 机器可读报告：`algorithm/artifacts/smoke_test_report.json`、`smoke_test_cpu_report.json`（均 gitignore）
- 任务报告：`docs/algorithm/reports/2026-11-24_T05_env_toolchain.md`