# 宪法合规门禁规范（CONSTITUTION GATE）

- 文档 ID：GOV-GATE-001
- 版本：v1.0（RC1，2026-11-24）
- 状态：**ACTIVE（Lead 已验收；t34 最终审计）** — 由 t33（requirements）交付；t34 仍做最终独立审计
- 维护：`pc_agent`（治理文档）；批准：Lead；最终审计：t34
- 权威顺序：DSH 系统/开发者/用户直接指令 > `AGENTS.md` > 本规范 > 项目文档/任务描述
- 依据：`AI_Agent_Constitution.md` V1.0（528 行，含 K230 修正）、`AGENTS.md`、`docs/governance/CONSTITUTION_ENFORCEMENT.md`、`docs/governance/CONSTITUTION_REVIEW_CHECKLIST.md`、`docs/DECISIONS.md`（D-001/D-002/D-003）、任务板实测 Schema（`.agent-teams/industrial-vision-dual-platform/team.json`）
- 适用范围：Lead、hardware_agent、algorithm_agent、p4_agent、k230_agent、pc_agent，以及所有 `subagent`/`subagent_fork`/`workflow` 临时 Agent；覆盖**新任务**与**现有 32 个 `work` 任务**。

> 本规范只做一件事：把宪法条款翻译成**任务板上可执行、可检查、可留痕**的步骤。它不新增业务功能，不修改团队配置，不承诺 Harness 不具备的自动化能力（见 §10）。

---

## 0. 速查（命令式摘要）

开工前必须完成并记录 `Preflight:`；交付前必须有**独立** Review（`pass` 才有效）与**实跑** Verification 证据；只有两者齐全才算 `VERIFIED`。

| 门 | 何时 | 一句话动作 | 留痕位置 |
| --- | --- | --- | --- |
| G-PF Preflight | 开工前 | 查重、查依赖、查 `writeScopes` 冲突、查已有成果 | 任务 output 的 `Preflight:` 段或任务报告 |
| G-RV Review | 交付前 | 非作者评审，结论只认 `pass` | `kind=review` 任务（新任务）或 `docs/integration/reviews/*.md`（现有 work 任务） |
| G-VF Verification | 交付前 | 真实命令 + 退出码 + 关键输出 + 产物哈希 + 环境 | `commandsRun`/`acceptanceResults`/`changedPaths` + 报告 |
| G-CB Circuit Breaker | 执行中 | 修复 2 次失败暂停、3 次 `failed`；超时 50% 报告；冲突停写 | 任务 output + 消息上报 |
| G-RP Reporting | 任何阻塞/违规 | `failed` + `BLOCKED:` 前缀 + 消息 Lead | 任务 output、`AGENT_REPORTS.md` 阻塞表 |

**状态速查**：任务板 `completed` **不等于** `VERIFIED`。`VERIFIED` = 独立 Review `pass` + Verification 证据齐全 + Lead 验收记录（§5.5）。

---

## 1. 术语与状态机

### 1.1 宪法状态 ↔ 任务板状态

宪法第 3 条定义 8 个状态；AgentTeams 只有 6 个任务状态（`pending/claimed/in_progress/completed/failed/cancelled`）。映射如下，**不得混用**：

| 宪法状态 | 任务板 `status` | `output` 前缀/字段 | 含义与下游 |
| --- | --- | --- | --- |
| `PLANNED` | `pending` | — | 未认领；依赖未满足 |
| `IN_PROGRESS` | `claimed` → `in_progress` | `Preflight:` 段 | 已认领，已过 Preflight |
| `IMPLEMENTED` | `completed` | `IMPLEMENTED:` + `changedPaths`/`acceptanceResults` | 作者自述实现完成，**未过复审**；下游 review 门可开始 |
| `BUILD_PASSED` | `completed` | `BUILD_PASSED:` + `commandsRun` 中的构建命令 | 仅证明编译/构建；不等于可运行 |
| `HARDWARE_TESTED` | `completed` | `HARDWARE_TESTED:` + 实机证据字段 | 仅证明该次实机测试；不等于验收 |
| `VERIFIED` | `completed`（任务板无此状态） | `VERIFIED:` + Review `pass` 引用 + Verification 证据 | 任务级验收完成；由 Lead 在 `AGENT_REPORTS.md` 质量门表记录 |
| `BLOCKED` | `failed` | `BLOCKED:` 开头（§8） | 阻塞；需 Lead 决策后才能重派 |
| `FAILED` | `failed`（review 任务另带 `verdict`） | 无 `BLOCKED:` 前缀；review 任务带 `findings` | 尝试后失败/验证不通过 |

### 1.2 任务板生命周期事实（实测）

- 认领：`agent_teams_claim_task` → 返回 `attempt_id`；`claimed` 不能直接跳 `completed`，必须先进 `in_progress`。
- 更新：每次 `agent_teams_update_task` 必须带当前 `attempt_id`；被拒（stale）说明任务已被改派/接管，**立即停止**，不得把旧结果贴到新 attempt。
- 结论：`verdict` 仅对质量类任务（review/requirements/verification/integration）有意义；`implementation/repair` 另需 `changedPaths`。
- 下游解锁：由任务 `dependencies` 驱动；**本规范不假设任何“自动质量门”**——门是否通过由 `verdict`、证据字段与 Lead 记录共同判定。

---

## 2. 任务板字段映射（新任务必填）

### 2.1 实测 Schema（唯一事实来源）

任务板任务对象实际键（`team.json`，34 个任务取并集）：
`id, profileSeedId, subject, description, status, assignee, dependencies, attempt, attemptId, reassigning, kind, round, objective, inScope, outOfScope, acceptance, verify, deliverables, nonGoals, output, changedPaths, acceptanceResults, commandsRun, createdAt, updatedAt, verdictStartSnapshot`。

**关键结论**：任务板**没有**独立的 `writeScopes`、`timebox`、`reviewedTaskId` 字段；质量契约通过 `kind` + `objective/acceptance/verify/inScope/outOfScope/deliverables/nonGoals` 表达。因此 `writeScopes` 与时间盒必须**写进 `description` 的固定行**，并由人工门执行（§10 第 2、3 条）。

### 2.2 八个必填项与落点

| # | 必填项 | 写入位置 | 缺失时 | 格式要求 |
| --- | --- | --- | --- | --- |
| 1 | **目标** | `objective`（质量类任务）；`work` 任务写入 `description` 首句 | 不得开工 | 一句话说明要交付什么、为什么 |
| 2 | **交付物** | `deliverables`（仓库相对路径或 glob 数组） | 不得开工 | 必须可 `Test-Path`/`git ls-files` 验证 |
| 3 | **验收标准** | `acceptance`（数组，逐条可判定） | 不得开工 | 含数值口径（如 mAP@0.5≥0.70、≥3 轮×100 帧、P95） |
| 4 | **依赖** | `dependencies`（任务 id 数组） | 依赖未 `completed` 不得开工 | 质量门也作为依赖（如 t32 依赖 t31、t34） |
| 5 | **writeScopes** | `description` 固定行：`writeScopes: ["pc_host/**", "tests/**"]` | 不得开工 | 路径 glob，互斥；**只是警告，不是文件锁** |
| 6 | **时间盒** | `description` 固定行：`timebox: 4h; checkpoint: Day X 18:00` | 不得开工 | 必须写检查点；无自动计时（§7.2） |
| 7 | **Review 证据** | 新任务：`kind=review` 任务 + `reviewedTaskId`；现有 work 任务：人工 Review 报告 | 不得标 `VERIFIED` | 评审人必须非作者；结论 `pass` 才有效 |
| 8 | **Verification 证据** | `commandsRun` / `acceptanceResults` / `changedPaths`；报告内 `Verification:` 段 | 不得标 `VERIFIED` | 命令 + 退出码 + 关键输出 + 产物 SHA-256 + 环境 + 时间 |

补充：`inScope`/`outOfScope` 定义文件范围（与 `writeScopes` 一致）；`nonGoals` 写明不许做的事，防止范围膨胀（宪法第 8 条）。

### 2.3 任务类型选择（禁止用 `work` 承载新实现）

| 任务性质 | 必须使用的 `kind` | 配套门 |
| --- | --- | --- |
| 新实现 | `implementation` | 独立 `review`（`reviewedTaskId` 指向本任务） |
| 缺陷修复 | `repair` | 独立 `review` |
| 验证/审计 | `verification` | 不需要 review；输出 `verdict` + 证据 |
| 规范/需求 | `requirements` | 输出 `verdict`；Lead 批准 + 最终审计 |
| 现有 32 个历史任务 | `work`（不可改） | 独立 verification 门 + 人工 Review（§6） |

> 项目实测：当前 34 个任务中 32 个 `kind` 为空（`work`）、t33=`requirements`、t34=`verification`；尚无 `implementation`/`repair`/`review` 实例。首次使用时应由 Lead 在创建后**核验**任务对象确实带 `objective/acceptance/verify/inScope`，未见字段即视为“原生门未建立”，改用 §6 的人工门。

### 2.4 任务描述模板（复制使用）

```text
[goal] <一句话目标；对应宪法条款>
[deliverables] <路径1>, <路径2>（glob 允许）
[acceptance] 1) ... 2) ... 3) ...（每条可被命令或实机证据判定）
[deps] t??（须 completed）；门依赖：t?? (review)
[writeScopes] pc_host/**, tests/**
[timebox] 4h; checkpoint: <日期 时间/里程碑>
[review] kind=review t??（reviewedTaskId=t??），评审人非作者
[verification] 命令/退出码/产物路径+SHA-256/环境（实机写设备+接线+供电）
[nonGoals] 不修改 <他人域>；不改公共接口
[constitution] Preflight and constitution compliance are mandatory; see AGENTS.md.
```

---

## 3. G-PF Preflight（开工前门）

### 3.1 必须执行的六项检查

1. **任务板**：`agent_teams_status` 确认任务未被他人认领、无同目标重复任务、依赖全部 `completed`。
2. **已有成果**：读 `AGENT_REPORTS.md`、`docs/DECISIONS.md`、`docs/<domain>/reports/`、`docs/integration/rfc/`、`docs/integration/reviews/`。
3. **代码/资料检索**：`grep`/`glob` 查同名函数、脚本、协议、引脚；`git log --oneline --all -- <path>` 查历史；核对官方 SDK/示例（宪法第 4、16 条）。
4. **文件范围**：把自己的 `writeScopes` 与所有 `in_progress`/`claimed` 任务的 `writeScopes` 文本比对；`git status --short` 检查是否有**他人路径**的未提交改动（有则停写上报，§7.3）。
5. **复用判断**：能复用则写明复用文件/版本；决定重写必须写“现有方案问题/为何不能复用/收益/成本”并获 Lead 同意（宪法第 2 条）。
6. **范围与时间盒**：目标、输入、输出、依赖、验收、时间盒、检查点齐全；不明确先问 Lead，不自行假设（宪法第 8 条）。

### 3.2 Preflight 记录模板（写入任务 output）

```text
Preflight: task=<id> attempt=<id> owner=<name>
- scope: writeScopes=[...]; outOfScope=[...]
- board: assignee=<me>; deps=<ids> completed=yes/no; duplicates=<none|task ids>
- writes: overlap=<none|task-id>; git status=<clean|others' paths: ...>
- existing work: AGENT_REPORTS=<rows>; DECISIONS=<D-xxx>; reports=<paths>; search=<hits>
- reuse/rewrite: reuse=<path@rev> | rewrite=<reason + Lead approval ref>
- assumptions: UNVERIFIED: <...>
- timebox: <h>; start=<time>; checkpoint=<...>
- result: GO | NO-GO
```

判定规则：

- `GO`：六项齐全，无冲突，依赖已完成 → 允许开工。
- `NO-GO`：重复任务 / 依赖未完成 / `writeScopes` 重叠 / 他人未提交改动 / 关键资料缺失 → **停止**，`send_message` 给 Lead 说明缺什么、需要谁决定（宪法第 7、13 条）。不得“先做再报”。

---

## 4. G-RV Review（交付前独立评审门）

### 4.1 独立性规则（硬约束）

- 作者**不得**评审自己的交付（宪法第 20 条）。
- 评审人必须是：非本任务负责人、非同一 attempt 发起者、非该实现派生出的 subagent；跨平台联调类任务由 Lead 指定非相关域成员。
- 同一人不得在同一任务上同时拥有 `implementation/repair` 与 `review` 两个 attempt。

### 4.2 新任务（原生门）

流程：`implementation/repair` 完成 → 提交 `changedPaths`、`acceptanceResults`、`commandsRun` → 依赖它的 `kind=review` 任务解锁 → 非作者评审 → `verdict=pass` 才 `completed`。

- `verdict=needs_revision` / `reject` 必须 `failed` 并带 `findings`（`id`、`severity`、`problem`、`requiredFix`，建议附 `file`/`line`）。
- Review 未 `pass` 前，实现任务保持 `IMPLEMENTED` 语义，下游任务保持 `pending`（禁止提前开工）。
- `reviewedTaskId` 只能指向 `implementation`/`repair`；指向 `work` 任务无效（本板无实例，首次使用需 Lead 核验，§10 第 4 条）。

### 4.3 现有 `work` 任务（替代门）

现有 32 个任务没有原生契约，**不能**事后挂 `kind=review`。替代流程：

1. 任务作者在 output 写 `IMPLEMENTED:` + 证据字段（§5）。
2. Lead 指定的非作者评审人按 `docs/governance/CONSTITUTION_REVIEW_CHECKLIST.md` 填写清单，产出 `docs/integration/reviews/<门名>_review.md`。
3. 报告首部必须含 `verdict: pass` 或 `verdict: needs_revision`，后者带编号 findings + 文件/行号 + requiredFix。
4. Lead 在 `AGENT_REPORTS.md` 质量门表记录结论；只有 `pass` 才解锁下游。

### 4.4 Review 检查维度（逐项给结论）

| 维度 | 检查内容 | 证据来源 |
| --- | --- | --- |
| 需求符合性 | 交付物/验收逐条对照 | `acceptance` + `acceptanceResults` |
| 架构/接口一致性 | 公共接口、协议、目录、技术栈是否被擅自改动 | `git diff` + `docs/DECISIONS.md` + RFC |
| 是否重复造轮子 | 是否有可复用实现被重写 | `AGENT_REPORTS.md`、域报告、`grep` |
| 未验证假设 | 是否有 `UNVERIFIED` 被当事实使用 | 报告 `assumptions` 段 |
| 跨模块影响 | 是否影响他人域/公共契约 | `changedPaths` vs `writeScopes` |
| 测试证据 | 命令、退出码、产物哈希、环境是否齐全 | `commandsRun`、报告 |
| 代码/文档规范 | 命名、格式、文档与实现一致 | `git diff --check`、README/协议文档 |

### 4.5 结论语义

- `pass`：唯一通过结论；评审人必须能复跑关键命令或核对实机证据。
- `needs_revision`：必须失败并带 findings；作者修复后用**新 attempt** 重审；不得在原 attempt 上口头翻案。
- `reject`：方向性错误，Lead 重新规划；`failed` + findings。
- 任何“口头通过”“聊天里说可以”都不构成 Review 结论。

### 4.6 关于 requirements 任务的 verdict

`requirements`/`verification` 任务的 `verdict=pass` 表示“**规范/审计内容完整性**自评通过”，不是对任何实现的质量门结论，也不豁免 Lead 批准与 t34 审计。作者可在自己的 requirements 任务上给出 `verdict`，但不得用它替代对实现的独立 Review。

---

## 5. G-VF Verification（证据门）

### 5.1 最小证据集（缺一不可）

| 证据 | 要求 | 示例 |
| --- | --- | --- |
| 命令 | 完整可复跑（含工作目录/解释器） | `python -m pytest tests -q` |
| 退出码 | 实际退出码，不得推断 | `0` / `1` |
| 关键输出 | 通过/失败摘要、错误行原文 | `10 passed in 0.66s` |
| 产物 | 路径 + `SHA-256`（模型/固件/数据清单/报告） | `Get-FileHash best.onnx` |
| 环境 | OS、Python/ESP-IDF/CanMV 版本、依赖锁 | `Python 3.12.13`、`git 2.48.1` |
| 时间 | 实测日期时间（本地时区） | `2026-11-24 12:20 +08:00` |
| 硬件 | 设备型号、串口、接线、供电、重复次数 | `K230 LP4 V3.0 / COM7 / 5V2A / 3 轮` |
| 未验证项 | 明确 `UNVERIFIED` 与缺什么资料 | `UNVERIFIED: P4 PSRAM 峰值` |

### 5.2 提交方式

- 质量类任务（`implementation`/`repair`/`verification`/`integration`）：`acceptanceResults`（逐条 `criterion/status/evidence`）+ `commandsRun`（`command/status/exitCode/evidence`）+ `changedPaths`（实现/修复）。
- `work` 任务同样**应当**提交上述结构化字段（实测先例：任务板 t5 任务对象带 4 条 acceptanceResults、7 条 commandsRun、14 个 changedPaths，可由团队任务板 t5 复核）；但**不得**据此声称拥有原生门（§6.4）。
- 报告内另写 `Verification:` 段（模板见 `CONSTITUTION_REVIEW_CHECKLIST.md`），供人工评审复核。

### 5.3 真实性红线（宪法第 3、5、19 条）

- 未执行的命令不得写“已通过”；失败命令必须写 `failed` 并保留错误原文。
- 不得用“应该”“预计”“通常”替代实测；不得把 `IMPLEMENTED`/`BUILD_PASSED`/`HARDWARE_TESTED` 写成 `VERIFIED`。
- 部分通过：逐条标 `passed`/`failed`，整体不得标 `VERIFIED`。
- 证据不可复现时标 `UNVERIFIED` 并上报，不得删改历史证据（宪法第 24 条）。

### 5.4 分层测试顺序（宪法第 19 条）

静态检查（`git diff --check`、语法/格式）→ 单元测试（`pytest tests/unit`）→ 模块集成（`tests/integration`）→ 构建（`idf.py build` / CanMV 脚本）→ 模拟环境 → 实机（日志+样张+时延）→ 系统整体（`tests/e2e`）。按模块选择适用层，但不得跳过可执行的层。

### 5.5 `VERIFIED` 判定

同时满足才可写 `VERIFIED:`：① 独立 Review `pass`（或人工门报告 `pass`）；② Verification 证据齐全；③ 文件范围未越界（`changedPaths ⊆ writeScopes`）；④ 下游依赖未被破坏；⑤ 文档/协议/引脚表与实现一致。任何一项不满足，保持 `IMPLEMENTED` / `BLOCKED` / `FAILED`。

---

## 6. 现有 32 个 `work` 任务的替代门禁

### 6.1 事实基线（已核验）

- 任务板 34 个任务：32 个 `work`（T01–T32，`kind` 为空）、t33 `requirements`、t34 `verification`。
- 32 个 work 任务没有 `objective/acceptance/verify` 契约；运行中团队不能改 `kind`、不能补契约（`CONSTITUTION_ENFORCEMENT.md` §6.1）。
- 5 道质量门 G1–G5 = T09/T17/T22/T27/T31，均为 `work`，属“语义门”，不是原生 `kind=review`。
- t34（`verification`，依赖 t31、t33，负责人 hardware_agent，inScope `docs/governance/reviews/**`）是宪法最终门；t32 依赖 t31、t34（实测 `dependencies: ["t31","t34"]`）。

### 6.2 三层替代门（对每个 work 任务）

| 层 | 谁做 | 产出 | 通过条件 |
| --- | --- | --- | --- |
| L1 作者证据 | 任务负责人 | `IMPLEMENTED:` + `acceptanceResults`/`commandsRun`/`changedPaths`（或报告 `Verification:` 段） | 证据齐全、真实、可复跑 |
| L2 人工 Review | Lead 指定的非作者 | `docs/integration/reviews/<门>_review.md`（清单 + `verdict`） | `verdict: pass`；否则 `needs_revision` 带 findings |
| L3 Lead 验收 | Lead | `AGENT_REPORTS.md` 质量门表 + 任务 output 注记 | 记录 `VERIFIED`/`BLOCKED` 与依据 |

> 质量门任务（T09/T17/T22/T27/T31）本身就是 L2 的执行者：其“交付物”是评审报告，评审人必须非被评审任务的作者。

### 6.3 逐门映射

| 门 | 任务 | 被评审对象 | 替代门操作 | 最终审计 |
| --- | --- | --- | --- | --- |
| G1 模型 | T09 | T08 训练/导出 | 非作者按 §4.4 出 `model_review.md`，`pass` 后解锁 T10/T11 | t34 抽查证据真实性 |
| G2 接口 | T17 | T14/T15/T16 协议 | `interface_review.md`，双平台字段映射逐项核对 | t34 |
| G3 对比 | T22 | T21 报告 | `comparison_review.md`，原始 CSV 可复算 | t34 |
| G4 稳定性 | T27 | T23/T24/T25/T26 | `stability_review.md`，问题清单闭环 | t34 |
| G5 最终 | T31 | T30 验收/归档 | `final_review.md`，命令可复跑、无夸大 | t34 汇总 |
| 宪法终门 | t34 | 全项目治理执行 | `docs/governance/reviews/constitution_final_review.md`，逐项 pass/fail | Lead 验收；t32 解锁 |

### 6.4 禁止事项

- 不得把 `work` 任务描述成“原生 Review 门”，不得声称 `work` 任务具备 `verdict` 契约。
- 不得新建指向 `work` 任务的 `kind=review`（`reviewedTaskId` 只能指向 `implementation`/`repair`）。
- 不得因为“没有原生门”就跳过 L1/L2/L3 任一层的证据。
- 不得在未获 Lead 同意时重造历史任务以套用原生门（会打断进行中工作，违反宪法第 10 条）。

### 6.5 过渡规则

- 自 t33 起：所有**新**实现/修复任务必须用 `implementation`/`repair` + 配套 `review`；验证用 `verification`。
- 现有 work 任务在完成时补交结构化证据（§5.2），并接受 §6.2 三层门。
- 现有任务若在完成前暴露出范围变更（新增文件、跨域），先走 §7.4 架构/范围变更流程，不得静默扩围。

---

## 7. G-CB 熔断（Circuit Breaker）

### 7.1 重复修复

- 计数口径：**同一根因、同一失败签名**（相同错误行/断言/日志关键片段）为一次；换措辞、换命令但根因不变仍计同一次。
- 第 2 次修复失败：停止修改，写“现象/已试方案/每次结果/当前根因判断”，回到分析或做最小复现实验（宪法第 11 条）。
- 第 3 次仍未解决：任务 `failed`，output 以 `BLOCKED:` 开头，`send_message` 给 Lead；由 Lead 决定换方案/降级/改派。新 attempt 必须记录与上一次的差异，否则不得重开。
- 禁止在没有新证据时重复相同修复动作。

### 7.2 任务超时

- 每个任务描述必须含 `timebox` 与检查点（§2.2 第 6 项）。
- 已用时间 ≥ 50% 且完成度明显不足，或到达检查点未完成：报告进度、剩余工作、风险，停止扩展范围（宪法第 3、21 条）。
- 不得用“再试一次”无限延长；延长必须由 Lead 更新 `timebox` 并记录原因。

### 7.3 文件冲突

触发条件（任一）：两个进行中任务 `writeScopes` 重叠；`git status --short` 出现他人路径的未提交改动；目标文件在本次 attempt 期间被外部修改。

动作：立即停止写入 → `send_message` 给 Lead（冲突文件、任务 id、diff 范围）→ 等 Lead 串行化或改派；**不得**自行 `git checkout`/`revert`/`reset` 他人改动，不得 `git clean`。

### 7.4 架构/公共契约变更

适用范围：公共接口、通信协议、硬件引脚分配、目录结构、技术栈、全局配置（宪法第 9、12、23 条）。

流程：先写 RFC 到 `docs/integration/rfc/RFC-<编号>-<slug>.md`（动机、现状、方案、影响面、兼容策略、回滚、验证计划）→ 通知 Lead 与受影响成员 → Lead 批准（高风险项按宪法第 23 条报用户）→ 再改 Schema/实现/测试。未批准前不得先改后报。

### 7.5 证据不足 / 无法实测

- 缺设备/资料/权限：标 `UNVERIFIED`，说明缺什么、替代验证方案、预计恢复条件；影响交付时转 `BLOCKED:`（§8）。
- 不得用文字推测替代实机验证（宪法第 5、19 条）。

---

## 8. BLOCKED 映射与上报（G-RP）

### 8.1 操作步骤（按序执行）

1. `agent_teams_update_task`：`status=failed`，`output` 以 `BLOCKED:` 开头（不得用 `completed`/`cancelled` 表达阻塞）。
2. output 内附结构化字段：`blocked_reason`（现象）、`tried`（已尝试与每次结果）、`root_cause`（当前判断）、`need`（需要 Lead/用户/设备/资料中的哪一项）、`next`（建议）。
3. `agent_teams_send_message(to="captain")`：`source_task_id` + `source_attempt_id` + 同内容摘要。
4. 在任务报告/`docs/<domain>/reports/` 写 `BLOCKED` 记录；`pc_agent` 汇总进 `AGENT_REPORTS.md` 阻塞表。
5. Lead 决策：补依赖/换方案/改派/降级 → 新 attempt 或新任务；原任务保留 `failed` 与证据（不可改写历史）。
6. 恢复后新 attempt 必须引用原 `BLOCKED` 记录与解除条件（例如“依赖 t?? 已 completed”）。

### 8.2 输出格式

```text
BLOCKED: <一句话现象>
- task=<id> attempt=<id> owner=<name>
- tried: <方案1 → 结果1；方案2 → 结果2>
- root_cause: <当前判断；UNVERIFIED 项标注>
- need: <Lead 决策 | 用户资料 | 设备 | 依赖任务>
- next: <建议动作与预计条件>
```

### 8.3 禁止

- 用 `completed` 伪装阻塞；用 `cancelled` 代替失败；静默等待；编造替代结果（宪法第 13 条）。

---

## 9. 违反宪法的上报路径

### 9.1 分级

| 级别 | 情形（示例） | 上报对象 | 记录位置 |
| --- | --- | --- | --- |
| P1 严重 | 虚报完成/伪造测试结果；越界修改他人域；擅自改协议/引脚/目录/技术栈；密钥入库 | Lead → 用户 | `docs/DECISIONS.md` + `AGENT_REPORTS.md` + t34 审计 |
| P2 中等 | 缺 Preflight；自审通过；证据缺失；超时未报告；`writeScopes` 越界未申请 | Lead | 任务 output + 域报告 |
| P3 轻微 | 文档与实现不一致；模板字段缺失；命名/格式问题 | Lead（可在下次 Review 汇总） | 评审报告 findings |

### 9.2 上报模板

```text
[VIOLATION] severity=<P1|P2|P3> task=<id> attempt=<id> reporter=<name>
- 事实：<发生了什么；引用条款>
- 证据：<命令/文件:行/提交哈希/消息引用>
- 影响：<影响哪个任务/交付/下游>
- 建议处置：<回滚/重做/补证据/评审>
```

### 9.3 路径

1. 发现者 → Lead（`agent_teams_send_message`，`to="captain"`），同时把事实写进自己的任务 output 或域报告；**不得**自行修改他人域文件“顺手修好”。
2. Lead 判定：要求原负责人补正（新 attempt）或改派；P1 上报用户。
3. 结论记录：`AGENT_REPORTS.md` 质量门/阻塞表；涉及决策的写 `docs/DECISIONS.md`（宪法第 25 条）。
4. 最终由 t34 全项目审计复核“是否有未上报的违规”。

### 9.4 时限

发现即报，不晚于当前任务的下一次 `update_task`/检查点；不得压到任务结束才报。Lead 的处理节奏以项目检查点为准（本规范不承诺自动 SLA）。

---

## 10. 未验证/不存在的能力声明（No-Claims）

以下各项均已实测或由权威文档确认，**不得**在任务描述、报告或汇报中声称相反能力：

| # | 能力 | 实际情况 | 本规范对策 |
| --- | --- | --- | --- |
| 1 | `blocked` 任务状态 | 不存在（仅 `pending/claimed/in_progress/completed/failed/cancelled`） | `failed` + `BLOCKED:` 前缀（A3 已批准） |
| 2 | 原生 `writeScopes` 字段 | 不存在；仅文本约定，无文件锁 | 写入 `description`，人工比对（§3、§7.3） |
| 3 | 时间盒字段/自动计时 | 不存在 | 文本写 `timebox` + Lead 检查点（§7.2） |
| 4 | `reviewedTaskId` 字段 | 本板 34 个任务均无实例；AGENTS.md 规定 review 需指向 implementation/repair | 首次使用由 Lead 核验；未见字段则走人工门（§4.2/§4.3） |
| 5 | 运行中修改任务 `kind` | 不允许（`edit_plan` 仅限 pending 的依赖/负责人/描述） | 现有任务不重造，走 §6 |
| 6 | 自动查重 / 自动架构变更检测 / 文件锁 | 均无 | Preflight 人工检索 + RFC 流程 |
| 7 | 团队级系统提示 | 无（仅成员级 `executionPrompt`） | 依赖 `AGENTS.md` 注入 + 激活消息 |
| 8 | `AGENTS.md` 文件监听 | 非监听器；在下一次 `read`/`write`/`edit` 或 resume 时刷新 | 治理变更后发激活消息并要求确认 |
| 9 | Bash/外部进程遵守 `writeScopes` | 不保证 | Lead 审 `git diff` 与 `changedPaths` |
| 10 | `work` 任务的结构化字段 = 原生门 | 工具接受字段（t5 先例），但无 `verdict` 契约 | 仅作人工门输入（§5.2/§6.4） |
| 11 | 任务状态跳转 | `claimed` 不能直接 `completed`；必须 `in_progress` | 按状态机操作；stale attempt 即停 |
| 12 | 自动解锁下游 | 由 `dependencies` 驱动，非质量门通过驱动 | 门结论以 `verdict`/报告/Lead 记录为准 |

---

## 11. 执行自检清单（每个任务复制）

- [ ] Preflight 六项已查并写 `Preflight:` 段，结论 `GO`；否则已上报 `NO-GO`。
- [ ] `writeScopes` 已写入任务描述，且与实际 `git diff --name-only` 一致。
- [ ] 时间盒与检查点已写，已用时间未超 50% 未报告。
- [ ] 交付前已提交 `commandsRun`/`acceptanceResults`/`changedPaths`（或报告 `Verification:` 段）。
- [ ] Review 由非作者完成，`verdict=pass`；否则已 `failed` + findings 并修复重审。
- [ ] `VERIFIED` 五条件已核对（§5.5），未把 `IMPLEMENTED`/`BUILD_PASSED`/`HARDWARE_TESTED` 写成 `VERIFIED`。
- [ ] 无越界修改；无他人未提交改动被覆盖；无密钥/大文件入库。
- [ ] 阻塞/违规已按 §8、§9 上报并留痕。

---

## 12. 变更记录

| 日期 | 版本 | 变更 | 批准 |
| --- | --- | --- | --- |
| 2026-11-24 | v1.0 (RC1) | 初版：字段映射、五道门、现有 32 任务替代门、BLOCKED 映射、上报路径、能力声明 | Lead 已验收；t34 待审计 |
| 2026-11-24 | v1.0 | Lead 验收 t33，状态改为 ACTIVE；t34 仍为最终独立审计 | Lead |

维护规则：本文件属治理文档，修改需 Lead 批准；涉及任务板/团队配置的变更仍须用户批准；变更必须保留历史并记录批准人。

---

## 附录 A：本规范（t33）的执行记录

> 用于演示“门禁记录长什么样”，也是 t33 自身的 Preflight/Verification 留痕。Review 由 t34/Lead 独立完成，作者不给自己评 pass 之外的实现结论。

### A.1 Preflight

```text
Preflight: task=t33 attempt=9eb5d768-b565-4ec9-8e8c-536b26ef78cf owner=pc_agent
- scope: writeScopes=["docs/governance/**"]; outOfScope=业务域/AI_Agent_Constitution.md/AGENTS.md
- board: assignee=pc_agent; deps=[] completed=yes; duplicates=none（t33 为唯一 requirements 任务）
- writes: overlap=none（t34 inScope=docs/governance/reviews/**，pending 未认领）; git status=他人路径为 staged 重命名 PDF/XLSX 与未跟踪业务目录，均不在本任务范围
- existing work: CONSTITUTION_ENFORCEMENT.md、CONSTITUTION_REVIEW_CHECKLIST.md、CHANGE_PROPOSAL.md（A1–A6 已批准执行）、AGENTS.md、DECISIONS D-001~D-005（D-001 采用宪法、D-002 K230、D-003 状态口径、D-004 引脚表维护与审批、D-005 T02/T05 验收口径）
- reuse/rewrite: reuse=上述治理文档与任务板 Schema；不重写
- assumptions: UNVERIFIED: review 任务的 reviewedTaskId 字段在本板无实例（§10 第 4 条）
- timebox: 45 min（Lead m00202 指定）; start=2026-11-24 12:01:07; checkpoint=Lead 验收前
- result: GO
```

### A.2 Verification（实跑记录）

```powershell
Test-Path docs\governance\CONSTITUTION_GATE.md
Select-String -Path docs\governance\CONSTITUTION_GATE.md -Pattern 'Preflight','Review','Verification','BLOCKED','writeScopes'
git diff --check
```

实跑结果（2026-11-24 12:04:30 +08:00，pwsh；含 Lead 反馈修正后的复跑）：

| 命令 | 退出码 | 关键输出 |
| --- | --- | --- |
| `Test-Path docs\governance\CONSTITUTION_GATE.md` | 0 | `True` |
| `Select-String -Path ... -Pattern 'Preflight','Review','Verification','BLOCKED','writeScopes'` | 0 | `matches=98` |
| `git diff --check` | 0 | 无输出（无空白错误） |
| `git status --short -- docs/governance/CONSTITUTION_GATE.md` | 0 | `?? docs/governance/CONSTITUTION_GATE.md`（未提交，按 Lead 要求等待验收） |

文件属性：30,606 B / 331 行 / UTF-8 无 BOM。SHA-256 为自引用敏感值（本段文本会改变自身哈希），因此以任务提交时记录的哈希为准；复跑快照（本段补记前）为 `CB4718E22A750C459F05D9C6FD83C2F97887D9D53A98AC997C0409C0D4C86D13`。

### A.3 Review

- 评审人：t34（hardware_agent，独立审计）或 Lead 指定非作者；作者（pc_agent）不给出本规范的实现级 `pass`。
- Lead 验收：2026-11-24，t33 文档通过存在性/结构/字段映射/证据检查；验收不等于 t34 审计，t34 仍须独立复核。
- 本任务为 `requirements`，作者提交的 `verdict=pass` 仅表示“规范完整性自评”，不替代对实现的独立 Review（§4.6）。

### 状态

- 当前：`IMPLEMENTED`（未 commit，等待 Lead 验收与 t34 审计）；满足 §5.5 后方可标 `VERIFIED`。