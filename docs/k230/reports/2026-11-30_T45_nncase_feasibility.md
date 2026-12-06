# T45 — K230 NNCase 工具链与 YOLO11n ONNX 转换可行性预研

- 任务：t45（不替代 T11）
- 执行：k230_agent，attempt 1 `f433ff38-91fb-402c-9238-db3caff968ba`
- 日期：2026-11-30
- 状态：**BUILD_PASSED — ONNX 静态审计 + NNCase 2.11.0 K230 编译 + PC Simulator 数值对齐；K230 板端推理 UNVERIFIED，不是 VERIFIED**
- 范围：仅写 `k230/model_convert/**`、`docs/k230/**`；未改 `algorithm/**`，未训练，未 commit

## 1. 结论

YOLO11n 的 **随机初始化** ONNX（opset 12，320×320）可以由 NNCase **2.11.0** 编译为 `target=k230` 的 kmodel；429 个节点、19 种算子全部被编译器接受，没有触发不支持算子错误。生成的 kmodel 可在 nncase K230 Simulator 中加载，并与 ONNX Runtime 在 `atol=1e-4`、`rtol=1e-3` 下数值对齐：

| 指标 | 结果 |
|---|---|
| ONNX 输入/输出 | `[1,3,320,320]` → `[1,84,2100]` |
| ONNX 大小 | 10,548,587 B |
| ONNX SHA-256 | `8d2feadfd12072b53c8f316cf1ba90749accd4c7569ccde38ba65f37f049e930` |
| kmodel 大小 | 10,477,584 B |
| kmodel SHA-256 | `0f34073b9c73eba9a888fd57395fa6dd49348b4dd454b6c357fc3c7c3736bf47` |
| kmodel 头 | `LDMK`（hex `4c444d4b...`） |
| NNCase 版本 | 2.11.0 |
| 编译结果 | `ok=true`，`target=k230`，7.464 s（首次 8.615 s） |
| Simulator 输出 | `[1,84,2100]` |
| max abs error | `6.103515625e-05` |
| mean abs error | `1.33173098859468e-07` |
| `parity_ok` | `true`（atol 1e-4 / rtol 1e-3） |

**这不是实机推理结论。** 没有 K230 板端加载、没有摄像头、没有板端时延/内存/功耗；也没有训练后的缺陷模型精度。

## 2. Preflight

检查项与发现：

1. **任务板**：t45 已分配，kind=work，依赖/范围明确；未发现重复任务。T11 仍等训练模型，本任务不替代 T11。
2. **已有实现**：`k230/` 下只有 `camera_lcd/`、`trigger/`、`datasets/`、`docs/`，没有既有 `model_convert/` 脚本或 NNCase 转换记录；未重复造轮子。
3. **T05 资产**：`docs/algorithm/reports/2026-11-24_T05_env_toolchain.md` 明确记录 YOLO11n ONNX 为 10.1 MiB、opset 12、`[1,3,320,320]`、`[1,84,2100]`、2,616,248 参数、1.6 GFLOPs；但 `.pt/.onnx` 被 `.gitignore` 忽略，`algorithm/artifacts` 只有 smoke test 报告，**原始 T05 ONNX 不在仓库中**。
4. **环境**：PATH 的 `python` 是 `C:\Espressif\tools\python\python.exe` 3.11.15，未安装 nncase/onnx/onnxruntime；T05 使用 `algorithm/.venv`（Python 3.12.13、ultralytics 8.4.218、onnx 1.23.2、onnxruntime 1.32.0、numpy 1.26.4），本任务只读复用。
5. **复用/重写决定**：复用 T05 导出配方与 `algorithm/.venv`；复用官方 NNCase wheel 和官方 K230 plugin，不自己实现转换器；只新增本目录脚本。因原始 ONNX 缺失，新增 `export_t05_equivalent.py` 复现 T05 配方，并明确标注 **T05-equivalent**，不冒充原文件。
6. **范围确认**：不训练、不改 `algorithm/**`、不生成最终数据集、不接板、不 commit；报告写入 `docs/k230/reports/`。

## 3. 输入来源与“T05 等效”声明

T05 的导出配方（报告原文）：

```text
YOLO("yolo11n.yaml") 随机初始化
format=onnx, imgsz=320, opset=12, simplify=False, device=cpu, amp=False
```

`k230/model_convert/export_t05_equivalent.py` 使用同一配方和同一套库版本（Python 3.12.13 / torch 2.6.0+cu124 / ultralytics 8.4.218 / onnx 1.23.2 / numpy 1.26.4），设置 `torch.manual_seed(20261124)` 与 numpy seed，导出结果：

- 10,548,587 B（10.1 MiB），与 T05 报告一致；
- `2,616,248` 参数、`1.6` GFLOPs（ultralytics 摘要输出）；
- 输入 `images [1,3,320,320]`，输出 `output0 [1,84,2100]`；
- opset 12，429 nodes，19 op types。

**重要限制**：即使固定 seed，两次随机初始化导出仍得到不同 SHA-256：

- 主产物：`8d2feadf…f049e930`
- 复跑：`d0d57ca1…ac515f4`

因此本报告只对“本次导出的图结构和算子集合”负责，不声称 T05 原文件可字节级复现，也不把该哈希当作 T05 的原始哈希。可行性结论不依赖某个固定随机权重。

## 4. 环境搭建

### 4.1 版本

| 组件 | 版本/来源 |
|---|---|
| Python | 3.12.13（NNCase venv） |
| uv | 0.10.11 |
| nncase | 2.11.0（PyPI，generic compiler） |
| nncase-kpu | 2.11.0 Windows wheel（GitHub release） |
| onnx | 1.23.2 |
| onnxruntime | 1.32.0 |
| numpy | 2.5.5（nncase venv） |
| .NET | 6.0.11 / 8.0.14 / 9.0.16；无 .NET 7 |

### 4.2 K230 target 的来源

PyPI 的 `nncase==2.11.0` 只注册 `cpu` target，`nncase.check_target("k230")` 为 `False`。K230 target 在单独的 `nncase_kpu` wheel 中：

- 文件：`nncase_kpu-2.11.0-py2.py3-none-win_amd64.whl`
- 来源：`https://github.com/kendryte/nncase/releases/download/v2.11.0/`
- 大小：1,335,445 B
- SHA-256：`D62AFE4EF25A5C0046C9F06A5165E7AA97F14B3F64180005E4C2B58D182A88F8`
- 关键内容：`nncase/modules/kpu/Nncase.Modules.K230.dll`（1,435,136 B）

安装方式：`uv pip install` 直接安装该 wheel 会报 `No .dist-info directory found`；`pip install --target` 又因 `nncase` 已存在而不复制插件模块。可复现做法是解压 wheel，把 `nncase/modules/kpu/` 及根目录 DLL/EXE 放入 venv 的 `site-packages`。`setup_env.ps1` 已实现并校验 SHA-256。

### 4.3 .NET 7 宿主问题

nncase 2.11 的编译器宿主是 .NET 7，本机只有 .NET 6/8/9：

```text
RuntimeError: Failed to initialize hostfxr: 0x80008096.
```

使用：

```powershell
$env:DOTNET_ROLL_FORWARD = "LatestMajor"
```

让 .NET 8/9 承载 .NET 7 应用后，`nncase.check_target("k230") == True`，编译/模拟器均可用。这是环境 workaround，不是官方支持矩阵；生产工具链应安装 .NET 7 或使用官方 Linux Docker 环境。

## 5. 静态审计

`inspect_onnx.py` 结果（`logs/onnx_inspection.json`）：

- opset：12
- IR version：7
- nodes：429
- inputs：`images [1,3,320,320]`，dtype float32
- outputs：`output0 [1,84,2100]`，dtype float32
- op histogram：

```text
Add 17, Concat 21, Constant 26, Conv 88, Div 2, Gather 1,
Identity 76, MatMul 2, MaxPool 3, Mul 81, Reshape 11, Resize 2,
Shape 1, Sigmoid 78, Slice 2, Softmax 2, Split 10, Sub 2, Transpose 4
```

- `risk_ops`：空。没有 NMS、If/Loop/Scan、GridSample、ScatterND、TopK、NonZero 等高风险算子。
- shape inference：成功。

说明：`risk_ops` 为空只是静态审计结论；最终支持性由实际编译结果确认（见 §6）。

## 6. NNCase 编译

命令：

```powershell
$env:DOTNET_ROLL_FORWARD="LatestMajor"
$env:NNCASE_PLUGIN_PATH="<repo>\k230\model_convert\.venv\Lib\site-packages\nncase\modules\kpu"
k230\model_convert\.venv\Scripts\python.exe k230\model_convert\convert_nncase.py
```

结果（`logs/nncase_compile.json`）：

```json
{
  "target": "k230",
  "stage": "done",
  "ok": true,
  "nncase_version": "2.11.0",
  "elapsed_s": 7.464,
  "kmodel_size_bytes": 10477584,
  "kmodel_sha256": "0f34073b9c73eba9a888fd57395fa6dd49348b4dd454b6c357fc3c7c3736bf47"
}
```

- 没有出现算子不支持、shape 推断失败或内存不足错误。
- `Compiler.import_onnx`、`compile()`、`gencode()` 三个阶段均完成。
- kmodel 头为 `LDMK`，不是空文件/伪造文件。
- 首次编译耗时 8.615 s，后续 7.464 s；差异为正常计时波动。

## 7. PC 侧数值校验

`validate_kmodel.py` 用固定种子生成输入，分别跑 ORT 与 nncase K230 Simulator：

```powershell
k230\model_convert\.venv\Scripts\python.exe k230\model_convert\validate_kmodel.py
```

结果（`logs/kmodel_validation.json`）：

- simulator load：成功；inputs=1，outputs=1
- input shape：`[1,3,320,320]`
- output shape：`[1,84,2100]`（ORT 与 simulator 一致）
- max abs error：`6.103515625e-05`
- mean abs error：`1.33173098859468e-07`
- `parity_ok=true`（atol 1e-4，rtol 1e-3）
- simulator 单次耗时：7294.835 ms（最后一次；首次 4037.609 ms）——PC CPU 模拟，不是板端延迟
- `teardown`：`os._exit after flush`

### 7.1 已知工具问题

1. 首次 validate 在结果 JSON 写完后，进程在 .NET finalizer 退出 `-1073741819`（0xC0000005）。`validate_kmodel.py` 默认在 flush 后 `os._exit(code)`，复跑 exit 0；首次 JSON 保留在 `logs/kmodel_validation_first_run.json`。
2. `k230_cmodel_cli.exe --help` 在本机退出 `-1073740791`，未使用；不影响 Python API 编译/模拟器。
3. 上述问题均记录在日志中，未隐藏、未用“重试成功”覆盖首次失败。

## 8. 可复现命令与退出码

| 命令 | 退出码 | 关键输出 |
|---|---:|---|
| `algorithm\.venv\Scripts\python.exe k230\model_convert\export_t05_equivalent.py ...` | 0 | ONNX 10,548,587 B，SHA `8d2feadf…` |
| `python k230\model_convert\inspect_onnx.py ...` | 0 | 429 nodes，19 op types，risk_ops=[] |
| `python k230\model_convert\convert_nncase.py` | 0 | `ok=true`，kmodel 10,477,584 B |
| `python k230\model_convert\validate_kmodel.py` | 0 | `parity_ok=true`，max abs 6.10e-05 |
| `powershell -File k230\model_convert\setup_env.ps1` | 0 | `nncase 2.11.0 k230_target True` |
| `powershell -File k230\model_convert\run_all.ps1 -SkipExport` | 0 | 四阶段通过，BUILD_PASSED |
| `$files = Get-ChildItem k230\model_convert\*.py; python -m py_compile @files` | 0 | 全部脚本语法通过 |

说明：`setup_env.ps1` 会重新安装/解压依赖，已在本机实际执行并通过；`run_all.ps1 -SkipExport` 保留已验证 ONNX，重跑 inspect→compile→validate，避免随机初始化导致 ONNX 哈希变化。完整 `run_all.ps1`（含 export）也已单独验证 export 阶段，但会生成不同随机权重的 ONNX。

## 9. 验收对照

| 验收要求 | 结果 | 证据 |
|---|---|---|
| Preflight：已有脚本/版本/依赖 | 通过 | §2；`k230/` 无既有 model_convert |
| ONNX 输入输出/opset/算子静态检查 | 通过 | `logs/onnx_inspection.json` |
| 尝试 NNCase 转 K230 kmodel，记录日志/退出码/大小/SHA | 通过 | `logs/nncase_compile.json`；exit 0 |
| 失败时给最小失败用例/缺失依赖/替代方案 | 不适用（本次编译成功） | 环境失败路径见 §4；`convert_nncase.py` 对任何异常写 stage/type/message |
| 得到 kmodel 只做 PC 侧校验 | 通过 | `logs/kmodel_validation.json`；`note` 明确非板端 |
| 不伪造 kmodel/实机结果 | 通过 | 无板端声明；原始 T05 缺失已披露 |
| 交付脚本/日志/产物/报告 | 通过 | `k230/model_convert/`；本报告 |
| 只写允许目录、不 commit | 通过 | `git status --short -- k230` 仅未跟踪目录；无 commit |

## 10. 产物与证据

本地生成、被 `.gitignore` 忽略（不提交）：

| 路径 | 说明 |
|---|---|
| `k230/model_convert/artifacts/yolo11n_320_t05_equivalent.onnx` | 10,548,587 B；SHA `8d2feadf…` |
| `k230/model_convert/artifacts/yolo11n_320_t05_equivalent.kmodel` | 10,477,584 B；SHA `0f34073b…` |
| `k230/model_convert/artifacts/recheck/…onnx` | 复跑样本；SHA `d0d57ca1…`，用于说明非确定性 |
| `k230/model_convert/logs/export_t05_equivalent.json` | 导出 provenance/IO/哈希 |
| `k230/model_convert/logs/onnx_inspection.json` | 静态审计 |
| `k230/model_convert/logs/nncase_compile.json` | 编译结果/耗时/哈希 |
| `k230/model_convert/logs/kmodel_validation.json` | PC 数值对齐 |
| `k230/model_convert/logs/kmodel_validation_first_run.json` | 首次退出异常但结果有效的记录 |
| `k230/model_convert/logs/*_stdout.log` | 各阶段原始 stdout/stderr |
| `k230/model_convert/logs/setup_env_stdout.log` | setup 脚本执行记录 |

可提交的源码/文档：

- `k230/model_convert/export_t05_equivalent.py`
- `k230/model_convert/inspect_onnx.py`
- `k230/model_convert/convert_nncase.py`
- `k230/model_convert/validate_kmodel.py`
- `k230/model_convert/setup_env.ps1`
- `k230/model_convert/run_all.ps1`
- `k230/model_convert/requirements.txt`
- `k230/model_convert/README.md`
- `docs/k230/reports/2026-11-30_T45_nncase_feasibility.md`

## 11. 边界、风险与后续

**证明了的：**

- 该 YOLO11n 图的 19 种算子/形状可被 nncase 2.11.0 接受并生成 K230 kmodel；
- kmodel 结构有效（`LDMK`），可在 K230 Simulator 加载；
- 在固定输入下，Simulator 与 ORT 输出数值对齐（max abs 6.1e-05）。

**没有证明的：**

- 训练后缺陷模型的精度/mAP；
- K230 板端推理时延、内存占用、功耗、温升；
- 摄像头 → 预处理 → kmodel → 后处理的端到端链路；
- 其他算子组合、动态 shape、NMS 后处理在 K230 上的支持性；
- 随机初始化 ONNX 的字节级可复现性。

**风险：**

1. 原始 T05 ONNX 缺失，本任务用的是 T05-equivalent；T11 产出训练模型后必须重新导出/转换，不能直接拿本 kmodel 做精度结论。
2. nncase 2.11 Windows 环境依赖 .NET 7 + 手工 K230 plugin；生产复现建议 Linux Docker/官方 k230-builder，避免 Windows finalizer/hostfxr 问题。
3. 本 kmodel 输出是原始 `[1,84,2100]`，不含 NMS；T13 需要自行实现/移植后处理并验证。
4. 随机初始化模型只适合转换可行性，不适合任何精度/阈值评估。

**后续：**

- T11 产出训练后 ONNX 后，复用 `inspect_onnx.py` + `convert_nncase.py`，记录新的算子/哈希/编译日志；
- T13 在板端加载 kmodel，测真实时延/内存，并完成摄像头预处理与后处理；
- 若训练模型出现不支持算子，按 `convert_nncase.py` 的 `stage/error_type/error` 定位，再考虑 ONNX 简化、算子替换、输入尺寸调整；不得修改 T05 原报告或伪造 kmodel。

## 12. 声明

- 本任务没有 K230 板端推理结果，没有真实缺陷图片，没有训练；
- 没有修改 `algorithm/**`，没有 commit；
- 所有哈希、耗时、退出码来自本机实际命令/日志；首次 validate 的异常退出已如实记录，未用成功复跑覆盖。