# 最终质量门报告

日期：2026-12-06  
审查人：Lead（项目协调者；本次为最终审计，非第三方独立评审）  
范围：K230 → P4 → C5 → 本地 MQTT → PC 上位机的工程闭环、PC 上位机、20 次硬件触发、文档与证据一致性。  
结论：**CONDITIONAL PASS（工程闭环有条件通过）**  
不允许对外宣称：“四类缺陷检测精度已验收通过”。

> **2026-12-06 补充（不改变原结论）**：真实光电触发已完成 **50/50** 长跑（0 漏触发、0 超时、PC 50/50 唯一帧、0 新增重复），证据 `docs/pc/reports/2026-12-06_50_hw_triggers.md`；版本控制已提交并推送 GitHub（`816660d` 起）。上述两项阻断已分别由 50 次长跑与版本控制解决；**模型精度仍是唯一高等级未验收项**，故仍为 CONDITIONAL PASS。

---

## 1. 结论摘要

| 项目 | 结论 | 依据 |
| --- | --- | --- |
| K230 采集 / KPU 推理 | PASS | T04、T13；v4 链路可跑 |
| 光电触发 | PASS | 20/20 边沿；20/20 端到端 |
| K230 → P4 UART | PASS | 20/20 `sent=true` |
| P4 → C5 → 本地 MQTT | PASS | PC 20/20 唯一帧 |
| PC 接收 / 存储 / 去重 | PASS | SQLite 91 行；本轮 20 唯一；无新增重复 |
| PC Web 上位机 | PASS | 登录、双模式、帧/告警/事件/性能/报表/CSV |
| PC 自动化测试 | PASS | `56 passed, 1 warning, 7 subtests passed` |
| 文档与当前端口一致性 | PARTIAL（已修正） | P4/C5 端口曾记录为 COM18/COM12，已改为 COM12/COM5 |
| 模型精度 | FAIL / 未验收 | v4 把 scratch 判成 crack；v9 仅 PC 可用 |
| 版本控制 / 可复现发布 | FAIL（阻断交付） | 工作区大量未提交/未跟踪，HEAD 仍为 `4cda1ef` |
| 演示视频 / 最终评审 | TODO | 未录屏、未独立评审 |

---

## 2. 实测证据

### 2.1 20 次硬件触发

日志：`k230/docs/evidence/t13_gpio_20_20261204.log`  
SHA-256：`C57DACCCFA93715452FF7E16AC2B02199CCFBAD05C4523A624A0898B0676B2E8`

```text
RUNS=20
T13_OK=20
SENT_TRUE=20
NO_TRIGGER=0
```

报告：`k230/docs/evidence/t13_gpio_20_pc_20261206.md`

### 2.2 PC 数据库

```text
TOTAL=91
UNIQUE_MID=87
NULL_MID=4
DUP_MID=0
LAST20=(20, 20)
duplicate_deliveries=3（历史累计，本轮无新增）
```

最后一条：

```text
id=94
received_at=2026-12-06T12:30:38.689+08:00
status=ok
labels=crack
max_score=0.27588
inference_ms=19.0
total_ms=2277.0
capture_latency_ms=11.0
message_id=k230-lp4-01:20250101_082223_1344084:1
```

### 2.3 PC 测试

命令：

```powershell
.\pc_host\.venv\Scripts\python.exe -m pytest pc_host\tests -q
```

结果：

```text
56 passed, 1 warning, 7 subtests passed in 2.02s
```

warning 为 FastAPI/Starlette 的 `httpx` 弃用提示，不影响功能。

### 2.4 Web / broker

```text
GET http://127.0.0.1:8000/api/health -> 200
{"ok":true,"source":{"name":"mqtt","state":"CONNECTED","detail":"127.0.0.1:1883 rc=Success"},
 "total":91,"valid":87,"invalid":4}

TCP 0.0.0.0:8000 LISTEN
TCP 0.0.0.0:1883 LISTEN
```

### 2.5 当前端口

```text
P4   = COM12
C5   = COM5
K230 = COM16
```

---

## 3. 发现项

### F-01（高，已知限制）模型精度未验收

- v4 板端仍把 scratch 判成 crack；20 次触发中多数结果是 crack，不是 scratch。
- v9b/v9d 的 uint8 kmodel 在板端输出塌缩，仅 PC float 可用。
- 结论：工程链路通过；模型精度不通过，不得对外写“四类检测已验收”。
- 处置：保持模型冻结；项目落地后重训；演示时明确“链路演示，模型待重训”。

### F-02（高，交付阻断）工作区未提交

- `git status` 显示大量已修改/未跟踪文件；HEAD 仍为 `4cda1ef`。
- 现有交付物（Web、host、证据、训练、报告）未形成可复现提交/标签。
- 结论：工程可运行，但不能作为“最终可交付版本”发布。
- 处置：在最终交付前统一提交，打 tag；提交前检查 `.gitignore`（venv、原始数据、日志、缓存不得入库）。

### F-03（中，文档一致性）端口记录曾过期

- `docs/DEMO_SCRIPT.md` 曾写 P4=COM18、C5=COM12；
- `docs/pc/DEMO_RUNBOOK.md` 曾把 C5 IP 写成 `192.168.0.105`（实际 C5 为 `.106`）。
- 已修正为 P4=COM12、C5=COM5、C5 IP=.106。
- 处置：后续换口/换 IP 后必须同步更新 README、Runbook、Demo Script、Acceptance Checklist。

### F-04（低，证据完整性）C5 计数器未在 20 次结束时采样

- 20 次证据以 PC 收到 20/20 唯一帧为主；C5 计数器只在单帧后采样到 `frames=2`。
- 结论：不影响链路结论，但 C5 段缺少“20 次后 frames=22”的直接日志。
- 处置：下次复测结束补读 `C5_BRIDGE_STATS`，或把 C5 日志纳入自动采集。

### F-05（低，交付材料）演示视频与独立评审未完成

- 用户明确“演示视频先不急着”；
- 最终质量门由 Lead 执行，非第三方独立评审。
- 结论：不阻断工程闭环；阻断“最终验收材料完整”。

---

## 4. 允许与不允许的表述

允许：

```text
已完成 K230 → P4 → C5 → 本地 MQTT → PC 的工程闭环；
20 次硬件光电触发 20/20 成功；
PC 上位机可接收、去重、存储、展示、统计、导出；
PC 测试 56 passed。
```

不允许：

```text
四类缺陷检测精度已验收通过；
scratch 已被正确识别；
模型已达到最终交付精度；
项目已全部完成。
```

---

## 5. 最终判定

**CONDITIONAL PASS（工程闭环有条件通过）**

通过条件：

1. 对外演示/简历中必须写明模型精度未最终验收；
2. 最终交付前提交工作区并打 tag；
3. 演示视频、最终独立评审可后补，不作为工程闭环阻断项。

阻塞项：

- 模型精度（F-01）；
- 版本控制/可复现发布（F-02）。

---

## 6. 复现命令

```powershell
# PC 测试
.\pc_host\.venv\Scripts\python.exe -m pytest pc_host\tests -q

# 20 次硬件触发
& '.\k230\tools\run_20_hw_triggers.ps1'

# Web / broker
aedes start --host 0.0.0.0 --port 1883
.\pc_host\.venv\Scripts\python.exe pc_host\web\server.py --host 0.0.0.0 --port 8000 --auth

# 健康检查
Invoke-RestMethod http://127.0.0.1:8000/api/health
```