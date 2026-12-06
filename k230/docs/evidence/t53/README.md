# T53 板端证据（BLOCKED）

结论：`BLOCKED: camera streaming + KPU/AI2D concurrent operation resets the K230 USB/board`。

板卡：01Studio CanMV-K230-LP4-V3.0 / COM16 / CanMV v1.8-85-g80daa49 / OV5647。
模型：T11 uint8 kmodel，3,079,728 B，SHA-256 `10fc3ffe4ca750ed67fe5e3a98224daa64e75e8be28f7c452d0a40f8f9a03acb`。

| 文件 | 大小 | 说明 |
|---|---:|---|
| `probe_load.log` | 28 B | 相机 run 后 import YOLO，复位 |
| `probe_load2.log` | 128 B | 模型 → config → sensor → run，复位于 `s.run()` |
| `probe_load3.log` | 148 B | 加 `shrink_memory_pool()` 仍复位 |
| `probe_nn.log` | 95 B | 相机 run → nncase/kpu load，复位于 load |
| `probe_nn_small.log` | 95 B | 64×64 双通道仍在 load 复位 |
| `probe_order.log` | 149 B | 唯一到 `SNAPSHOT 400 300`，随后复位 |
| `probe_rgb888.log` | 53 B | RGB888 路径到 `HWC` 后复位 |
| `probe_single.log` | 128 B | 单 chn0 400×300 到 `TRANSPOSED` 后复位 |
| `t53_runs.jsonl` | 0 B | `steady_state` 首批未写入任何 run 即复位 |

这些日志是**失败/复位证据**，不是吞吐结果。没有 `t53_summary.json`、没有 30 次 run 计时、没有 5 分钟 `mem_free` 曲线、没有低曝光样张。

host 侧每次看到的错误：

```text
serial.serialutil.SerialException: ClearCommError failed
(PermissionError(13, '设备不识别此命令。', None, 22))
```

复位后 `python -m mpremote connect COM16 reset` 可恢复 REPL；原始
`/sdcard/main.py`（688 B）已恢复，临时 boot 探针 flag 已删除。

报告：`k230/docs/reports/2026-12-02_T53_steady_state_throughput.md`。