# PC Host 设备状态事件（2026-12-04）

## 目标

记录来源连接/断开/停止，供 UI 查看，不依赖模型。

## 规则

- `set_source_status()` 每次状态变化写一条 JSONL；
- 连续相同 `(source,state)` 不重复写；
- 字段：`at/source/state/detail`；
- 默认：`pc_host/storage/source_events.jsonl`，可用 `--source-events` 改。

## UI

新增第三个页签 `Source events`：

- 最新在前，最多 500 条；
- 列：time / source / state / detail；
- 与 `Frames`、`Alerts` 共用主窗口。

## 验证

```text
43 passed, 7 subtests passed
```

实测写入：

```json
{"at":"2026-12-04T10:31:59.155+08:00","source":"serial","state":"OPEN","detail":"COM16"}
{"at":"2026-12-04T10:31:59.155+08:00","source":"serial","state":"DISCONNECTED","detail":"OSError"}
```

UI `--smoke-ui` 通过。

## 文件

- `pc_host/app/source_events.py`
- `pc_host/app/host.py`
- `pc_host/tests/test_source_events.py`