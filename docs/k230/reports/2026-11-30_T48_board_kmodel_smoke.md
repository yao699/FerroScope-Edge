# T48 — K230 板端 kmodel 加载与单次推理冒烟

- 任务：t48（依赖 T45；不替代 T13）
- 执行：k230_agent，attempt 1 `345d4484-026b-4e37-8059-a766f0c8e069`
- 日期：2026-11-30
- 状态：**BOARD_RUNTIME_SMOKE_PASS — 板端加载 + 单次随机输入推理成功；T13 端到端未评估，不是 VERIFIED**
- 范围：仅写 `k230/model_convert/**`、`docs/k230/**`；未接摄像头、未做预处理/NMS/精度评估、未改 `algorithm/**`、未 commit

## 1. 结论

T45 生成的 `yolo11n_320_t05_equivalent.kmodel` 已在真实 K230（01Studio CanMV-K230-LP4-V3.0）上通过 `nncase_runtime` 加载，并完成一次 `[1,3,320,320]` float32 随机输入推理。

| 项目 | 结果 |
|---|---|
| 板卡 | 01Studio CanMV-K230-LP4-V3.0 |
| 连接 | USB CDC，Windows `COM16`，`1209:abd1` |
| 固件 | CanMV v1.8-85-g80daa49 / MicroPython 3.4.0 |
| kmodel | 10,477,584 B，SHA-256 `0f34073b9c73eba9a888fd57395fa6dd49348b4dd454b6c357fc3c7c3736bf47` |
| 加载 | `550.268 ms`（首次）；预热复测 `550.208 ms` |
| 单次推理 | **`68,640.86 ms`（首次）；同进程连续 3 次 `68,640.12 / 68,647.97 / 68,651.87 ms`** |
| 输出 | `[1,84,2100]`，`dt_float32`，176,400 个 float |
| 输出 SHA-256 | `9b45005bed013156d024b477ef106599f54974f62c33db082e40651cbfd467f5` |
| 输出前 8 值 | `[3.999998, 12.0, 20.0, 28.0, 36.0, 44.0, 52.0, 60.0]` |
| 输出后 4 值 | `[0.0001562256, 0.0001562256, 0.0001562256, 0.0001562256]` |
| 输出 min / max | `9.765529e-06` / `480.0` |

**这证明的是：** kmodel 能被真实 K230 的 `nncase_runtime` 接受，输入张量可设置，`kpu.run()` 能返回形状正确的 float32 输出；输出采样点与 host ORT 一致（见 §4）。

**这不证明：** T13 端到端检测、摄像头链路、预处理/NMS、精度、实时 FPS、内存/功耗预算。68.64 s 的单次推理也**不能**作为 KPU 实时性能结论；T13 必须重新用训练后模型、量化/uint8 路径和摄像头实测。

## 2. Preflight

1. **任务板**：t48 已分配，依赖 T45；T13 仍等待训练后模型，本任务不替代 T13。
2. **已有实现**：`k230/model_convert/` 已有 T45 的 export/inspect/compile/validate 脚本、kmodel 与 PC 模拟器证据；没有板端 runtime 脚本，未重复造轮子。
3. **硬件/连接**：`Get-CimInstance Win32_SerialPort` 显示 `USB 串行设备 (COM16)`；`mpremote devs` 显示 `1209:abd1`；WPD 显示 `CanMV`。COM12/13/15 是 CH34x，不是本板 REPL。
4. **板端 API**：`import nncase_runtime as nn` 可用；`import nncase` 不可用（`ImportError: no module named 'nncase'`）。`nn.kpu()` 提供 `load_kmodel`、`inputs_size`、`inputs_desc`、`outputs_size`、`outputs_desc`、`set_input_tensor`、`get_input_tensor`、`get_output_tensor`、`run`、`release`。
5. **范围确认**：只做 runtime smoke；不接摄像头、不跑 AI2D、不做 NMS、不评估精度；只写 `k230/model_convert/**`、`docs/k230/**`；不 commit。

## 3. 板端脚本与传输

### 3.1 脚本

`k230/model_convert/board_runtime_smoke.py`：

- 读取 `/sdcard/model_convert/yolo11n_320_t05_equivalent.kmodel`；
- 用 `hashlib.sha256().digest()` + `ubinascii.hexlify()` 计算 SHA（MicroPython 的 `sha256` 没有 `.hexdigest()`）；
- 构造确定性伪随机输入 `sin(arange(307200) * 0.001) * 0.5`，reshape `[1,3,320,320]`；
- `kpu.set_input_tensor(0, nn.from_numpy(x))` → `kpu.run()` → `kpu.get_output_tensor(0).to_numpy()`；
- 记录加载/推理时间、输出 shape/dtype/SHA/前 8/后 4/min/max、内存前后；
- 输出 JSON 到 `/sdcard/model_convert/board_smoke_result.json`；
- 不初始化摄像头、不初始化 LCD、不做 AI2D/NMS。

板端兼容性修正（真实踩坑）：

- `ulab.numpy` 没有 `float32` 属性，只有 `float`；改用 `dtype=np.float`；
- ulab ndarray 没有 `.min()/.max()` 方法；改用 `np.min(flat)` / `np.max(flat)`；
- 不能依赖 `hashlib.sha256(...).hexdigest()`；改用 `ubinascii.hexlify(digest.digest())`。

### 3.2 10 MB 文件传输

- `mpremote fs cp local :/sdcard/...` 对 10 MB kmodel 失败：`mpremote: unexpected read during raw paste: b''`；
- `mpremote fs cp :/sdcard/... local` 读取方向可用；
- 最终使用 CanMV WPD（Windows Shell.Application）：定位 `CanMV` → `sdcard` → `model_convert`，`CopyHere(local, 0x14)`；等待约 20 s 后用板端 `os.stat` 校验大小 10,477,584 B、头部 `4c444d4b...`；
- 这是当前 Windows 环境下可复现的 10 MB 传输方式；串口 raw paste 对大文件不可靠。

## 4. 数值抽查（PC ORT vs 板端）

用同一输入公式在 host 侧运行 `onnxruntime` 1.32.0：

| 采样点 | 板端 | host ORT | 绝对差 |
|---|---|---|---|
| first8[0] | 3.999998 | 4.0 | 2.0e-6 |
| first8[1] | 12.0 | 12.0 | 0 |
| last4[0] | 0.0001562256 | 0.00015619397 | 3.16e-8 |
| min | 9.765529e-06 | 9.745359e-06 | 2.02e-8 |
| max | 480.0 | 480.0 | 0 |

- 板端输出 SHA 与 host 输出 SHA **不同**（`9b4500…` vs `a0a6ef…`），原因是 float32 数值在字节级存在微小差异；不能把哈希不同误读为结果错误。
- 板端输入 SHA `476564…` 与 host 输入 SHA `cd1c7d…` 也不同，但前 4 个输入值一致；这是 ulab 浮点序列化/表示的差异，未用于数值结论。
- 本比较只是**记录点的抽查**，不是完整 176,400 个输出的 max-abs 比较；完整比较留给 T13/T14。

证据：`k230/model_convert/logs/board_host_compare.json`。

## 5. 为什么 68.64 s 不能当作 KPU 实时性能

本次 kmodel 的输入/输出描述都是 `dt_float32`。板端确实完成了推理且数值与 ORT 对齐，但单次 68.64 s 远高于可接受实时范围。当前证据只能说明：

1. float32 kmodel 能在板端 runtime 跑通；
2. 该路径**不是**一个可用的实时检测路径；
3. 可能原因包括 float32 未被 KPU 高效执行、runtime 走了 CPU/低效实现、或模型未量化；本次没有做 profiler，**不把原因写成已证实结论**。

### 5.1 预热复测（2026-11-30，captain 要求）

在同一 K230 进程、同一 kmodel 上，加载一次后连续执行 3 次相同 `[1,3,320,320]` 输入：

| run | infer_ms | 输出 shape | 输出 SHA-256 |
|---|---|---|---|
| 1 | 68,640.12 | `[1,84,2100]` | `9b45005b…` |
| 2 | 68,647.97 | `[1,84,2100]` | `9b45005b…` |
| 3 | 68,651.87 | `[1,84,2100]` | `9b45005b…` |

第 2/3 次相对第 1 次没有下降（反而 +7.85 / +11.75 ms），三次输出哈希完全相同。据此判定：**float32 板端运行时为 CPU/非实时路径，T13 必须用 uint8 量化模型 + KPU 路径重测**；本次不尝试优化该 float32 路径。

证据：`logs/board_runtime_warmup.log`、`logs/board_smoke_result_warmup.json`。

T13 的建议路径：

- 使用训练后模型做 **uint8/int8 量化**（PTQ/QAT）后再编译；
- 用 AI2D 做摄像头预处理，直接喂 KPU；
- 先测单帧延迟，再测 30 帧 FPS、内存、温升；
- 对比官方 `yolov8n_320.kmodel` 的板端延迟作为基线（本次未完成，因 `mpremote` raw paste 失败，未把官方模型跑起来）。

## 6. 复现命令

```powershell
# 1) 板端脚本已通过 WPD 放到 /sdcard/model_convert/board_runtime_smoke.py
python -m mpremote connect COM16 exec "exec(open('/sdcard/model_convert/board_runtime_smoke.py').read())"

# 2) 取回结果
python -m mpremote connect COM16 fs cp :/sdcard/model_convert/board_smoke_result.json `
  k230/model_convert/logs/board_smoke_result.json

# 3) host 抽查
cd k230/model_convert
.\.venv\Scripts\python.exe compare_board_host.py
```

实际退出码：板端 `exec` 0；host compare 0。板端 stdout 与 JSON 见：

- `k230/model_convert/logs/board_runtime_smoke.log`
- `k230/model_convert/logs/board_runtime_warmup.log`
- `k230/model_convert/logs/board_smoke_result.json`
- `k230/model_convert/logs/board_smoke_result_warmup.json`
- `k230/model_convert/logs/board_host_compare.json`

## 7. 边界与后续

| 项目 | 状态 |
|---|---|
| kmodel 板端加载 | **PASS**（真实 COM16） |
| 单次随机输入推理 | **PASS**（形状/采样值与 ORT 一致） |
| 推理时延可用性 | **FAIL / 不作为实时结论**（68.64 s） |
| 摄像头 + AI2D + NMS | 未执行 |
| 检测精度 | 未评估 |
| T13 端到端 | 未评估，不得声称通过 |
| 官方 uint8 基线 | 未完成（传输限制） |

本任务没有 commit，没有修改 `algorithm/**`，没有生成最终数据集，也没有启动 t13/t39。