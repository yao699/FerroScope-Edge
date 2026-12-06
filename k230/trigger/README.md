# K230 光电触发采集与防抖（T36）

> 状态：**软件实现完成；离线单测 + 板上逻辑台架通过；真实光电传感器/相机触发
> 未验证（UNVERIFIED）**。本目录不声称硬件 PASS；实机接线、边沿电平、去抖时间和
> 采集延迟由 **T37** 在实物台架验证。

## 1. 目标

在 01Studio CanMV-K230-LP4-V3.0 上，把一路光电/接近传感器经**隔离/电平转换**
后的 3.3 V 数字输出接到 GPIO52，检测产品遮挡产生的边沿；经可配置去抖和释放
锁定后，每次遮挡只抓一帧，并输出可复核的触发/采集日志。24V NPN 不得直接接
GPIO52，正式接线以 T35 与 `k230/docs/runbook_trigger.md` §1 为准。

## 2. 电气契约（来自 T35，实物仍 UNVERIFIED）

| 项 | 目标值 | 说明 |
|---|---|---|
| 空闲电平 | 高 | 传感器输出经隔离/电平转换后为 3.3 V 逻辑 |
| 有效电平 | 低 | 遮挡时拉低；默认 `--edge falling` |
| 去抖 | 默认 10 ms，允许 5–20 ms | 任务文字曾写 20–50 ms；以 Captain 最终口径 10 ms / 5–20 ms 实现，冲突见报告 |
| 释放锁定 | 20 ms 稳定高 | 避免产品仍在光束中时重复触发；`release_ms < 20` 直接拒绝 |
| 触发语义 | 一次遮挡一次采集 | 持续低电平不重复；释放稳定后才重新武装；短释放毛刺有回归测试 |
| 接线 | 隔离/电平转换后的 3.3 V 输出 → GPIO52；24V 侧 0V 不与 K230 GND 直接相连 | 传感器选型未定；24V NPN 必须光耦/隔离 + 10k 上拉/1k 串联/钳位；正式接线需 Lead 批准，详见 T35 与 runbook §1 |

GPIO52 的 **运行时** FPIOA 查询显示当前为 GPIO52 输入、内部上拉、空闲为高；
`UART3_RTS`/`PWM4` 当前没有分配引脚，`IIC3_SCL` 在 pin 36。DTS/原理图级保留
仍为 **UNVERIFIED**，因此 `--pin` 必须可配置；允许范围为 K230 GPIO 0..63，
越界值（如 64/999）会被拒绝。证据：
`k230/docs/evidence/t36_gpio52_fpioa_20261127.txt`。

## 3. 文件

| 文件 | 作用 |
|---|---|
| `trigger_logic.py` | 纯 Python 去抖/单次/释放锁定状态机、统计、JSONL/CSV 记录；不导入 `machine`/`media` |
| `board_pin.py` | FPIOA 映射 + `Pin` 输入配置，返回映射前后函数号和初始电平 |
| `probe_pin.py` | 只读 GPIO 探测：映射、打印当前电平、可选观察窗口；不初始化相机 |
| `trigger_capture.py` | 板上主程序：轮询 GPIO → 去抖 → 抓一帧 → 写 JSONL/CSV/summary |
| `tests/test_trigger_logic.py` | 19 个 CPython 单测（含 release 下限、pin 范围、短释放毛刺、CSV 审计字段、超时不得算 completed） |
| `tests/test_capture_order.py` | 1 个回归测试：`trigger_timestamp` 在 `snapshot()` 前采样 |
| `tests/bench_trigger_logic.py` | 板上 MicroPython 逻辑台架（4 组断言） |
| `_ref/` | 官方 `pin.py`/`pin_irq.py`/`fpioa.py` 参考，仅作 API 对照 |

## 4. 部署（Windows，COM16 实测）

板上没有可写的 CanMV 盘符；`mpremote fs cp local :/sdcard/...` 在本板会报
`unexpected read during raw paste: b''`。使用仓库已有的 base64 串口上传器：

```powershell
python k230/datasets/raw/_tools/serial_put.py COM16 k230/trigger/trigger_logic.py /sdcard/trigger/trigger_logic.py
python k230/datasets/raw/_tools/serial_put.py COM16 k230/trigger/board_pin.py /sdcard/trigger/board_pin.py
python k230/datasets/raw/_tools/serial_put.py COM16 k230/trigger/probe_pin.py /sdcard/trigger/probe_pin.py
python k230/datasets/raw/_tools/serial_put.py COM16 k230/trigger/trigger_capture.py /sdcard/trigger/trigger_capture.py
python k230/datasets/raw/_tools/serial_put.py COM16 k230/trigger/tests/bench_trigger_logic.py /sdcard/trigger/tests/bench_trigger_logic.py
python k230/datasets/raw/_tools/serial_put.py COM16 k230/camera_lcd/cli_utils.py /sdcard/trigger/cli_utils.py
```

`trigger_capture.py` 还依赖 `/sdcard/camera_lcd/` 下的 `app_common.py`、`fps_stats.py`、
`config.py`；若尚未部署，先按 `k230/docs/runbook_camera_lcd.md` 部署相机脚本。

## 5. 板上探测

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import probe_pin; probe_pin.main(['--watch-seconds','2'])"
```

期望（2026-11-27 实测）：

```text
T36_PIN {"pull": "up", "function_before": 52, "pin": 52, "function_set": 52, "function_after": 52, "initial_level": 1, "edge": "falling", "active_level": 0}
T36_PIN_WATCH_START {"seconds": 2.0, "level": 1}
T36_PIN_WATCH_END {"level": 1}
T36_PIN_DONE
```

空闲必须是高。若空闲为低，先查传感器供电/接线/极性，不要直接跑采集。

## 6. 采集

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import trigger_capture; trigger_capture.main([])"
```

需要传参时把参数列表放进 `main([...])`，例如只抓一次、30 s 超时：

```powershell
python -m mpremote connect COM16 exec "import sys; sys.path.append('/sdcard/trigger'); import trigger_capture; trigger_capture.main(['--max-triggers','1','--timeout-s','30'])"
```

常用参数：

```text
--pin 52 --edge falling --debounce-ms 10 --release-ms 20
--camera-id 2 --width 800 --height 480 --quality 90
--max-triggers 1 --timeout-s 30 --poll-ms 1
--out-dir /sdcard/trigger/captures --log-dir /sdcard/trigger/logs
--manual-exposure-us <us> --manual-gain-db <db>
--probe
```

- `--max-triggers 0`：一直等待，直到 Ctrl-C（用于台架）。
- `--timeout-s 0`：不超时；`>0` 时若期间没有触发，打印 `T36_TIMEOUT` 并返回码 2。
- `--probe`：只映射/读取引脚，不初始化相机。
- `--no-...` 仅对布尔默认值有意义；本程序默认值中没有布尔项，直接省略即可。

每帧输出 `trigger_<id>_<timestamp>.jpg`，并写：

- `captures/`：JPEG；
- `logs/trigger_log.jsonl`：每条触发一行 JSON；
- `logs/trigger_log.csv`：审计视图，表头为
  `task,trigger_id,trigger_timestamp,trigger_ticks_ms,edge_ticks_ms,latency_ms,capture_latency_ms,capture_service_ms,capture_ok,capture_bytes,exposure_us,gain_db,capture_path,pin,edge,debounce_ms,release_ms,sha256,error`；
- `logs/trigger_summary.json`：触发/成功/失败计数、延迟均值/p95/max、`completed`、`timed_out`。

`latency_ms` 从**边沿时刻**（`edge_ticks_ms`）算到快照保存后；
`capture_latency_ms` 从边沿时刻算到 `snapshot()` 调用前；
`capture_service_ms` 从去抖确认时刻算到保存后，便于区分去抖窗口和采集服务时间。
`trigger_timestamp` 是事件接受后、`snapshot()` 前取的墙钟文本，不是保存完成时间。
`completed` 只在返回码 0、未超时、达到 `max_triggers`（若 >0）且无采集失败时为真；
超时必须为假。

## 7. 测试

```powershell
cmd /c "python -m unittest discover -s k230/trigger/tests -p ""test_*.py"" -v"
python -m py_compile k230/trigger/trigger_logic.py k230/trigger/board_pin.py k230/trigger/trigger_capture.py k230/trigger/probe_pin.py
```

2026-11-27 实测：15/15 单测 OK；2026-11-30 t43 离线修复后 20/20 OK；
`py_compile` exit 0；板上台架是旧 8588 B 构建的
`T36_BENCH_OK {"cases": 4, "logic": "trigger_logic"}`。板上台架是逻辑验证，
不是光电传感器/相机触发验证，也不是最终构建的板上部署。

## 8. 边界与 T37 交接

- 未接真实光电传感器：没有真实边沿、没有真实遮挡、没有真实采集延迟。
- 未验证传感器输出高电平是否为 3.3 V、低电平是否足够低、隔离器延时/抖动。
- 未验证 10 ms 去抖对实际产品遮挡是否足够；用 `--debounce-ms` 在 5–20 ms 内调整。
- 未验证相机在触发同时的曝光/增益稳定性；T37 需记录 `exposure_us`/`gain_db` 和丢帧。
- 板上逻辑台架只能证明状态机在 MicroPython 下可运行，不能替代 T37 的实机证据。
- 不把本目录的台架输出写成 `VERIFIED` 或 `HARDWARE_TESTED`。