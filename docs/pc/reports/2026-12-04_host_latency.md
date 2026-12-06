# PC Host 延迟字段与统计（2026-12-04）

## 目标

PC 主线需要显示/统计 K230 帧的端侧延迟，而不是只显示类别与分数。

## 实现

- `pc_host/app/host.py`
  - `HostFrame` 新增：`inference_ms`、`total_ms`、`capture_latency_ms`
  - `frames` 表新增：`inference_ms`、`total_ms`、`capture_latency_ms`
  - 旧库自动迁移：`_ensure_columns()`
  - `recent()` 返回延迟字段
  - `summary()` 新增 `latency`：`p50_inference_ms`、`p95_inference_ms`、`p50_total_ms`、`p95_total_ms`
  - UI `Frames` 表新增 `infer_ms` 列，底部显示 `infer p50/p95`
- `pc_host/app/report.py`
  - 摘要增加 `latency`
  - 最近帧表增加 `infer_ms`

## 验证

```text
47 passed, 7 subtests passed in 0.68s
```

测试覆盖：

- 延迟字段写入 / 读取；
- 旧库自动加列；
- `summary().latency` 的 p50/p95；
- 原有 46 项 host 测试仍通过。

## 说明

- `total_ms` 含冷启动 stop/load，不能当作稳态 FPS；`inference_ms` 才是单帧推理。
- 当前 K230 模型仍为 v4 链路基线，模型冻结，本次只改 PC 上位机。