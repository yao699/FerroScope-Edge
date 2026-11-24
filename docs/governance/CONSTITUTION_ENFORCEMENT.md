# 宪法合规落地与执行矩阵

- 状态：APPROVED / ACTIVE — 用户 2026-11-24 全部批准 A1–A6；文件、任务板与成员激活已执行
- 日期：2026-11-24
- 适用：Lead、5 名长期成员、所有临时 Subagent/Workflow Agent
- 权威全文：`AI_Agent_Constitution.md` V1.0 + 2026-11-24 K230 修正（528 行）
- 执行入口：`AGENTS.md`

## 1. 结论摘要

1. DSH 实际支持的“项目级 Agent 指令自动注入”机制是 **`AGENTS.md` / `CLAUDE.md`**，不是任意命名的 Markdown 文件。`AI_Agent_Constitution.md` 本身不会被自动加载；因此新增根目录 `AGENTS.md` 作为执行入口。
2. 当前项目此前**没有** `AGENTS.md`、`CLAUDE.md`、`~/.dsh/AGENTS.md` 或 `~/.agents/AGENTS.md`；宪法此前不会自动进入任何 Agent 的上下文。
3. AgentTeams 没有“团队级系统提示”字段；只有成员级 `executionPrompt`，且运行中的团队不能通过 `edit_plan` 修改成员。不能用它给现有 5 名成员统一注入宪法。
4. AgentTeams 没有 `blocked` 状态、没有任务超时字段、没有文件锁、没有自动重复检测、没有自动架构变更检测；这些必须用“任务板预检 + 任务契约 + 消息上报 + 人工门”替代。
5. 原有 32 个业务任务全部是 `work`，不是 `implementation`/`repair`，因此**不能**事后给它们挂原生 `kind=review`。原生质量门只能用于新任务，或通过新增 `kind=verification` 门任务补足；新增的 t33（requirements）与 t34（verification）不在此列。
6. 宪法的 K210 标题/路径与当前 K230 项目冲突；已按用户 2026-11-24 的 K230 决定完成正文修正，原文备份在 `docs/governance/archive/AI_Agent_Constitution_V1.0_K210.md`。

## 2. Harness 能力核验（实际版本）

| 能力 | 实际机制 | 自动强制？ | 本项目落地 |
|---|---|---|---|
| 项目指令注入 | DSH `@deepseek-ai/dsh-agent-instructions` 0.2.2-rc.5，由 `@deepseek-ai/dsh-base` 默认挂载；候选文件 `AGENTS.md`、`CLAUDE.md`、`AGENTS.local.md`、`CLAUDE.local.md`；项目根由 `.git` 标记；每链 `maxBytes=65536` | 是，首次请求注入基线；后续在成功的 `read`/`write`/`edit` 或 resume 时刷新；**不是文件监听器** | 新增根 `AGENTS.md`，作为宪法执行入口；完整宪法留在 `AI_Agent_Constitution.md` |
| 任意文件名自动加载 | 不支持；`@path` 导入也不解析 | 否 | 不依赖 `AI_Agent_Constitution.md` 自动加载；用 `AGENTS.md` 引用并要求阅读全文 |
| 用户级指令 | `$DSH_HOME/AGENTS.md`、`$DSH_AGENTS_HOME/AGENTS.md`（默认 `~/.dsh`、`~/.agents`） | 是 | 当前均不存在；不修改用户全局配置 |
| 团队级系统提示 | 无；AgentTeams 只给每个成员 `executionPrompt` | 否 | 用 `AGENTS.md` 覆盖全工作区；成员级 prompt 仅作补充 |
| 成员级 prompt | `agent_teams_add_member` / plan member 的 `executionPrompt`；staged 阶段可改 | 创建时是；运行中否 | 现有成员不改配置；未来成员按 `AGENTS.md` 5.1 加宪法条款 |
| 运行中改成员 | `edit_plan` 运行中只允许 `update_task`；不能 `update_member` | 否 | 不用重建团队；用激活消息 + 文件读取触发刷新 |
| 子 Agent 全局提示 | 无；`subagent`/`subagent_fork`/`workflow` 只接受调用方 prompt | 否 | 每次调用在 prompt 开头加宪法启动句；同一 workspace 下 `AGENTS.md` 仍会加载，但作为第二道保险 |
| 任务质量契约 | `kind=requirements/implementation/verification/review/repair/integration`，带 objective/acceptance/verify/inScope | 仅对按契约创建的任务 | 新任务使用；现有 `work` 任务不能改造，新增 `verification` 门 |
| Review 门 | `kind=review` 必须引用已有 `implementation`/`repair` 任务 `reviewedTaskId`；verdict=pass 才完成 | 是，但需正确建任务 | 未来实现/修复任务配套 review；现有质量门仍是人工语义门 |
| 任务超时 | 无超时字段/自动计时 | 否 | 任务描述写时间盒；Lead 检查点；超时上报 |
| 重复检测 | 无自动语义查重；`writeScopes` 只做重叠警告 | 否 | Preflight 人工检查任务板/报告/代码/提交 |
| 文件锁 | 无；`writeScopes` 不是锁 | 否 | 互斥写范围 + 依赖串行 + Lead 协调 |
| `blocked` 状态 | 任务状态只有 `in_progress/completed/failed/cancelled` | 否 | 用 `failed` + 输出前缀 `BLOCKED:`，并消息 Lead |
| 架构变更检测 | 无自动检测 | 否 | RFC + Lead 批准；公共接口/协议/引脚/目录/技术栈变更必须走 |

**关键版本与位置**

- DSH CLI：`0.2.2-rc.5`（`.../node_modules/@deepseek-ai/dsh/package.json`）。
- 指令加载器：`@deepseek-ai/dsh-agent-instructions` `0.2.2-rc.5`；README 明确候选文件、65,536 字节预算、刷新条件与“不解析 `@path` 导入”。
- 当前 profile：`C:\Users\小妖\.dsh\profiles\desktop`，`package.json` 挂载 `@deepseek-ai/dsh-base`、`@nanmicoder/dsh-agent-teams` 0.1.31 等；`cordis.patch.yml` 只改模型/UI，不含团队级 prompt。
- AgentTeams 任务工具：当前会话提供的 `agent_teams_*` schema；无团队级 prompt、无 blocked 状态、无超时字段。

## 3. 任务前 Preflight（可执行检查表）

每个任务开始时，负责人必须在任务输出/报告中写 `Preflight:` 段，至少包含：

1. **任务板**：
   - 该任务是否已被他人认领？
   - 是否有重复/近似任务（同目标、同文件、同研究问题）？
   - 依赖是否全部 completed？
   - 本任务 `writeScopes` 是否与其他进行中任务重叠？
2. **已有成果**：
   - 读 `AGENT_REPORTS.md`、`docs/DECISIONS.md`、相关域报告；
   - `git log --oneline --all -- <path>` 查历史；
   - `grep`/`glob` 查同名函数、脚本、协议、引脚定义；
   - 查官方 SDK/示例是否已有实现。
3. **复用/重写决定**：
   - 复用：写明复用的文件/版本/接口；
   - 重写：写明现有方案、问题、不能复用原因、收益、成本，并获 Lead 同意。
4. **范围与验收**：
   - 目标、输入、输出、文件范围、依赖、验收标准、时间盒；
   - 不明确则先问 Lead，不自行假设。
5. **结论**：
   - `GO` / `NO-GO`；`NO-GO` 必须说明缺什么、需要谁决定。

> 没有 Preflight 记录就进入实现，视为违反宪法第七条、第八条、第十六条。

## 4. 交付前 Review / Verification

### 4.1 角色分离

- 作者不得自审通过。
- 关键任务由非作者成员 Review；最终门由未参与实现的成员/Lead 复核。
- Review 结论只允许 `pass` / `needs_revision` / `reject`；后两者必须带编号 findings（严重级别、问题、requiredFix）。

### 4.2 证据要求

每个交付必须附：

- 实际命令与退出码；
- 关键输出（失败日志、测试摘要、构建产物）；
- 产物路径、SHA-256（模型/固件/数据清单）；
- 环境（OS、Python/ESP-IDF/CanMV 版本、板卡、摄像头、供电）；
- 实机测试：设备编号、接线、测量点、重复次数；
- 未验证项：明确标 `UNVERIFIED`，不得写成通过。

### 4.3 通过条件

- Review `pass`；
- Verification 命令/实机证据齐全；
- 文件范围未越界；
- 下游依赖未被破坏；
- 文档/协议/引脚表与实现一致。

只有同时满足，任务才可标 `VERIFIED`；否则保持 `IMPLEMENTED`/`BLOCKED`/`FAILED`。

## 5. 熔断与上报

| 场景 | 触发阈值 | 动作 | 记录 |
|---|---|---|---|
| 重复修复 | 同一根因连续 2 次修复失败 | 停止修改，重新分析；向 Lead 报告 | 失败命令、根因假设、已试方案 |
| 重复修复升级 | 连续 3 次仍未解决 | 任务 `failed`，输出 `BLOCKED:`；Lead 决定重派/换方案 | 三次结果对比、下一步建议 |
| 任务超时 | 超过任务时间盒 50%，或到 Lead 检查点 | 停止扩展，报告进度/剩余工作/风险 | 时间盒、实际耗时、阻塞点 |
| 文件冲突 | `writeScopes` 重叠或 `git status` 有他人未提交改动 | 立即停写，通知 Lead；由 Lead 串行化 | 冲突文件、任务 id、diff 范围 |
| 架构变更 | 公共接口/协议/引脚/目录/技术栈变更 | 先写 RFC，Lead 批准后再改 | RFC 路径、影响面、回滚方案 |
| 证据不足 | 无法实机/无法复现 | 标 `UNVERIFIED`，不得完成 | 缺什么资料/设备、替代验证方案 |

**上报格式**

```text
[BLOCKED] task=<id> owner=<name>
现象：
已尝试：
结果：
根因判断：
需要 Lead 决定：
下一步建议：
```

## 6. 任务板质量门方案（已批准并执行）

### 6.1 现状

- 原有 32 个业务任务全部 `work`；t9/t17/t22/t27/t31 是“语义质量门”，不是 AgentTeams 原生 `kind=review`。
- 运行中团队不能改任务 kind，也不能给现有 work 任务补 `acceptance/verify` 契约；`edit_plan` 只允许改 pending 任务的依赖/负责人/描述。
- 已新增 t33（requirements）与 t34（verification）；t32 依赖已改为 t31,t34。

### 6.2 已新增任务

| ID | kind | 负责人 | 依赖 | 交付 | 验收 |
|---|---|---|---|---|---|
| t33 | requirements | pc_agent | — | `docs/governance/CONSTITUTION_GATE.md` | 覆盖 Preflight、Review/Verification、熔断、文件/架构变更；给出任务板字段映射；不写业务代码 |
| t34 | verification | hardware_agent | t31, t33 | `docs/governance/reviews/constitution_final_review.md` | 对最终交付做独立审计；逐项给出 pass/fail 与证据；发现虚报/越界/缺证据即 fail |
| 修改 t32 | — | pc_agent | t31 → t31,t34 | 同上 | 简历/总结只能在宪法最终门通过后开始 |

- t34 的 `verify` 建议：
  - `git status --short`（确认无越界未提交改动）；
  - `git log --oneline -10`（确认证据提交）；
  - 检查 `docs/governance/reviews/constitution_final_review.md` 存在且含 `verdict: pass`；
  - 检查 `AGENTS.md`、`AI_Agent_Constitution.md`、`docs/DECISIONS.md` 存在。
- t33/t34 均为原生质量 kind；t34 作为最终“宪法合规门”，t32 依赖它。
- 原有 32 个业务任务不重造；t33/t34 为新增任务，未打断 t3/t4。

### 6.3 未来任务规则

- 新实现/修复任务：`kind=implementation`/`repair`，必须带 `objective`、`acceptance`、`verify`、`inScope`。
- 配套 `kind=review`，`reviewedTaskId` 指向实现/修复任务；verdict 非 pass 即失败。
- 验证任务：`kind=verification`，带 objective/acceptance/verify。
- 所有新任务描述加一句：`Preflight and constitution compliance are mandatory; see AGENTS.md.`

## 7. 现有成员与 Subagent 的落地方式（已批准并执行）

### 7.1 现有 5 名成员

- 不重建团队（会打断 t3/t4）。
- 已于 2026-11-24 向 5 名成员各发一条治理激活消息：

  ```text
  Governance activation: before your next task, read E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md.
  Apply Preflight, independent Review/Verification, and circuit-breaker rules. Do not start new business work; reply with acknowledgement and any conflict.
  ```

- 该消息只触发一次读取，不改变任务；成员在下一次 `read` 后，指令加载器会刷新 `AGENTS.md`。
- 成员若已在执行任务，消息作为 Steer 到达下一步；不得打断当前构建/烧录。

### 7.2 未来成员

`executionPrompt` 追加：

```text
You must read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any task.
Preflight duplicate/conflict checks, independent review/verification, and circuit breakers are mandatory.
```

### 7.3 Subagent / Workflow

- 每次 `subagent`/`subagent_fork`/`workflow` 的 prompt 开头加：

  ```text
  Read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any action.
  ```

- `workflow` 脚本没有文件系统/网络，但每个 `agent(prompt)` 仍由子 Agent 执行；必须把启动句写进每个 prompt。
- 子 Agent 的 cwd 设为本项目；若不同，prompt 中重复宪法绝对路径。

## 8. 已知限制与不承诺

- `AGENTS.md` 是 workspace guidance，**不覆盖** DSH 系统/开发者/用户直接指令；不能把它描述成高于系统的强制层。
- 已运行 Session 不会自动监听文件变化；需要下一次 `read`/`write`/`edit` 或 resume 才刷新。治理激活消息是必要的。
- 没有团队级 prompt；没有自动重复检测；没有任务超时；没有文件锁；没有自动架构变更检测；没有 `blocked` 状态。
- 不能保证 Bash/外部进程遵守 `writeScopes`；最终必须由 Lead 审 diff。
- 不修改现有 profile、不安装插件、不改用户全局 `AGENTS.md`；本次只落地项目级文件与方案。

## 9. 验收检查（文件层）

```powershell
Test-Path AGENTS.md
Test-Path AI_Agent_Constitution.md
Test-Path docs/governance/CONSTITUTION_ENFORCEMENT.md
Test-Path docs/DECISIONS.md
(Get-FileHash AI_Agent_Constitution.md).Hash
(Get-FileHash AI_AGENT_CONSTITUTION.md).Hash   # Windows 同文件，应一致
git status --short
```

预期：`AGENTS.md`、治理文档、决策记录存在；`AI_Agent_Constitution.md`/`AI_AGENT_CONSTITUTION.md` 在 NTFS 上解析为同一文件且哈希一致；修正后宪法哈希记录在 `docs/DECISIONS.md`/`CONSTITUTION_CHANGE_PROPOSAL.md`；备份 `docs/governance/archive/AI_Agent_Constitution_V1.0_K210.md` 的哈希等于修正前原文 `E18FAE59…191D2`；不产生业务代码修改。