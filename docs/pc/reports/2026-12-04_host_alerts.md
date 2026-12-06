# PC Host 告警规则（2026-12-04）

## 范围

主线 PC 上位机新增确定性告警，不涉及模型。

## 规则

- `NO_DETECTION`：连续 3 帧 `status=no_detection` 或 `count=0`，warning。
- `LOW_CONFIDENCE`：连续 3 帧 `max_score < 0.25` 且 `count>0`，warning。
- `SOURCE_STALE`：超过 15 s 没有有效帧，error（UI 定时检查）；
- `SOURCE_RECOVERED`：stale 后重新收到有效帧，info。
- 同一类告警 30 s 冷却，避免刷屏。

## 输出

- 追加写入 `pc_host/storage/alerts.jsonl`（可用 `--alerts` 改路径）。
- headless 模式在出现告警时打印 `ALERT {...}`。
- UI 状态栏显示最近一条告警。

## 验证

```text
python -m py_compile pc_host/app/host.py pc_host/app/alerts.py
python -m pytest pc_host/tests -q
46 passed, 7 subtests passed
```

回放 `pc_host/storage/host.jsonl` 前 12 帧，触发 1 条：

```json
{"at":"2026-12-04T10:23:37.212+08:00","kind":"NO_DETECTION","severity":"warning","detail":"3 consecutive frames with no detection"}
```

## UI

- 主界面为两个页签：`Frames` 与 `Alerts`。
- `Alerts` 页签读取 `alerts.jsonl` 最近 500 条，最新在前。
- 状态栏显示最近一条告警。
- `--smoke-ui` 冒烟通过。

## 告警 CSV

- UI `Alerts` 页签新增 `Export Alerts CSV`。
- 输出列：`at,kind,severity,detail`。
- UTF-8 BOM，Excel 直接打开。
- 测试：`44 passed, 7 subtests passed`。

## 文件

- `pc_host/app/alerts.py`
- `pc_host/app/host.py`（集成）
- `pc_host/tests/test_alerts.py`