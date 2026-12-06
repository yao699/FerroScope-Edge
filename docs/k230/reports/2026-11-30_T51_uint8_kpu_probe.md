# T51 — K230 uint8 PTQ 量化与 KPU 速度探测（预研）

日期：2026-11-30
任务：t51，attempt `4b44c3fd-c6b4-4f32-aabe-214f24d2934f`
结论：**BUILD_PASSED / BOARD QUANT SMOKE PASS（load + 3 次推理）/ T11、T13 未评估**
边界：合成校准、非真实数据、精度无意义；不是 T11/T13 验收，不声称端到端 FPS 或检测精度。

## 1. 结论先行

| 项目 | 结果 | 证据 |
|---|---|---|
| 输入 ONNX | T45-equivalent YOLO11n，10,548,587 B，SHA-256 `8d2feadf…` | `artifacts/yolo11n_320_t05_equivalent.onnx` |
| 量化方式 | NNCase 2.11 PTQ，uint8 权重/激活，Kld 校准 | `quantize_nncase.py` |
| 校准数据 | **合成** `RandomState(20261130).rand(32,1,3,320,320)`，32 张，float32 | `logs/nncase_quantize.json` |
| uint8 kmodel | **3,073,312 B**，SHA-256 `bf842149a4c8442a80aead071d009a7f637ad28bf62a845e040084b328d34fa5` | `artifacts/yolo11n_320_t05_uint8.kmodel` |
| PTQ 编译 | `ok=true`，36.428 s，target `k230`，header `LDMK` | `logs/nncase_quantize.json` |
| 板端加载 | **773.399 ms**，kmodel SHA 与 host 一致 | `logs/board_quant_smoke.log` |
| 板端推理 | **21.068 / 21.060 / 20.943 ms**，输出 `[1,84,2100]`，`dt_float32` | `logs/board_quant_result.json` |
| 相对 T48 float32 | 68,640.86 ms → 21.068 ms，约 **3,258×** 加速 | T48/T51 日志 |
| 是否 KPU | **速度强烈表明已走量化/KPU 路径**；无 profiler 直接读数，不作硬件计数器断言 | 本文 §5 |
| 精度 | **未评估**；合成校准、随机初始化模型，无意义 | 本文 §6 |

**一句话**：uint8 PTQ 把板端单次前向从 68.6 s 降到约 21 ms，证明 K230 上“float32 kmodel 是 CPU/非实时路径、量化模型才是有希望的实时路径”；但这是随机初始化模型 + 合成校准的 runtime smoke，不能当作 T13 的检测精度/FPS 验收。

## 2. Preflight

- 任务板：t51 已由 k230_agent claim，attempt `4b44c3fd-c6b4-4f32-aabe-214f24d2934f`；依赖 T45/T48 结果已存在。
- 既有资产：`artifacts/yolo11n_320_t05_equivalent.onnx`（T45 等效产物）、`artifacts/yolo11n_320_t05_equivalent.kmodel`（T48 float32）、`convert_nncase.py`、nncase 2.11 venv、K230 plugin。
- 复用判断：复用 T45 ONNX 和 `convert_nncase.py` 的编译/环境处理；只新增 PTQ 与板端量化 smoke，不重写工具链。
- 范围：只写 `k230/model_convert/**`、`docs/k230/**`；不改 `algorithm/**`；不 commit；不启动 T11/T13；不碰光电任务。

## 3. 量化方法

`k230/model_convert/quantize_nncase.py`：

```text
PTQTensorOptions:
  samples_count = 32
  quant_type = uint8
  w_quant_type = uint8
  calibrate_method = Kld
  input_mean = 0.0
  input_std = 1.0
```

- 校准张量：`np.random.RandomState(20261130).rand(32,1,3,320,320).astype(np.float32)`；
- `ptq.set_tensor_data([[img] for img in images])`，单输入模型按 NNCase 期望的 `List[List[np.ndarray]]` 传入；
- `compiler.use_ptq(ptq)` 后 `compile()`、`gencode()`；
- 即使失败也写 JSON 的 `stage/error_type/error/traceback`，不伪造产物。

量化参数记录：

| 参数 | 值 |
|---|---|
| 输入 dtype（模型描述） | `dt_float32`（板端 `inputs_desc`） |
| 输出 dtype | `dt_float32`（反量化后的输出） |
| 权重/激活量化 | uint8 / uint8 |
| 校准方法 | Kld |
| 校准样本数 | 32 |
| 校准 seed | 20261130 |
| 校准数据 | 合成均匀噪声 `[0,1)`，**非真实图像** |
| 校准 tensor SHA-256 | `ef60155560ebabf1671ad7d5c546e7b1ac94094887040b66f6b525f784d0bf23` |

说明：NNCase 的 `inputs_desc` 仍显示 float32，说明运行时输入/输出以 float32 暴露、内部量化；本次板端脚本传入 uint8 zeros 也能被 `from_numpy` 接受并执行。未导出逐层 scale/zero-point 表（`export_quant_scheme` 未开启），因此本报告不列出逐层量化参数；这不影响“能否加载/速度”结论，但正式 T13 应导出并审查量化方案。

## 4. 板端结果

环境：01Studio CanMV-K230-LP4-V3.0；COM16；CanMV v1.8-85-g80daa49 / MicroPython 3.4.0；WPD 上传；`board_quant_smoke.py`；无摄像头、无 AI2D、无 NMS。

```text
T51_KMODEL size_bytes=3073312 sha256=bf842149...4fa5
T51_LOAD   load_ms=773.399 inputs_desc=[dt_float32, 1228800 B] outputs_desc=[dt_float32, 705600 B]
T51_INFER  run=1 infer_ms=21.068 output_shape=[1,84,2100] output_dtype=102
T51_INFER  run=2 infer_ms=21.060 output_shape=[1,84,2100] output_dtype=102
T51_INFER  run=3 infer_ms=20.943 output_shape=[1,84,2100] output_dtype=102
T51_DONE   ok=true
```

三次输出 SHA-256 均为
`f8e49b2f89ffbbb73278e47ed0b9876a56d99c5efe5767b457e908f1a967182c`，输出稳定；前 8 个值
`[3.71875, 11.15625, 19.82813, 27.26563, 35.9375, 43.375, 52.0625, 60.71875]`，min `-0.001651764`，max `466.0`。

内存：`gc.mem_free()` 前 4,126,016 B、后 4,121,344 B；kmodel 3.07 MB，当前 `/sdcard` 约 72 MB 可用，加载不成问题。

## 5. 与 T48 float32 对比 / KPU 判断

| 模型 | 输入 | load | 单次 infer | 输出 |
|---|---|---|---|---|
| T48 float32 kmodel | float32 `[1,3,320,320]` | 550.268 ms | 68,640.86 ms（3 次均 68.6 s） | `[1,84,2100]` float32 |
| T51 uint8 PTQ kmodel | uint8 `[1,3,320,320]` | 773.399 ms | 21.068 / 21.060 / 20.943 ms | `[1,84,2100]` float32 |

- 加速比：`68640.86 / 21.068 ≈ 3258×`；uint8 模型体积从 10,477,584 B 降到 3,073,312 B（约 29.3%）。
- 判断：21 ms 的量级与 K230 KPU 上的量化卷积路径一致；68.6 s 的 float32 路径则符合 CPU/非量化 fallback。**没有 profiler/硬件计数器直接证明“KPU 占用率”**，所以报告中写“速度表明走量化/KPU 路径”，不写“已用 profiler 确认 KPU 100%”。
- 注意：不要把 21 ms 直接换算成“47 FPS 端到端”。摄像头采集、AI2D 预处理、后处理/NMS、显示/串口都会增加时延；T13 必须测端到端。

## 6. 限制与风险（必须随结论一起引用）

1. **合成校准**：32 张均匀噪声不是产线图像，量化 scale 不代表真实缺陷分布；精度完全未评估。
2. **随机初始化模型**：T45 的 ONNX 是随机初始化 YOLO11n（T05 配方），不是训练后的缺陷模型；本结果只证明“图/算子/量化/运行时链路可行”，不证明检测能力。
3. **输入描述为 float32**：虽然传 uint8 数据可运行，但模型 I/O 仍以 float32 暴露；正式 T13 应明确预处理 dtype/归一化，避免 uint8→float 的隐式转换开销或语义偏差。
4. **未接摄像头/未做 AI2D/NMS**：无端到端 FPS、无检测框、无精度。
5. **未导出逐层量化表**：正式量化应开启 `export_quant_scheme` 并审查敏感层（Resize/Split/Softmax 等）。
6. **校准样本数 32** 仅为时间盒内的可行性探测；正式量化建议 100–300 张真实图像并按类别分层。

## 7. 复现命令与证据

```powershell
cd k230\model_convert
.\.venv\Scripts\python.exe quantize_nncase.py `
  --samples 32 --seed 20261130 --calibrate-method Kld
# exit 0
```

板端（WPD 上传 `board_quant_smoke.py` 与 kmodel 到 `/sdcard/model_convert/` 后）：

```powershell
python -m mpremote connect COM16 exec "exec(open('/sdcard/model_convert/board_quant_smoke.py').read())"
# exit 0
```

证据：

- `k230/model_convert/logs/nncase_quantize.json` — PTQ 参数、阶段、错误链、kmodel 哈希
- `k230/model_convert/logs/quantize_stdout.log` — host 量化 stdout
- `k230/model_convert/logs/board_quant_smoke.log` — 板端完整 stdout
- `k230/model_convert/logs/board_quant_result.json` — 板端 JSON（load/3×infer/shape/dtype/SHA）
- `k230/model_convert/artifacts/yolo11n_320_t05_uint8.kmodel` — 量化产物（本地，gitignore）

## 8. 建议

- **值得继续正式量化**：21 ms 与 68.6 s 的差距说明量化是 K230 实时化的必要条件；T13 应以训练后的 T11 模型 + 真实校准集重做 PTQ，并测端到端（摄像头→AI2D→KPU→后处理）。
- T13 的验收门槛应单独定义（例如端到端 ≥15 FPS、mAP/召回不低于阈值），不能引用本报告的 21 ms 作为通过依据。
- 若正式量化后精度下降明显，优先检查：校准集覆盖、输入归一化（mean/std）、Resize/Split/Softmax 敏感层、是否需要对检测头保留 float16/混合量化。