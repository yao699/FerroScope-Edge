# 本地 MQTT Broker 掉线恢复测试报告

- 日期：2026-12-06
- 脚本：`k230/tools/run_10_recovery.ps1`
- 日志：`k230/docs/evidence/t13_recovery_10_20261206.log`
- 日志 SHA-256：`A272568B76FCD18B29DD00260BE707AE3A6660B5B6A7AE1FD991D641B0450947`
- 方式：10 次 `software_bench` T13，每次间隔 8 秒；中途停止本地 aedes broker，再重启
- 当前端口：K230 `COM16`、P4 `COM12`、C5 `COM5`
- 当前网络：PC `192.168.0.105`、C5 `192.168.0.106`、本地 broker `192.168.0.105:1883`

## 1. 故障注入

```text
约 13:38:43  停止 aedes broker（1883）
约 13:39:04  重启 aedes broker
```

## 2. 结果

| 指标 | 结果 |
| --- | ---: |
| T13 运行次数 | 10 |
| `T13_RESULT ok` | **10/10** |
| `T16_UPLOAD sent=true` | **10/10** |
| 唯一 `message_id` | 10 |
| PC 收到 | **9/10** |
| 掉线期间丢失 | **1 帧** |
| 恢复后收帧 | 5 帧（13:39:08–13:40:12） |
| PC 新增重复 | 0 |
| PC 端崩溃 | 0 |
| C5 需手动重启 | 否 |

## 3. 恢复时间线

| 时间 | 事件 |
| --- | --- |
| 13:38:43 | PC host `MQTT_DISCONNECT rc=Unspecified error` |
| 13:39:04 | PC host 自动 `MQTT_CONNECTED`（约 21 秒） |
| 13:39:08 | C5 重新发布第一帧，PC 恢复入库 |
| 13:40:12 | 第 10 次 T13 完成，PC 累计 9 帧 |

说明：PC 在 broker 恢复后自动重连；C5 也自动重连，无需重启固件。掉线窗口内的
1 帧没有被缓存/补发，属于当前 QoS1 + 非持久会话下的预期丢失。

## 4. 结论

- 本地 broker 掉线后，PC host 自动重连成功，未崩溃、未重复入库。
- C5 自动重连成功，恢复后继续发布，无需人工重启。
- 本次 10 次 T13 全部成功；PC 收到 9/10，丢失 1 帧发生在 broker 完全不可用的窗口内。
- 该结果证明“单点 broker 故障可恢复”，但**不证明零丢帧**；若要求零丢帧，需要：
  - MQTT 持久会话 / 离线队列；
  - 本地 broker 高可用；
  - 或 C5 侧增加离线缓存与补发。

## 5. 复现

```powershell
cd "E:\Industrial monitoring"
.\k230\tools\run_10_recovery.ps1
```

运行中手动停止/重启 aedes，然后检查：

```powershell
Get-Content pc_host\storage\source_events.jsonl -Tail 10
```

## 6. 限制

- 本次为软件触发，不是光电硬件触发；
- 模型仍为冻结的 v4，只验证链路恢复，不验证精度；
- 只做了一次 broker 掉线/恢复，未做断电、断网、C5 重启和长时间反复抖动测试。