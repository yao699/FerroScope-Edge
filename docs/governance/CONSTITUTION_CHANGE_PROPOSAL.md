# 宪法落地变更提案（待用户审批）

- 状态：**APPROVED / EXECUTED — 2026-11-24 用户全部批准 A1–A6，已执行**
- 日期：2026-11-24
- 提出：Lead
- 依据：用户 m00295；`AI_Agent_Constitution.md` V1.0；DSH/AgentTeams 实际 Schema。
- 原则：不覆盖已有文件；不重建团队；不打断 t3/t4；不启动业务开发；批准后逐项执行。

## 0. 已执行（仅文件层，不需团队变更）

以下为“保存宪法 + 建立执行入口”，已完成，不改变业务架构：

- `AI_Agent_Constitution.md` 保持原位（修正后 528 行，V1.0 + K230 修正记录）。
- 新增 `AGENTS.md`：DSH 自动注入的宪法执行入口。
- 新增 `docs/governance/CONSTITUTION_ENFORCEMENT.md`：能力矩阵、Preflight、Review/Verification、熔断、任务板质量门方案。
- 新增 `docs/governance/CONSTITUTION_REVIEW_CHECKLIST.md`：任务级检查清单。
- 新增 `docs/DECISIONS.md`：记录 D-001（采用宪法）、D-002（K230 取代 K210）、D-003（状态口径）。

> 未修改宪法正文，未修改 `PROJECT_PLAN.md`、`DAILY_TASKS.md`、`AGENT_REPORTS.md`，未创建/修改团队任务或成员配置。

## 1. 批准项与执行状态

| ID | 类型 | 变更 | 是否影响现有任务 | 建议 |
|---|---|---|---|---|
| A1 | 宪法修正案 | 正文 K210/k210_agent/k210/ → K230/k230_agent/k230/ | 否，纯文本 | 已执行；备份保留 |
| A2 | 宪法解释 | `tests/` 由 pc_agent 维护，Lead 审批测试策略 | 否 | 已写入 AGENTS.md |
| A3 | 宪法解释 | `BLOCKED` 映射为 `failed` + 输出前缀 `BLOCKED:` | 否 | 已写入 AGENTS.md |
| A4 | 任务板变更 | 新增 t33、t34；t32 依赖改为 t31,t34 | 是，新增 pending 任务；t32 仍 pending | 已创建并更新依赖 |
| A5 | 团队激活 | 向 5 名成员发治理激活消息，要求读 AGENTS.md/宪法 | 否，仅一次读取 | 已发送 5 条消息 |
| A6 | 未来配置 | 未来成员 `executionPrompt` 与所有 subagent/workflow prompt 加宪法启动句 | 否，仅未来 | 已写入 AGENTS.md 5.1 与执行矩阵 |

## 2. A1 宪法修正案：K210 → K230

**现状问题**：宪法标题与第 4、6、9、18 条仍写 K210；当前项目已由用户 m00028 改为 K230，直接执行会产生平台错配。

**建议改动**（仅在用户批准后编辑 `AI_Agent_Constitution.md`）：

- 标题：`K210` → `K230`；
- 第 4 条：`K210` → `K230`；
- 第 6 条：`K210` → `K230`；
- 第 9 条：`k210_agent` → `k230_agent`，`k210/` → `k230/`；
- 第 18 条：`K210` → `K230`；
- 其他出现 `K210/k210` 的路径同步替换；
- 文末加一行修正记录：

  ```text
  修正记录：2026-11-24，按用户决定将 K210 平台统一改为 K230；不改变宪法条款编号与语义。
  ```

**影响**：仅文本一致性；不影响任务、代码、硬件接线。

**回滚**：保留原文备份 `docs/governance/archive/AI_Agent_Constitution_V1.0_K210.md`，可一键恢复。

## 3. A2 宪法解释：tests 所有权

**现状问题**：宪法第 9 条写“`tests/` Lead 统一协调”；`PROJECT_PLAN.md` 写 pc_agent 维护 `tests/**`，Lead 审批测试策略。

**建议解释**（不改宪法正文，写入 `AGENTS.md` 与 `docs/DECISIONS.md`）：

- `tests/**` 的日常维护、测试脚手架、CI 脚本由 pc_agent 负责；
- 测试策略、验收口径、跨平台测试范围由 Lead 审批；
- 其他 Agent 可在自己域内写单元测试，但跨域测试文件先与 pc_agent/Lead 协调。

**影响**：明确职责，不改变现有任务负责人。

## 4. A3 宪法解释：BLOCKED 状态映射

**现状问题**：宪法要求标 `BLOCKED`；AgentTeams 任务状态只有 `in_progress/completed/failed/cancelled`，没有 `blocked`。

**建议映射**：

- 任务状态：`failed`；
- 任务输出开头：`BLOCKED: <阻塞原因>; need=<Lead/用户/设备/资料>; tried=<已尝试>; next=<建议>`；
- 同时用 `send_message` 通知 Lead；
- Lead 在 `AGENT_REPORTS.md` 与任务板视图里按 `BLOCKED:` 前缀检索；
- 不用 `completed` 伪装阻塞，不用 `cancelled` 代替失败。

**影响**：不新增 Schema；可被实际工具表达。

## 5. A4 任务板变更：新增 t33/t34，调整 t32

### 5.1 t33（requirements）

- **subject**：`宪法合规门禁规范与任务板字段映射`
- **kind**：`requirements`
- **assignee**：`pc_agent`
- **dependencies**：无
- **objective**：把 `AGENTS.md` 与 `docs/governance/CONSTITUTION_ENFORCEMENT.md` 落成可执行的任务板门禁规范，覆盖 Preflight、Review/Verification、熔断、文件/架构变更、BLOCKED 映射；不写业务代码。
- **acceptance**：
  1. `docs/governance/CONSTITUTION_GATE.md` 存在；
  2. 明确每个新任务的必填字段与验收模板；
  3. 明确原有 32 个 `work` 业务任务的替代门禁；
  4. 明确违反宪法的上报路径；
  5. 不含未验证的 Harness 能力声明。
- **verify**：
  - `Test-Path docs/governance/CONSTITUTION_GATE.md`
  - `Select-String -Path docs/governance/CONSTITUTION_GATE.md -Pattern 'Preflight','Review','Verification','BLOCKED'`
- **inScope**：`docs/governance/**`
- **outOfScope**：`hardware/**`、`algorithm/**`、`esp32p4/**`、`k230/**`、`pc_host/**`、`tests/**`（除文档引用）

### 5.2 t34（verification）

- **subject**：`最终交付宪法合规独立审计`
- **kind**：`verification`
- **assignee**：`hardware_agent`
- **dependencies**：`t31`、`t33`
- **objective**：对最终交付做独立审计，确认宪法合规门禁已执行、证据真实、无越界修改、无虚报完成。
- **acceptance**：
  1. `docs/governance/reviews/constitution_final_review.md` 存在；
  2. 逐项检查 Preflight、Review、Verification、熔断、文件范围；
  3. 给出 `verdict: pass` 或 `needs_revision`；
  4. 发现问题带文件/行号与 requiredFix；
  5. 不修改业务代码。
- **verify**：
  - `Test-Path docs/governance/reviews/constitution_final_review.md`
  - `Select-String -Path docs/governance/reviews/constitution_final_review.md -Pattern 'verdict: pass'`
  - `git status --short`
- **inScope**：`docs/governance/reviews/**`
- **outOfScope**：所有业务代码目录

### 5.3 t32 依赖调整

- 现状：t32（简历/总结）依赖 t31。
- 建议：改为依赖 `t31`、`t34`；只有宪法最终审计通过，才能写简历/总结。
- 执行方式：`agent_teams_edit_plan` 的 `update_task`，仅改 t32 依赖；t32 仍 pending，无 attempt。
- 影响：t32 延后到 t34 完成；不影响 t31 及之前任务。

### 5.4 为什么不给原有 32 个业务任务补原生 Review

- 现有任务均为 `work`，没有 `objective/acceptance/verify` 契约；
- `kind=review` 要求 `reviewedTaskId` 指向 `implementation`/`repair`；
- 运行中 `edit_plan` 不能改 kind/补契约；
- 强行重建任务会打断 t3/t4，违反“不擅自改架构/不打断进行中工作”。
- 因此用 t33 + t34 + 人工 Review 清单补足；未来任务再使用原生门。

## 6. A5 现有成员治理激活

批准后向 5 名成员各发一条消息（不改变任务）：

```text
Governance activation: before your next task, read E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md.
Apply Preflight, independent Review/Verification, and circuit-breaker rules.
Do not start new business work; reply with acknowledgement and any conflict.
```

- 目的：触发 `AGENTS.md` 注入刷新；已运行 Session 不会自动监听文件变化。
- 不打断当前构建/烧录；成员在下一步读取。
- 成员若报告冲突，Lead 记录并处理。

## 7. A6 未来成员与 Subagent 配置

### 7.1 未来长期成员

`agent_teams_add_member` 或 `plan.members[].executionPrompt` 追加：

```text
You must read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any task.
Preflight duplicate/conflict checks, independent review/verification, and circuit breakers are mandatory.
```

### 7.2 所有 Subagent / Workflow

每次调用 prompt 开头加：

```text
Read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any action.
```

- `workflow` 的每个 `agent(prompt)` 都要加；
- 子 Agent cwd 设为本项目；
- 子 Agent 输出必须由 Lead 复核，不直接作为最终证据。

## 8. 执行记录（2026-11-24，已完成）

用户已全部批准 A1–A6。实际执行：

1. **A1**：`AI_Agent_Constitution.md` 已修正 5 处 K210/k210 引用；修正前原文备份到 `docs/governance/archive/AI_Agent_Constitution_V1.0_K210.md`；新增修正记录。
2. **A2/A3**：`AGENTS.md` 已明确 `tests/` 由 pc_agent 维护、Lead 审批策略；`BLOCKED` 映射为 `failed` + 前缀。
3. **A4**：已创建 `t33`（requirements，pc_agent）与 `t34`（verification，hardware_agent，依赖 t31,t33）；`t32` 依赖已改为 `t31,t34`。
4. **A5**：已向 5 名成员发送治理激活消息；hardware_agent、algorithm_agent、p4_agent、k230_agent 已明确 ACK；pc_agent 已进入 t33 执行，视为已读取（其 t33 交付将作为确认证据）。
5. **A6**：未来成员 prompt 模板已写入 `AGENTS.md` 5.1；subagent/workflow 启动句已在 `AGENTS.md` 第 5 节与 `CONSTITUTION_ENFORCEMENT.md` 固化。
6. **验证**：文件层检查、哈希、任务板状态与 git 状态已记录；未修改业务代码、未重建团队。

> 治理文件当前未提交 Git；建议由 pc_agent 以独立 `[GOV]` 提交，避免与 T02/T03/T04/T05 的未提交业务改动混合。

## 9. 审批结果

- 用户 2026-11-24：**全部批准 A1–A6**。
- 执行状态：文件层完成；t33/t34 已创建；t32 依赖已更新；成员激活消息已发送。
- 未执行项：t33 待验收；t34 待 t31/t33 完成后审计。A1–A6 的“配置/文件动作”已执行，但“质量门通过”尚未发生。
- 后续：t33 由 pc_agent 完成并交 Lead 验收；t34 等待 t31/t33；现有 t3/t4 继续。