# T45/T11 — K230 NNCase 工具链与 YOLO11n ONNX 转换 / KPU 部署可行性

状态：**BUILD_PASSED（PC 编译 + nncase K230 Simulator 数值对齐）+ T48 板端 float32 runtime smoke + T51 板端 uint8 PTQ smoke（21 ms 级）+ T11 训练后 4 类模型 uint8 PTQ 板端 smoke（18.8–19.3 ms）/ 精度未评估 / T13 未评估**
范围：仅 `k230/model_convert/**` 与 `docs/k230/**`；不改 `algorithm/**`，不训练，不 commit。

## 1. 结论先行

| 项目 | 结果 | 证据 |
|---|---|---|
| T05 原始 ONNX | **缺失**（被 `.gitignore` 忽略，仓库/artifacts 中不存在） | T05 报告；`algorithm/artifacts` 无 `.onnx` |
| 本次输入 | T05 **等效** 重导出，非原始文件 | `export_t05_equivalent.py` |
| ONNX | opset 12，`[1,3,320,320]` → `[1,84,2100]`，10,548,587 B | `logs/export_t05_equivalent.json` |
| 静态算子 | 429 nodes / 19 op types；无 NMS/控制流风险算子 | `logs/onnx_inspection.json` |
| NNCase | 2.11.0，`target=k230`，编译成功 7.464 s（最后一次 `run_all -SkipExport`） | `logs/nncase_compile.json` |
| kmodel | 10,477,584 B，`LDMK` 头 | `artifacts/yolo11n_320_t05_equivalent.kmodel` |
| PC 数值校验 | Simulator vs ORT：max abs `6.10e-05`，mean abs `1.33e-07`，`parity_ok=true` | `logs/kmodel_validation.json` |
| K230 板端 float32 | **T48**：加载 + 3 次推理成功；同进程 3 次均 68.6 s，数值抽查与 ORT 一致；**不是实时/T13 结论** | `logs/board_runtime_smoke.log` |
| K230 板端 uint8 PTQ | **T51**：3,073,312 B kmodel，load 773.399 ms，3 次 21.068/21.060/20.943 ms，输出 `[1,84,2100]`；与 float32 比约 3,258×，但精度未评估 | `logs/board_quant_smoke.log` |
| T11 训练后 4 类模型 | `t08_yolo11n_320.onnx` → uint8 Kld PTQ，3,079,728 B kmodel；板端 load 728.028 ms，3 次 19.252/18.906/18.782 ms，输出 `[1,8,2100]`；精度未评 | `logs/t11_uint8_quantize.json`、`logs/t11_board_result.json` |

这证明的是：YOLO11n 图（T45 随机初始化；T11 为 T08 训练后 4 类模型）能被 nncase 2.11.0 编译为 K230 kmodel，T45 在 PC 模拟器上与 ONNX Runtime 数值对齐，T11 在真实 K230 板端完成加载与稳定 forward。它**不**证明训练后模型的精度、端到端摄像头链路或 T13 实时 FPS；T11 的 18.8 ms 只是单次 forward。

## 2. 为什么是 “T05 等效” 而不是 T05 原文件

T05 报告 `docs/algorithm/reports/2026-11-24_T05_env_toolchain.md` 记录：

- YOLO11n ONNX，opset 12，输入 320×320，10.1 MiB；
- 2,616,248 参数，1.6 GFLOPs；
- 导出配方：`YOLO("yolo11n.yaml")` 随机初始化，`simplify=False, device=cpu, amp=False`；
- `.pt/.onnx` 均未入库（`.gitignore`）。

实测 `algorithm/artifacts` 只有 smoke test 报告，没有 ONNX。为避免拿别的模型冒充 T05，`export_t05_equivalent.py` 用同一库版本（Python 3.12.13 / ultralytics 8.4.218 / onnx 1.23.2 / torch 2.6.0+cu124）复现同一配方，并在 JSON 中标注 **T05-equivalent**。

注意：即使设置了 `torch.manual_seed(20261124)`，两次导出仍可能得到不同 SHA-256（本次复跑为 `d0d57ca1…`，主产物为 `8d2feadf…`）。随机初始化 ONNX 不是字节级可复现产物；可行性结论针对图结构/算子，不针对某个固定哈希。

## 3. 环境与复现

### 3.1 前置条件

- Windows x64；
- `uv`（本次 0.10.11）；
- Python 3.12（NNCase venv）；
- .NET 8 或 9 runtime；
- `algorithm/.venv` 存在（T05 导出环境，只读使用）。

### 3.2 一键复现

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File k230/model_convert/setup_env.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File k230/model_convert/run_all.ps1
```

`setup_env.ps1` 做四件事：

1. `uv venv .venv --python 3.12`；
2. `uv pip install nncase==2.11.0 onnx==1.23.2 onnxruntime==1.32.0`；
3. 下载并校验 `nncase_kpu-2.11.0-py2.py3-none-win_amd64.whl`（GitHub，SHA-256 固定）；
4. 把 wheel 中的 K230 插件解压到 `nncase/modules/kpu/`，验证 `nncase.check_target("k230") == True`。

`run_all.ps1` 顺序执行 export → inspect → compile → validate，任一阶段非 0 即停止并保留 JSON/日志。

### 3.3 手工环境变量（必须）

NNCase 2.11 的编译器宿主是 .NET 7；本机只有 .NET 6/8/9，因此必须：

```powershell
$env:DOTNET_ROLL_FORWARD = "LatestMajor"
$env:NNCASE_PLUGIN_PATH = "<repo>\k230\model_convert\.venv\Lib\site-packages\nncase\modules\kpu"
```

否则会报：

```text
RuntimeError: Failed to initialize hostfxr: 0x80008096.
```

这是环境 workaround，不是官方支持矩阵的一部分；生产工具链应安装 .NET 7 或使用官方推荐的 Linux Docker 环境。

### 3.4 单独运行各阶段

```powershell
# 1) 导出（用 T05 的 algorithm/.venv）
algorithm\.venv\Scripts\python.exe k230\model_convert\export_t05_equivalent.py `
  --out k230\model_convert\artifacts\yolo11n_320_t05_equivalent.onnx `
  --json k230\model_convert\logs\export_t05_equivalent.json

# 2) 静态审计
k230\model_convert\.venv\Scripts\python.exe k230\model_convert\inspect_onnx.py `
  k230\model_convert\artifacts\yolo11n_320_t05_equivalent.onnx `
  --json k230\model_convert\logs\onnx_inspection.json

# 3) 编译
$env:DOTNET_ROLL_FORWARD="LatestMajor"
$env:NNCASE_PLUGIN_PATH="$PWD\k230\model_convert\.venv\Lib\site-packages\nncase\modules\kpu"
k230\model_convert\.venv\Scripts\python.exe k230\model_convert\convert_nncase.py

# 4) PC 数值对齐
k230\model_convert\.venv\Scripts\python.exe k230\model_convert\validate_kmodel.py
```

## 4. 关键证据

### 4.1 ONNX

- 路径：`k230/model_convert/artifacts/yolo11n_320_t05_equivalent.onnx`
- 大小：10,548,587 B
- SHA-256：`8d2feadfd12072b53c8f316cf1ba90749accd4c7569ccde38ba65f37f049e930`
- 输入：`images [1,3,320,320]`
- 输出：`output0 [1,84,2100]`
- opset：12；nodes：429；op types：19

### 4.2 kmodel

- 路径：`k230/model_convert/artifacts/yolo11n_320_t05_equivalent.kmodel`
- 大小：10,477,584 B
- SHA-256：`0f34073b9c73eba9a888fd57395fa6dd49348b4dd454b6c357fc3c7c3736bf47`
- 头：ASCII `LDMK`，hex `4c444d4b...`
- 编译：nncase 2.11.0，`target=k230`，7.464 s，`ok=true`（首次编译 8.615 s，差异为正常计时波动）

### 4.3 PC 数值对齐

- ORT 1.32.0 vs nncase K230 Simulator；
- 输入种子 20261124，`[1,3,320,320]`；
- 输出均为 `[1,84,2100]`；
- max abs `6.103515625e-05`，mean abs `1.33173098859468e-07`；
- `parity_ok=true`（atol 1e-4 / rtol 1e-3）；
- Simulator 单次耗时 7294.835 ms（最后一次 run；首次 4037.609 ms；PC CPU 模拟，**不是** K230 板端时延）。

### 4.4 T48 板端 runtime smoke

- 板卡：01Studio CanMV-K230-LP4-V3.0；COM16；CanMV v1.8-85 / MicroPython 3.4.0。
- 脚本：`board_runtime_smoke.py`（WPD 传到 `/sdcard/model_convert/`）。
- 加载：`550.268 ms`；单次推理：`68,640.86 ms`；同进程连续 3 次：`68,640.12 / 68,647.97 / 68,651.87 ms`，三次输出哈希相同；无预热下降。输出 `[1,84,2100]`，`dt_float32`。
- 输出 SHA-256：`9b45005bed013156d024b477ef106599f54974f62c33db082e40651cbfd467f5`。
- 输出前 8：`[3.999998, 12.0, 20.0, 28.0, 36.0, 44.0, 52.0, 60.0]`；后 4：`[0.0001562256, ...]`。
- host ORT 同输入抽查：first8 最大差 `2.0e-6`，last4 最大差 `3.16e-8`，min 差 `2.02e-8`，max 相同；输出哈希不同是 float32 字节级差异，不是结果错误。
- 68.64 s 说明该 float32 kmodel 不是实时路径；预热复测第 2/3 次仍 68.6 s，判定为 CPU/非实时路径。T13 必须用量化/uint8 + 摄像头重新实测，不能把本次当 KPU 性能结论。
- 证据：`logs/board_runtime_smoke.log`、`logs/board_runtime_warmup.log`、`logs/board_smoke_result.json`、`logs/board_smoke_result_warmup.json`、`logs/board_host_compare.json`、`docs/k230/reports/2026-11-30_T48_board_kmodel_smoke.md`。

### 4.5 已知工具问题（不隐藏）

1. 首次 validate 在结果 JSON 写完后，进程在 .NET finalizer 阶段退出 `-1073741819`（0xC0000005）；`validate_kmodel.py` 默认在 flush 后 `os._exit(code)`，复跑退出 0。首次日志保留为 `logs/kmodel_validation_first_run.json`。
2. `k230_cmodel_cli.exe --help` 在本机退出 `-1073740791`，未使用。
3. `uv pip install nncase_kpu...whl` 报 “No .dist-info directory found”；`pip install --target` 又因 `nncase` 已存在而不复制插件模块。`setup_env.ps1` 改为直接解压 wheel，这是当前可复现的安装方式。
4. 两次随机初始化导出 SHA 不同（见 §2）。

### 4.6 T51 uint8 PTQ 板端 smoke

- 量化脚本：`quantize_nncase.py`；PTQ `uint8/uint8`、`Kld`、32 张**合成**校准图、seed 20261130。
- kmodel：`artifacts/yolo11n_320_t05_uint8.kmodel`，3,073,312 B，SHA-256 `bf842149a4c8442a80aead071d009a7f637ad28bf62a845e040084b328d34fa5`；PTQ 36.428 s。
- 板端：load 773.399 ms；3 次推理 21.068 / 21.060 / 20.943 ms；输出 `[1,84,2100]` `dt_float32`，三次 SHA 相同。
- 相对 T48 float32 的 68,640.86 ms 约 **3,258×**；速度表明已走量化/KPU 路径，但无 profiler 直接读数。
- **合成校准、非真实数据、精度无意义**；不是 T11/T13 验收。详见 `docs/k230/reports/2026-11-30_T51_uint8_kpu_probe.md`。
- 证据：`logs/nncase_quantize.json`、`logs/quantize_stdout.log`、`logs/board_quant_smoke.log`、`logs/board_quant_result.json`。

### 4.7 T11 训练后 4 类模型 uint8 PTQ

- 输入：`algorithm/train/exports/t08_yolo11n_320.onnx`，10,540,220 B，SHA-256 `d8f4a8b6…f453`，opset 12，`[1,3,320,320]` → `[1,8,2100]`（4 类 + 4 坐标）。
- 校准：`prepare_t11_calibration.py`，**64 张真实 K230 图**（crack/dent/scratch/stain 各 10 + good 24），RGB letterbox 320×320 灰 114，`[0,1]` NCHW float32；`.npy` SHA `a58436ee…57a2`，manifest `logs/t11_calibration_manifest.json`。
- 量化：`quantize_t11.py`，uint8/uint8、Kld、`input_mean=0,input_std=1`；编译 55.168 s，kmodel **3,079,728 B**，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb`。
- FP32 对照：`compile_t11.py`，10,436,296 B，仅体积对照，未做板端实时性结论。
- 板端：`board_t11_smoke.py`（WPD 上传），load 728.028 ms；3 次 forward 19.252/18.906/18.782 ms；输出 `[1,8,2100]`，三次 SHA 相同；三次输出 SHA `7dc5c53d…622c`。
- 内存：heap 4,127,776 → 加载后 1,042,592 → 3 次后 1,027,200 B；kmodel+input+output ≈ 4.38 MB；LP4 1 GB 余量充足；SD 空闲约 55.9 MiB。
- 精度：**未评估**；PC 端 uint8 Simulator 加载失败（`The specified module could not be found.`），无量化误差数字；不得把 18.8 ms 当端到端 FPS。
- 报告：`docs/k230/reports/2026-12-01_T11_k230_kpu_convert.md`。

## 5. 文件说明

| 路径 | 作用 |
|---|---|
| `export_t05_equivalent.py` | 复现 T05 配方，导出 T05-equivalent ONNX |
| `inspect_onnx.py` | 静态算子/IO/opset/风险算子审计 |
| `convert_nncase.py` | nncase 2.11 `target=k230` 编译，失败也写 JSON |
| `validate_kmodel.py` | ORT vs K230 Simulator 数值对齐 |
| `setup_env.ps1` | 创建 venv、安装 generic nncase、解压 K230 插件 |
| `run_all.ps1` | 四阶段一键复现 |
| `requirements.txt` | Python 依赖与 kpu wheel 说明 |
| `artifacts/` | ONNX/kmodel（本地生成，`.gitignore` 忽略） |
| `logs/` | 命令输出与 JSON 证据（本地生成，`.gitignore` 忽略 `*.log`） |
| `board_runtime_smoke.py` | T48 板端加载 + 单次推理 smoke（不接摄像头） |
| `compare_board_host.py` | T48 板端结果与 host ORT 的采样点抽查 |
| `quantize_nncase.py` | T51 PTQ uint8 量化（合成校准，仅速度可行性） |
| `board_quant_smoke.py` | T51 板端 uint8 kmodel 加载 + 3 次推理 |
| `prepare_t11_calibration.py` | T11 真实 K230 图校准集（64 张，4 类+good） |
| `compile_t11.py` | T11 FP32 对照 kmodel 编译 |
| `quantize_t11.py` | T11 训练后 4 类模型 uint8/Kld PTQ |
| `board_t11_smoke.py` | T11 板端加载 + 3 次推理 |
| `compare_t11_quant.py` | T11 ORT vs uint8 Simulator 对拍尝试（PC 端失败，保留证据） |
| `docs/k230/reports/2026-11-30_T48_board_kmodel_smoke.md` | T48 板端 smoke 报告 |
| `docs/k230/reports/2026-11-30_T51_uint8_kpu_probe.md` | T51 uint8/KPU 速度探测报告 |

## 6. 边界与后续

- T48 已在真实 K230 上完成 kmodel 加载和一次 float32 随机输入推理，输出采样点与 ORT 一致；但单次 68.64 s，**不是**实时/T13 结论；
- T51 用合成校准生成 uint8 PTQ kmodel，板端 3 次约 21 ms；**精度未评估**，合成校准不能代表真实缺陷分布；
- 未接摄像头，未做 AI2D/NMS/精度评估，未测板端 FPS/内存/功耗；
- 未训练缺陷模型，未使用真实缺陷数据；
- 未修改 `algorithm/**`，未提交 git；
- T11 已用 T08 训练后模型完成 uint8 PTQ + 板端 smoke；**精度未评估**，T13 的推理应按 T11 产物接入 AI2D/摄像头链路，并实测端到端 FPS；
- 若训练后模型出现不支持算子，用 `inspect_onnx.py` 的 risk_ops + `convert_nncase.py` 的 stage/error 定位，再考虑 ONNX 简化、算子替换或输入尺寸调整。