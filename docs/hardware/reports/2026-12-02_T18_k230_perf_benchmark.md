# T18 K230 端侧性能基准测试（部分数据，FAILED / BLOCKED）

- 任务：t18「K230 端侧性能基准测试：触发延迟、FPS、功耗、温度、内存」
- 执行人：hardware_agent
- 日期：2026-12-02
- 状态：**FAILED / BLOCKED（部分数据；非 VERIFIED）**
- 结论先行：模型加载、纯前向推理、MicroPython heap 三项已实测；**端到端 FPS、真实光电触发延迟、功耗、温度四项未取得**。不得把本报告的 18.8 ms 前向时延当作端到端 FPS，也不得把 T39 的采集上限当作检测吞吐。

## 0. Preflight

- **任务板**：t18 已分配给 hardware_agent；依赖 t16、t66 均为 completed；本轮只测 K230，不做 P4/C5 视觉对比。
- **现有成果**：已读 `docs/k230/reports/2026-12-01_T11_k230_kpu_convert.md`、`k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md`、`k230/docs/reports/2026-12-02_T53_steady_state_throughput.md`、`docs/DECISIONS.md` D-011/D-013/D-016、`hardware/docs/photoelectric_sensor.md`、`docs/hardware/reports/2026-11-27_T37_trigger_hw_verification.md`。
- **复用判断**：复用 T11 的 `board_t11_smoke.py`（真实板端、uint8 kmodel、无相机）做重复加载/前向采样；复用 T13/T39/T53 的既有实测作为边界证据，不重复相机+KPU 并发（D-016 明确禁止在供电修复前重跑 t53）。
- **范围**：只写 `hardware/perf/**` 与 `docs/hardware/reports/**`；不写驱动、不改 `k230/**`、不改 `esp32p4/**`、不 commit。
- **时间盒**：90 min；本报告在时间盒内收口，未扩展到相机稳态测试。
- **实物条件**：K230 通过 USB CDC 枚举为 `COM16`（`1209:abd1`）；模型/脚本在 SD 卡；**无光电传感器、无 24V/隔离、无功率计、无红外测温仪/热电偶、无外部 5V/2A 供电**。

## 1. 测试环境

| 项 | 值 | 来源 |
|---|---|---|
| 板卡 | 01Studio CanMV-K230-LP4-V3.0 | 板端 `os.uname()` / T11 报告 |
| 运行时 | CanMV v1.8-85-g80daa49 / MicroPython 3.4.0 | T11 报告与板端输出 |
| 主机连接 | `COM16`，VID:PID `1209:abd1` | `python -m mpremote connect list` |
| 模型 | `/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel`，3,079,728 B，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb` | 板端 `T11_KMODEL` |
| 输入 | `[1,3,320,320]` float32 zeros | `board_t11_smoke.py:19,102` |
| 输出 | `[1,8,2100]` float32，SHA-256 `7dc5c53d66285d911e2c2fb3d3741c3ebffce3de6a6c9997f2931e87ef89622c` | 102 次采样输出一致 |
| 工具 | 系统 Python 3.11.15、mpremote 1.29.0 | `python -m mpremote version` |

## 2. 方法

### 2.1 纯前向推理（本轮实测）

`board_t11_smoke.py` 每次进程执行：加载 kmodel → 构造 `nn.from_numpy(zeros)` → 连续 3 次 `kpu.run()`，只对 `kpu.run()` 计时；不含相机、AI2D、NMS、显示、串口。单次进程约 0.8 s 加载 + 3×19 ms。

为获得大于 100 的样本，在**同一个 REPL 连接**内重复执行该脚本 34 次：

```powershell
python -m mpremote connect COM16 exec "for i in range(34): exec(open('/sdcard/model_convert/board_t11_smoke.py').read())" `
  | Tee-Object hardware\perf\raw\t18_infer_102.txt
python hardware\perf\build_t18_csv.py
```

- 34 次加载 × 3 次前向 = **102 个前向样本**；不是 3 轮×100 帧的端到端样本。
- 原始日志为 PowerShell `Tee-Object` 生成的 UTF-16LE 文本（104,286 B）；`build_t18_csv.py` 以 `utf-16` 读取并输出 UTF-8 CSV。
- 未使用相机，未触发 D-016 的“相机常开 + KPU 并发”复位路径；34 次加载/102 次前向过程中板卡未复位。

### 2.2 未执行项及原因

| 计划项 | 为什么没做 | 现有边界证据 |
|---|---|---|
| 端到端 FPS（≥300 帧） | 相机常开 + KPU 并发在 T53 反复硬复位，D-016 判定为供电能力不足；修复前禁止重跑；本轮无外部 5V/2A | T53 有效 steady run = 0；T39 仅采集侧 30 帧 29.175 FPS |
| 真实光电触发延迟 | 无光电传感器、无 24V/隔离、无实际接线；T37 已 BLOCKED | T13 的 `software_bench` 是合成脉冲，且旧 `trigger_to_capture=10–11 ms` 语义已被 T54 修正，不能当真实光电延迟 |
| 功耗 | 无 USB 功率计/INA219 等在线测量仪器；不能从 USB 描述符推算 | 无 |
| 温度 | 无红外测温仪/热电偶；K230 公开 API 未暴露板温 | 无 |

## 3. 实测结果

### 3.1 模型加载

| 统计 | 值 |
|---|---|
| 样本数 | 34 次加载 |
| 最小 | 727.729 ms |
| 中位数 | 728.440 ms |
| 平均 | 728.616 ms |
| 最大 | 730.223 ms |

与 T11 的 728.028 ms 一致；加载时间稳定，未随重复加载累积退化。

### 3.2 单帧前向

| 统计 | 全部 102 次 | 排除每次加载后的第 1 次（68 次） |
|---|---:|---:|
| 最小 | 18.567 ms | 18.567 ms |
| 中位数 | 18.778 ms | 18.686 ms |
| 平均 | 18.8486 ms | 18.7114 ms |
| P95 | 19.011 ms | — |
| 最大 | 20.692 ms | 18.977 ms |

- 每次加载后的第 1 次前向平均 19.123 ms，第 2 次 18.782 ms，第 3 次 18.641 ms；首帧有约 0.4 ms 的冷启动开销。若下游按“稳态”口径，应排除每次加载后的首帧。
- 最大值 20.692 ms 出现在个别首帧；不影响中位数/P95 结论。
- 该数值是 **KPU `run()` 本身**，不含 AI2D 预处理、NMS/后处理、JPEG 编码、串口发送。

### 3.3 内存

`gc.mem_free()`（MicroPython heap，不是 KPU 内部 SRAM，也不是整板 DRAM）：

| 时点 | 值 |
|---|---:|
| 首次加载后 | 1,042,528 B |
| 第 2–34 次加载后 | 1,034,592 B |
| 第 1 次加载 + 3 次前向后 | 1,027,136 B |
| 第 34 次加载 + 3 次前向后 | 1,019,200 B |
| 单轮 3 次前向的 heap 下降 | 约 15,392 B |

- 加载后 heap 下降约 3.08 MB，与 kmodel 3,079,728 B 基本一致；模型常驻 heap。
- 每次重新加载会重置到约 1,034,592 B，未观察到跨 34 轮的累计泄漏；单轮内 3 次前向的 15 KB 下降与张量/输出对象分配一致。
- 未测 KPU 内部 SRAM/中间缓冲峰值；T11 已说明公开 API 不暴露，不能把 heap 数字当 KPU 峰值。

### 3.4 边界证据（引用，不是本轮新测）

| 项 | 值 | 证据 | 可不能用 |
|---|---|---|---|
| 相机采集上限 | 800×480 RGB565，30 帧，29.175 FPS | `../../../k230/docs/evidence/resolution_roi/t39_800x480_30f.log` | 只是采集侧上限，不含 JPEG/推理/后处理 |
| 单次端到端（含冷启动） | 4 次 run，total 1853–1867 ms，infer 19–20 ms，load 737–743 ms | `k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md` | total 含启动/加载，不是稳态 FPS |
| 触发→采集 | 旧值 10–11 ms | 同上，报告已注明 T54 语义修正 | **旧语义**“触发→采集阶段结束”，不是当前 `snapshot` 完成时刻；且为 `software_bench`，不是光电 |
| 稳态吞吐 | 0 条有效 run | `../../../k230/docs/evidence/t53/README.md`、D-016 | 硬复位，禁止据此推算 FPS |

## 4. 结论与判定

| 验收项 | 结果 | 判定 |
|---|---|---|
| 模型加载时延 | 727.7–730.2 ms，34 次 | **PASS（仅加载）** |
| 单帧前向时延 | 中位 18.778 ms，P95 19.011 ms，n=102 | **PASS（仅 forward）** |
| 内存 | heap 加载后约 1.03–1.04 MB 空闲，单轮 3 次下降约 15 KB，无跨轮累计 | **PASS（仅 heap 口径）** |
| 触发延迟 | 无光电传感器；软件触发旧语义不可直接引用 | **BLOCKED** |
| 端到端 FPS | 无 ≥300 帧有效稳态；T53 供电复位 | **BLOCKED** |
| 功耗 | 无功率计 | **BLOCKED** |
| 温度 | 无测温仪/热电偶 | **BLOCKED** |

**总判定：FAILED / BLOCKED。** 本任务只完成了 K230 纯前向与 heap 的可测部分；四项关键指标（触发、FPS、功耗、温度）没有真实数据，不能进入“K230 性能基线已建立”的结论，也不能作为 P4 对比的完整基线。

## 5. 风险与恢复条件

1. **供电是端到端 FPS 的硬前置**：D-016 要求外部独立 5V/2A（带电源 USB Hub 优先；JP1-1 直灌未验证）。修复前不得重跑 T53，也不得用 18.8 ms 前向或 T13 的 96 ms/帧推算 FPS。
2. **触发必须用真实光电传感器**：当前 T35 推荐 24V NPN 对射 + 隔离/电平转换，但未采购、未接线；不得用按键/软件脉冲冒充。T37 已 BLOCKED。
3. **功耗/温度需要仪器**：至少 USB 功率计（或 INA219）与红外测温仪/热电偶；并记录仪器型号、量程、采样点、环境温度。没有仪器就保持 UNVERIFIED。
4. **前向数据的使用边界**：18.8 ms 只能用于“KPU 单帧 forward”预算；端到端时延至少还要加相机采集、ROI/AI2D、NMS/后处理、JPEG/串口。
5. **复现命令与原始数据**：见 `hardware/perf/raw/t18_infer_102.txt`、`hardware/perf/t18_infer_runs.csv`、`hardware/perf/t18_summary.csv`；CSV 由 `hardware/perf/build_t18_csv.py` 生成。
6. **未 commit**：按团队规则本轮不提交；`hardware/perf/**` 为新增未跟踪文件。

## 6. 交付物

| 文件 | 说明 |
|---|---|
| `hardware/perf/raw/t18_infer_102.txt` | 34 次加载 × 3 次前向的原始串口日志（UTF-16LE，104,286 B） |
| `hardware/perf/t18_infer_runs.csv` | 102 行 × 6 列：round/run/infer_ms/mem_free_bytes/load_ms/mem_free_after_load |
| `hardware/perf/t18_summary.csv` | 指标汇总；缺失项显式标 blocked |
| `hardware/perf/build_t18_csv.py` | 从原始日志重建 CSV（UTF-8） |
| 本报告 | `docs/hardware/reports/2026-12-02_T18_k230_perf_benchmark.md` |

## 7. 参考

- [T11 K230 KPU 量化报告](../../../docs/k230/reports/2026-12-01_T11_k230_kpu_convert.md)
- [T13 触发端到端报告](../../../k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e.md)
- [T53 稳态吞吐报告（BLOCKED）](../../../k230/docs/reports/2026-12-02_T53_steady_state_throughput.md)
- [T53 证据目录](../../../k230/docs/evidence/t53/README.md)
- [T39 800×480 30 帧日志](../../../k230/docs/evidence/resolution_roi/t39_800x480_30f.log)
- [D-016 供电与稳态决策](../../DECISIONS.md)
- [T37 触发硬件核验（BLOCKED）](2026-11-27_T37_trigger_hw_verification.md)
- [T35 光电传感器选型](../../../hardware/docs/photoelectric_sensor.md)