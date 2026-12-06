# T04 实机日志（当前为空）

> 说明：仓库根 `.gitignore` 忽略所有 `logs/` 目录，因此本说明放在 `LOGS.md`（可跟踪），
> 实际日志仍落在 `k230/camera_lcd/logs/`（本地/交付压缩包，不入 git）。

板端运行 `preview_lcd.py` / `capture_samples.py` 后，把
`/sdcard/camera_lcd/logs/` 下的文件复制到 `k230/camera_lcd/logs/`：

- `preview_<stamp>.csv`：逐秒 `elapsed_s,frames,fps_1s,exposure_us,gain_db,frame_ms`
- `preview_<stamp>_summary.json`：5 分钟预览的汇总（含 `completed`、`fps_avg`、
  `frame_ms_p50/p95`、`exposure_range`）
- `capture_<stamp>.csv` / `_summary.json`：抓图期间的帧率与参数
- `canmv_serial_<stamp>.log`：PC 端 `host/canmv_serial_log.py` 抓的串口全文
  （带 PC 墙钟时间戳；板端无 RTC 时以此为准）

命名不要改；`_summary.json` 是机器可读证据，`RESULT`/`DONE` 行是人工核对锚点。

当前状态：**0 个文件**，原因 LCD 未接 FFC、预览/抓图尚未执行（摄像头单帧已 PASS）。
禁止用离线仿真日志（`tests/offline_sim/_out/logs/`）冒充实机日志。