# 最终验收清单

> 状态标记：`PASS` 已实测通过；`PARTIAL` 有证据但未满足最终口径；`BLOCKED` 缺硬件/数据；`TODO` 未开始。
>
> 只按证据判定，不按“代码写完”判定。

---

## 1. 核心链路

| 验收项 | 状态 | 证据 / 说明 |
| --- | --- | --- |
| K230 摄像头采集 | PASS | T04；OV5647 CSI2，800×480 |
| K230 KPU 推理 | PASS | T11/T13；v4 kmodel，推理 p50 19 ms |
| 光电触发 | PASS | 50/50 真实光电长跑；0 漏触发/0 超时；`docs/pc/reports/2026-12-06_50_hw_triggers.md` |
| K230 → P4 UART | PASS | 50/50 上传 |
| P4 → C5 UART | PASS | 50/50 转发 |
| C5 → 本地 MQTT | PASS | 30 帧长跑 31/31 有效 |
| PC 接收/存储 | PASS | 50/50 唯一帧；SQLite/JSONL |
| PC 去重 | PASS | 50 次长跑新增 0 重复；历史累计 3 条已去重 |
| 连续运行 | PASS | 50/50 真实光电（约 6 分 53 秒）+ 40/40 软件触发（约 10 分 26 秒） |

## 2. PC 上位机

| 验收项 | 状态 | 证据 / 说明 |
| --- | --- | --- |
| 用户/开发者双模式 | PASS | 登录、401/302、user 403 |
| 实时帧/详情/分页/搜索 | PASS | Web UI + API |
| 告警/来源事件 | PASS | `alerts.py`、`source_events.py` |
| 统计/性能页 | PASS | 小时统计、延迟 p50/p95 |
| 报表/CSV/小时导出 | PASS | Markdown/CSV |
| 断线重连 | PASS | 杀 broker/重启，5/5；10 帧掉线恢复 9/10 |
| 测试 | PASS | `56 passed, 7 subtests` |

## 3. 模型（未最终验收）

| 验收项 | 状态 | 说明 |
| --- | --- | --- |
| 四类数据与标注 | PARTIAL | 70 旧图 + 180 新图；stain 仍偏少 |
| v4 板端四类 | PARTIAL | 链路可跑；scratch 仍判 crack |
| v9b/v9d 板端 | BLOCKED | uint8 量化塌缩；仅 PC 可用 |
| 最终精度/mAP 验收 | TODO | 待后期重训与独立测试集 |
| 模型冻结 | PASS | 已停止调参，不阻塞主线 |

## 4. 工程与交付

| 验收项 | 状态 | 说明 |
| --- | --- | --- |
| README | PASS | 已按实际架构重写 |
| 演示脚本 | PASS | `docs/DEMO_SCRIPT.md` |
| 结果与证据 | PASS | `docs/RESULTS.md` |
| 5 分钟稳定性报告 | PASS | `docs/pc/reports/2026-12-04_5min_soak.md` |
| 10 分钟稳定性报告 | PASS | `docs/pc/reports/2026-12-06_10min_soak.md` |
| Broker 掉线恢复报告 | PASS | `docs/pc/reports/2026-12-06_broker_recovery.md` |
| GitHub 仓库 | PASS | `https://github.com/yao699/FerroScope-Edge`；commit `89712ad` |
| 最终演示视频 | TODO | 需录屏/剪辑 |
| 最终评审/质量门 | CONDITIONAL PASS | `docs/integration/reviews/final_quality_gate.md`；模型精度为阻断项；版本控制已在质量门后解决 |
| 简历描述 | TODO | 后期整理 |

## 5. 当前阻塞

1. **端口会随插拔变化**：当前 P4=`COM12`、C5=`COM5`、K230=`COM16`；2026-12-06 已按此完成 50/50 真实光电长跑。换口后必须以设备管理器为准。
2. **C5 网络依赖**：PC 当前 WLAN `192.168.0.105`，C5 `192.168.0.106`；IP 变化时必须同步改 C5 的 MQTT URI 并重烧。
3. **模型精度**：按用户决定冻结，等整个项目落地后再重训。
4. **最终演示材料**：视频、截图、最终评审未完成。

## 6. 一句话结论

```text
工程链路和 PC 上位机已达到可演示/可复现；
最终验收还差演示视频、最终质量门和模型精度。
```