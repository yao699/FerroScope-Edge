# T13 硬件光电触发全链路（P4 COM12 / C5 COM5）

日期：2026-12-06 12:25  
触发：E3F-DS30C4 NPN NO → 光耦 → K230 GPIO52，挡 0.5 s 后松开。

## K230

```text
T16_MESSAGE_ID k230-lp4-01:20250101_081726_1046572:1
T16_STATUS ok
T16_UPLOAD {"sent": true, "bytes": 1610, "reason": "ok"}
T13_TIMES {'trigger_to_capture': 11, 'inference': 19, 'total': 2244, 'stop': 988, 'load': 869}
T13_DET 4 × crack
T13_ERROR None
```

## PC 上位机

```text
DB id: 74
received_at: 2026-12-06T12:25:41.120+08:00
status: ok
labels: crack,crack,crack,crack
max_score: 0.36719
model: t08_full_v4_320_uint8
inference_ms: 19.0
total_ms: 2244.0
capture_latency_ms: 11.0
message_id: k230-lp4-01:20250101_081726_1046572:1
```

## C5

```text
C5_BRIDGE_STATS frames=2 pub_ok=2 pub_fail=0 offline=0 crc=0 bad_hdr=0 oversize=0 timeout=0 dup=1 acks=3
```

## 结论

- P4 恢复后，K230 → P4 → C5 → 本地 broker → PC 硬件触发链路成功。
- P4 当前为 COM12，C5 为 COM5，K230 为 COM16。
- 模型为 v4 冻结基线，仍把 scratch 判成 crack；本条只证明链路，不证明 scratch 精度。