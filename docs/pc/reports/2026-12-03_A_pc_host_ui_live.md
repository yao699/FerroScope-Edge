# PC Host UI Live（2026-12-03）

## 目标

把 `pc_host/app/host.py` 从“headless 三路输入”补成“**UI + 实时源**”主线入口：

- `--replay`：回放，UI 直接读 SQLite；
- `--serial COMx`：后台串口线程 + UI 刷新；
- `--mqtt`：后台 MQTT 线程 + UI 刷新。

模型仍不参与；v4/v9 只是消息里的 `model` 字段。

## 实现

- `run_serial()` / `run_mqtt()` 保持阻塞式源实现；
- 新增 `_start_background(name, target)`：daemon 线程 + 异常兜底，源线程崩溃时 UI 不退出；
- `main()` 在非 `--headless` 时启动源线程，然后打开 `HostUI`；
- UI 每 500 ms 读 SQLite，显示最近 500 条、状态/类别过滤、统计、CSV 导出。

## 实测

```text
python pc_host/app/host.py --mqtt --broker test.mosquitto.org \
  --topic "industrial/k230/+/detection" --smoke-ui \
  --db pc_host/storage/_ui_smoke.db --jsonl pc_host/storage/_ui_smoke.jsonl

MQTT_SOURCE_STARTED (background)
EXIT=0
```

- UI 建窗/加载/关闭通过；
- `pc_host` 全量测试：**39 passed, 7 subtests passed**；
- `py_compile` 通过。

## 表格与统计

- UI 表格增加 `model`、`codes` 列；`model` 来自消息字段，不是 PC 本地推理；
- 底部单独显示 `labels: {...}` 分类计数；
- 状态栏保留 source/total/valid/invalid/status。

## 历史筛选

`HostStore.recent()` / `summary()` / `export_csv()` 支持：

- `min_score`：只保留 `max_score >= min_score`；
- `since`：只保留 `received_at >= since`（ISO 时间）。

UI 增加 `Min score`、`Since (ISO)` 输入框；CLI 增加 `--min-score`、`--since`。

实测：

```text
--replay ... --headless --summary --min-score 0.3
{"total": 1, "valid": 1, "invalid": 0, ...}
```

## 源状态

新增 `set_source_status()` / `get_source_status()`，UI 状态栏显示：

```text
source=serial:OPEN  total=... valid=... invalid=... status=... labels=...
source=mqtt:CONNECTED  total=...
```

- `serial`：`STARTING` → `OPEN` → `DISCONNECTED`；
- `mqtt`：`STARTING` → `CONNECTING` → `CONNECTED` / `DISCONNECTED`；
- 源线程异常：`STOPPED`，UI 不退出。

## 限制

- 本次 smoke 没有等到真实 MQTT 帧；真实订阅链路由 headless 测试与 C5 2.4G 测试覆盖；
- 本地 broker/离线可靠性未做；公共 `test.mosquitto.org` 仍可能丢帧；
- K230 真实串口连续输出未验证（REPL 不主动发协议帧）。

## K230 合成流尝试（未通过）

- 新增 `k230/tools/host_stream_demo.py`（12 帧、2 s 间隔、UART2 GPIO44/45、合法 `k230.detection.v1`）。
- `mpremote run` 仍 `unexpected read during raw paste: b''`；
- `serial_put_fast.py COM16 ... /sdcard/host_stream_demo.py` 130.4 s 后 `size_ok=False`，板上未生成文件；
- 该测试没有产生任何 MQTT 帧，**不计入链路通过**；
- 后续要么用 SD 卡复制脚本，要么换可靠上传通道。

## 下一步

1. 在 UI 状态栏加源状态（serial/MQTT/source stopped）；
2. 用 C5 2.4G + 本地 broker 跑长订阅与断线重连；
3. 加历史查询条件（时间/类别/score）与分页；
4. 真实 K230 连续 JSON 发送脚本（设备端）。