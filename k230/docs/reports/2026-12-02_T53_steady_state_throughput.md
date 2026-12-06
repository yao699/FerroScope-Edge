# T53 — K230 端到端稳态吞吐与低曝光验证

**结论：`BLOCKED: camera streaming + KPU/AI2D concurrent operation resets the K230 USB/board`**

- 任务：t53，attempt 1 `92bee854-ba8b-480a-898e-507eccc93f97`
- 日期：2026-12-01（任务约定的报告名日期为 2026-12-02）
- 板卡：01Studio CanMV-K230-LP4-V3.0，COM16，CanMV v1.8-85-g80daa49
- 相机：OV5647，`Sensor(id=2)`
- 模型：`/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel`，3,079,728 B，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb`
- 状态：**代码已实现，板端稳态测量未完成；不是 IMPLEMENTED 验收，不是 VERIFIED。**

## 1. 目标与边界

在模型常驻、相机持续 `run()`、触发只做 `snapshot()` 的前提下，测量：

1. N≥30 次软件脉冲触发的逐段耗时与 p50/p95；
2. 含 JPEG 保存 / 不含保存两种稳态 FPS；
3. ≥5 分钟 `gc.mem_free()` 曲线；
4. ≤8 ms 低曝光可达值与成像质量。

边界：只写 `k230/**`；不 commit；真实光电传感器未接线，硬件触发只能标 UNVERIFIED；不得用单帧 inference 换算 FPS；不得为规避复位而丢弃失败 run。

## 2. Preflight

- 阅读 T13 报告/证据、T11 kmodel 报告、t36 触发逻辑、`k230/kpu_pipeline/t13_pipeline.py`。
- 现有 T13 冷启动链路已验证：4 次软件触发成功，total 1853–1867 ms，stop≈996 ms、load≈737–743 ms；本次要把这两项移出测量路径。
- 板端确认：COM16 / CanMV v1.8-85 / `/sdcard/libs/{YOLO,AIBase,AI2D,Utils}.py` / T11 kmodel 均在。
- 复用：`trigger_logic.DebouncedTrigger`、`TriggerSession`、官方 `libs.YOLO.YOLO11`；未重写模型/后处理。

## 3. 实现

### 3.1 代码

`k230/kpu_pipeline/steady_state.py`：

- `load_yolo()`：只调用一次 `YOLO11(...)` + `config_preprocess()`；`model_loads=1`。
- `open_sensor()`：`Sensor(id=2)` → chn1 400×300 RGB565 → `MediaManager.init()` → `run()`；**不调用 `sensor.stop()`**。
- `PulseSource`：软件低脉冲 30 ms，经 `DebouncedTrigger` 10 ms 去抖 / 20 ms 释放后产生 trigger；GPIO 路径复用同一逻辑。
- `capture_once()`：
  - `trigger_to_capture = ticks_diff(snapshot_start, edge_ms)`；
  - `snapshot / copy / convert / chw / preprocess / inference / postprocess / save` 分别计时；
  - `total = ticks_diff(end, edge_ms)`，`total_no_save = total - save`。
- `t53_steady`：
  - 先加载模型，再启动相机；
  - 默认 `--count 30`，先 `save` 批次，再 `nosave` 批次；
  - `--duration-s 300` 可持续 no-save 采样，定期记录 `gc.mem_free()`；
  - 输出 `t53_summary.json`、`t53_runs.jsonl`、`t53_runs.csv`、`mem_free.csv`。
- `t53_exposure`：
  - 模型→相机→`auto_exposure(False)`；
  - 依次尝试 8 ms、5 ms、3 ms、1 ms，每次 3 帧，保存 JPEG/JSON；
  - 记录实际 `get_exposure_time()` 与图像亮度/清晰度指标；若无法稳定成像则 BLOCKED。

### 3.2 关键顺序发现

相机与模型初始化顺序经过多次探测：

| 顺序 | 结果 |
|---|---|
| 相机 `run()` → import YOLO / load kmodel | 在 import/load 阶段复位 |
| 模型 load → 相机 `run()` | 在 `s.run()` 复位 |
| 模型 load → config_preprocess → Sensor → MediaManager.init → `run()` → snapshot | 曾成功到 `SNAPSHOT 400 300`；随后在 copy/convert/CHW 复位 |
| 模型 load → 单 chn0 400×300 RGB888 → snapshot | 到 `HWC (300,400,3)`、`FLAT`、`TRANSPOSED`，在 `reshape((3,300,400))` 复位 |
| 相机 `run()` → nncase import → `load_kmodel` | `KPU_OBJECT` 后 load 复位 |

结论：不是单纯初始化顺序问题；**相机流与 KPU/AI2D/图像转换同时活跃时，当前供电/资源条件下板端会硬复位**。

## 4. 实测证据

证据目录：`k230/docs/evidence/t53/`

| 文件 | 大小 | 内容 |
|---|---:|---|
| `probe_load.log` | 28 B | 相机运行后 import YOLO，复位 |
| `probe_load2.log` | 128 B | 模型→config→sensor→run，复位于 `s.run()` |
| `probe_load3.log` | 148 B | 同上，加 `shrink_memory_pool()` 仍复位 |
| `probe_nn.log` | 95 B | 相机运行→nncase→kpu load，复位于 load |
| `probe_nn_small.log` | 95 B | 64×64 双通道仍在 load 复位 |
| `probe_order.log` | 149 B | 唯一一次到 `SNAPSHOT 400 300`，之后复位 |
| `probe_rgb888.log` | 53 B | 单/双通道 RGB888，到 `HWC` 后复位 |
| `probe_single.log` | 128 B | 单 chn0 400×300，`TRANSPOSED (3,120000)` 后复位 |
| `t53_runs.jsonl` | 0 B | `steady_state` 首批未写入任何 run 即复位 |

host 侧错误（每次复位后 `mpremote reset` 可恢复）：

```text
serial.serialutil.SerialException: ClearCommError failed
(PermissionError(13, '设备不识别此命令。', None, 22))
```

板端最后一个可见状态（`probe_single.log`）：

```text
MODEL_READY free=3845920
CAMERA_RUNNING free=3839744
SNAPSHOT 400 300
HWC (300, 400, 3)
FLAT (120000, 3)
TRANSPOSED (3, 120000)
# reset here
```

## 5. 未完成项与原因

- 30 次触发、p50/p95、两种 FPS：**0 条有效 run**。`t53_runs.jsonl` 为 0 B，不能计算。
- 5 分钟内存曲线：**未开始**；相机+KPU 无法稳定共存。
- 低曝光：**未执行**；无法进入稳定采集路径，不能给出可达曝光值或样张。
- 软件脉冲：代码路径已实现，但**没有一次完整成功的 steady run**；硬件光电触发未接线，**UNVERIFIED**。
- 不是模型/后处理错误：T11 板端 3 次 forward 19 ms 已通过；T13 单次 stop/load 链路也通过。当前失败点是“持续相机 + KPU/图像转换”并发。

## 6. 验收对照

| 验收项 | 结果 | 说明 |
|---|---|---|
| 模型只加载一次、常驻；相机保持 run；不 stop/不重载 | **未证明** | 代码如此实现，但板端未跑完一个批次 |
| N≥30，逐段耗时/p50/p95/稳态 FPS | **未完成** | 0 条 run |
| 含/不含 JPEG 两种吞吐与产线口径 | **未完成** | 无数据 |
| ≥5 min mem_free，无复位/OOM | **未完成** | 每次并发尝试均复位 |
| 低曝光 ≤8 ms 与成像质量 | **未完成** | 未进入稳定采集 |
| 软件脉冲触发、硬件 UNVERIFIED | **部分代码，未验证** | 没有完整软件触发 run；硬件未接 |

## 7. 复现

```powershell
# 编译
python -m py_compile k230\kpu_pipeline\steady_state.py

# 板端部署（serial_put；mpremote fs cp 对大文件不可靠）
python k230\datasets\raw\_tools\serial_put.py COM16 k230\kpu_pipeline\steady_state.py /sdcard/kpu_pipeline/steady_state.py

# 软件脉冲、30 次含保存 + 30 次不含保存
python -m mpremote connect COM16 exec "exec(open('/sdcard/kpu_pipeline/steady_state.py').read())"

# 5 分钟 no-save 采样（当前会复位，作为复现实验）
python -m mpremote connect COM16 exec "g={'__name__':'t53mod'}; exec(open('/sdcard/kpu_pipeline/steady_state.py').read(),g); g['main'](['--duration-s','300','--no-save'])" 
```

复位后恢复 REPL：

```powershell
python -m mpremote connect COM16 reset
```

## 8. 建议（按优先级）

1. **换供电**：使用带外部 5 V/2 A 电源的 USB hub，或板卡官方推荐的独立 5 V 供电；避免 PC USB 端口在相机+KPU 峰值时掉压。当前现象最像 brownout/硬复位。
2. **验证电源**：在相机 `run()` + 模型 load 的瞬间测 5 V 轨；若跌到 4.6 V 以下，先解决供电再谈软件优化。
3. **官方 demo 对照**：运行 `/sdcard/examples/20-YOLO-Module-Examples/` 的官方 YOLO 例程；若官方例程也复位，优先怀疑供电/板卡，而不是本代码。
4. **降低并发**：在电源解决前，不要宣称可做“相机持续流 + KPU”的稳态；T13 的 stop/load 单次链路仍是当前唯一可复现路径。
5. **重试 T53**：供电修复后先跑 `--count 2` 冒烟，再跑 30 次和 5 分钟；保留 `t53_runs.jsonl` 与 `mem_free.csv`。
6. **低曝光**：供电稳定后再试 8/5/3/1 ms；若干曝光下图像全黑，需补光（建议 24 V 工业环形光/条形光，避免频闪），并在报告中记录实际曝光值与图像质量，不得用模糊图凑精度。

## 9. 交付物

- 代码：`k230/kpu_pipeline/steady_state.py`
- 探针：`k230/kpu_pipeline/tests/probe_{load,load2,load3,nn,nn_small,order,rgb888,single}.py`、`t53_boot_probe.py`
- 证据：`k230/docs/evidence/t53/`（9 个日志，含 0 B 的 `t53_runs.jsonl`）
- 本报告

未 commit；未修改 `algorithm/**`、`hardware/**`、`pc_host/**`；未伪造 FPS、p50/p95、5 分钟曲线或低曝光样张。