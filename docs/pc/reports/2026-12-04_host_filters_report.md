# PC Host 历史过滤、报表页与告警阈值（2026-12-04）

## 完成内容

- `pc_host/app/host.py`
  - `HostStore.recent/summary/export_csv` 支持 `status`、`label`、`model` 过滤；
  - UI 顶部增加 `Status`、`Label` 下拉过滤，`Apply` 后表格、统计、CSV 使用同一组条件；
  - 新增 `Report` 页，直接预览 Markdown 运行摘要（与 `Export Report` 同内容）；
  - CLI 新增 `--status`、`--label`、`--model`；
  - CLI 新增告警阈值：`--no-detection-n`、`--low-conf-n`、`--low-score`、`--stale-after`、`--alert-cooldown`，传给 `AlertEngine`。
- `pc_host/app/report.py`
  - 摘要包含延迟 p50/p95，最近帧表包含 `infer_ms`。
- 测试
  - `test_recent_and_summary_filters` 增加 status/label/model 过滤断言；
  - 全量：`47 passed, 7 subtests passed`。

## 过滤语义

| 参数 | 语义 |
|---|---|
| `--status ok` | 精确匹配 `status` |
| `--label scratch` | `labels` 子串匹配（兼容多标签 `scratch,crack`） |
| `--model <name>` | 精确匹配模型名 |

## 验证命令

```powershell
python pc_host/app/host.py --replay <sample.json> --headless --summary `
  --status ok --label crack --model t08_full_v4_320_uint8
```

输出确认过滤后 `total=4 valid=4`，包含延迟分位数。

## 说明

- 测试时曾向 `pc_host/storage/host.db` 追加 1 条样例；已删除该测试行和对应 JSONL 行，DB 恢复 18 行。
- 模型仍冻结；本次只改 PC 上位机。