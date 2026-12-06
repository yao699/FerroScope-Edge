# PC Host 演示控制（2026-12-04）

## 完成

- `Frames` 页顶部新增：
  - `Pause` / `Resume`：暂停/恢复自动刷新，底层接收与入库不停；
  - `Clear view`：只清空表格显示，不删除数据库。
- `Report` 页保留手动刷新，避免每 500ms 重建 Markdown。
- 自动刷新仍为 500ms；暂停时仍执行 `check_stale()`，告警不会因暂停而丢失。

## 验证

```text
47 passed, 7 subtests passed in 0.60s
```

UI smoke（临时 DB，不写生产库）：

```text
python pc_host/app/host.py --replay <sample> --db %TEMP%/host_smoke.db --smoke-ui
```

无异常退出。

## 说明

- 模型冻结；本次只改 PC 上位机。
- `Clear view` 不会清空 `host.db` / `host.jsonl`，避免演示误删。