# T04 实机样张（当前为空）

本目录只允许放 **K230 实机** 抓取的 JPEG 与对应 manifest：

- `k230_sample_01_<stamp>.jpg` … `k230_sample_10_<stamp>.jpg`
- `manifest.jsonl`、`manifest.csv`（由 `capture_samples.py` 生成）

禁止放入：

- `tests/offline_sim/_out/` 的合成图；
- 旧图、网图、其他板卡的图；
- 手工改过尺寸/哈希的图。

当前状态：**0 张**。原因为 LCD 未接 FFC、尚未执行 `capture_samples.py`（摄像头单帧已 PASS），
不是脚本失败。接好 LCD 后按
[`../../docs/runbook_camera_lcd.md`](../../docs/runbook_camera_lcd.md) 执行
`capture_samples.py --count 10`，再把整个目录复制回本路径并运行：

```powershell
python ../host/verify_samples.py --dir . --expect 10 --report verify_report.json
```

只有 `RESULT: PASS (10/10 ...)` 且 10 张图都能被 Pillow 打开，才满足“图片可打开”。