# 演示脚本（5 分钟版）

> 目标：在 5 分钟内展示“光电触发 → K230 → P4 → C5 → 本地 MQTT → PC Web 上位机”的完整闭环。
>
> **不要宣称模型已经达到最终精度。** 当前模型是阶段性模型，板端 v4 仍会把 scratch 判成 crack；演示重点是链路、上位机、触发、存储与可观测性。

---

## 0. 演示前检查（1 分钟）

| 检查 | 命令 / 动作 | 期望 |
| --- | --- | --- |
| K230 | `python -m mpremote connect COM16 exec "print('K230_OK')"` | `K230_OK` |
| P4 | 串口 COM12（以设备管理器为准） | 有 `P4_BRIDGE` 日志 |
| C5 | 串口 COM5（以设备管理器为准） | `C5_WIFI CONNECTED`、`C5_MQTT CONNECTED` |
| 本地 broker | `aedes start --host 0.0.0.0 --port 1883` | 1883 监听 |
| Web | `http://127.0.0.1:8000/login` | 登录页可开 |
| 光电 | 手挡传感器 | 模块指示灯变化 |

如果 C5 没连上：

```text
1. 确认 PC 热点与 C5 在同一网段；
2. 确认 C5 串口日志里的 SSID / broker IP；
3. 必要时重启 C5；
4. 仍失败则改用“回放演示”，不要现场修网络。
```

---

## 1. 用户模式（1 分钟）

1. 打开 `http://127.0.0.1:8000/login`。
2. 选“用户模式”，登录 `user / user123`。
3. 展示：
   - 设备状态（K230 / P4 / C5 / PC）；
   - 总帧、合格、缺陷、缺陷率；
   - 最近一次结果；
   - 缺陷分布；
   - 最近结果列表。

讲解词：

> 这是产线操作员看到的界面，不暴露原始 JSON、模型名和调试字段，只看结果和趋势。

---

## 2. 开发者模式（2 分钟）

1. 退出，改用 `dev / dev123` 登录。
2. 展示“实时帧”：
   - 帧表：时间、状态、类别、分数、推理延迟、触发、模型；
   - 点击一行，打开详情，展示原始 JSON；
   - 过滤：状态、类别、最低分、搜索 `message_id`；
   - 分页：加载更早；
   - 重复投递卡片：显示 QoS1 重复次数。
3. 展示“告警”：
   - `NO_DETECTION`、`LOW_CONFIDENCE`、`SOURCE_STALE`、`SOURCE_RECOVERED`；
   - 告警 CSV。
4. 展示“来源事件”：
   - CONNECTED / DISCONNECTED / RECOVERED。
5. 展示“统计”：
   - 小时堆叠柱；
   - 导出小时统计。
6. 展示“性能”：
   - 推理 p50 ≈ 19 ms；
   - 采集 p50 ≈ 11 ms；
   - 端到端 p50 ≈ 2176 ms（冷启动 stop+load 占主导）；
   - 说明 FPS 0.08 是手动触发节奏，不是系统上限。
7. 展示“报表”：
   - 生成/预览 Markdown 摘要；
   - 导出 CSV。

---

## 3. 真实触发（1 分钟）

1. 在 K230 上确认 T13 已启动：

```powershell
python -m mpremote connect COM16 exec "import sys;sys.path.insert(0,'/sdcard');import t13_640 as t;t.run(['--trigger','gpio','--upload','--transport','uart','--uart-id','2','--tx','44','--rx','45','--retries','0'])"
```

2. 用手挡光电传感器 0.5–1 秒，再松开。
3. 观察：
   - K230：`T13_RESULT ok`、`T16_UPLOAD sent=true`；
   - P4：`k230+1`、`fwd+1`；
   - C5：`frames+1`、`pub_ok+1`；
   - PC：实时帧新增 1 条，状态 `ok` 或 `no_detection`。
4. 连续做 3 次，展示“挡→松”才触发一次；重复遮挡不会重复计数。

---

## 4. 收尾（30 秒）

1. 打开“报表”，展示本次演示的帧数、状态分布、延迟、告警。
2. 导出 CSV，打开给观众看字段。
3. 说明当前限制：

```text
1. 模型精度未最终验收；板端 scratch 仍可能判 crack。
2. 20 次硬件触发、30 帧本地链路已验证；5 分钟长跑正在补。
3. 光电触发、P4/C5 通信、PC 上位机是当前完成度最高的部分。
```

---

## 5. 故障回放方案

如果现场 K230/P4/C5 任一环节失败：

```powershell
# 桌面版回放
.\pc_host\.venv\Scripts\python.exe pc_host\app\host.py `
  --replay pc_host\storage\host.jsonl
```

或 Web 端直接打开已入库的历史帧，讲解“数据已经落库，现场链路可恢复”。

不要现场改模型、改 broker、改接线；先保证演示完成。