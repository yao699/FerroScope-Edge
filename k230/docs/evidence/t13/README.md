# T13 evidence — 2026-12-01

来源：真实 K230 COM16 / CanMV v1.8-85 / OV5647；软件触发（`software_bench`）。

| 文件 | 说明 |
|---|---|
| `t13_run1.json` / `t13_run1_roi.jpg` | 第 1 次，4 det，total 1856 ms |
| `t13_run2.json` / `t13_run2_roi.jpg` | 第 2 次，2 det，total 1853 ms |
| `t13_run3.json` / `t13_run3_roi.jpg` | 第 3 次，3 det，total 1867 ms |
| `t13_run4.json` / `t13_run4_roi.jpg` | 第 4 次，10 det，含 stop/deinit 计时 |
| `t13_gpio_timeout.json` | GPIO52 未接传感器，1 s 超时；不是触发 PASS |

校验：`python k230\kpu_pipeline\tests\verify_t13.py` → `T13_ASSERT_OK`。

边界：真实光电触发 UNVERIFIED；精度未评估；ROI 图可打开（400×300 JPEG）；
JSON 的 `trigger_timestamp` 使用未校时 RTC，仅作相对标记。