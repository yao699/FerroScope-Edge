# K230 稳态性能测试尝试记录（未完成）

- 日期：2026-12-06
- 目标：模型常驻、相机持续运行，连续 30 次软件触发，测稳态吞吐
- 脚本：`/sdcard/kpu_pipeline/steady_state.py`
- 模型：`/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel`
- 结果：**BLOCKED，未取得稳态数据**

## 执行命令

```powershell
python -m mpremote connect COM16 exec "import sys;sys.path.insert(0,'/sdcard/kpu_pipeline');import steady_state as s;s.KMODEL='/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel';s.main(['--runs','30','--duration-s','0'])"
```

## 现象

```text
serial.serialutil.SerialException: ClearCommError failed
(PermissionError(13, '设备不识别此命令。', None, 22))
```

- K230 在模型加载 + 相机启动阶段再次触发 USB CDC 复位。
- 板端 `/sdcard/kpu_pipeline/steady/` 下：
  - `t53_runs.jsonl` 0 字节
  - `t53_runs.csv` 0 字节
  - `t53_save_001.jpg` 0 字节
- 复位后 COM16 自动恢复，`K230_ALIVE` 正常。
- 本次没有产生任何可用的稳态 FPS/p50/p95/内存数据，不能写成通过。

## 判断

与 D-016 记录一致：K230 在“相机持续运行 + KPU 模型加载/推理”峰值电流叠加时，
USB CDC 链路会被复位。当前供电/USB 条件不满足稳态测试要求。

## 恢复测试的前置条件

1. K230 `POWER` 使用独立 5V/2A（或更高）电源，不依赖 PC USB 供电；
2. 使用带外部电源的 USB Hub，或把 K230 数据口与供电口分开；
3. 复位后先跑官方 `/sdcard/examples/20-YOLO-Module-Examples/` 对照；
4. 仍不稳定则不再重复盲试，改为记录为 `BLOCKED: K230 USB reset under camera+KPU load`。

## 结论

- 稳态性能测试 **未完成**；
- 已有 50 次真实光电触发数据不受影响；
- 不修改模型，不修改已跑通的 T13 基线。

## 2026-12-06 直连复测

用户确认 K230 `POWER` 为独立 5V/2A，并把 USB OTG 从无源 Hub 改为**直连 PC 后置 USB**。
直连后 `K230_DIRECT_READY` 正常，但再次执行 20 次稳态测试仍在模型加载 + 相机启动阶段复位：

```text
serial.serialutil.SerialException: ClearCommError failed
(PermissionError(13, '设备不识别此命令。', None, 22))
```

因此按熔断规则停止重复尝试，最终标记：

```text
BLOCKED: K230 USB reset under camera+KPU load
```

不再把该测试写为通过；需要外部带电源 USB Hub、USB 电源隔离器或更换 USB 线后再评估。