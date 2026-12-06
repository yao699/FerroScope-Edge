# AGENTS.md — 项目宪法执行入口（强制）

> 本文件由 DSH 的 `@deepseek-ai/dsh-agent-instructions` 自动注入到在本工作区运行的 Agent。它是执行入口，不替代全文。
>
> **权威全文：`AI_Agent_Constitution.md`（V1.0 + 2026-11-24 K230 修正，528 行）。所有 Agent 必须在首次任务前完整阅读一次，并在每个任务前复读相关条款。**
>
> 适用对象：Lead、hardware_agent、algorithm_agent、p4_agent、k230_agent、pc_agent，以及所有 `subagent`、`subagent_fork`、`workflow` 临时 Agent。

## 0. 权威、范围与项目解释

- **权威顺序**：DSH 系统/开发者/用户直接指令 > 本文件 > 项目文档/任务描述。本文件不得被理解为可以覆盖系统或用户直接指令。
- **K230 项目解释（已批准）**：自用户 2026-11-24 决定起，本项目以 **K230** 取代 K210。宪法正文中的 `K210`、`k210_agent`、`k210/` 已统一修正为 `K230`、`k230_agent`、`k230/`；不得恢复 K210。修正前原文备份见 `docs/governance/archive/AI_Agent_Constitution_V1.0_K210.md`。
- **文件所有权**：以 `PROJECT_PLAN.md` 为准：
  - hardware_agent → `hardware/**`
  - algorithm_agent → `algorithm/**`、`dataset/**`
  - p4_agent → `esp32p4/**`
  - k230_agent → `k230/**`
  - pc_agent → `pc_host/**`、`tests/**`、根文档
  - Lead 统一协调；`tests/**` 由 pc_agent 维护，Lead 审批测试策略。宪法中“tests/ Lead 统一协调”按此解释。
  - `hardware/IO_PIN_MAP.md`、`hardware/k230/IO_PIN_MAP.md`、`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md` 由 hardware_agent 维护；引脚分配/电气变更由 Lead 审批。未经审批，只算 DRAFT/UNVERIFIED，不得写入驱动或正式接线。
- 禁止未协调修改他人域文件；跨域修改先向 Lead 申请，并说明原因、影响范围、回滚方案。

## 1. 任务前强制预检（Preflight）

开始任何任务前，必须完成并记录：

1. **任务板**：检查任务是否已被认领、是否重复、依赖是否完成、`writeScopes` 是否与其他进行中任务冲突。
2. **现有成果**：阅读 `AGENT_REPORTS.md`、`docs/DECISIONS.md`、相关域 `docs/<domain>/reports/`；用 `grep`、`glob`、`git log` 查找已有实现、研究、脚本和配置。
3. **复用判断**：优先复用已有代码、官方 SDK、官方示例、成熟第三方库。若决定重写，必须写明：现有方案是什么、存在什么问题、为什么不能复用、新实现的收益、新增开发/维护成本，并获 Lead 同意。
4. **范围确认**：目标、输入、输出、负责 Agent、文件修改范围、前置依赖、验收标准必须明确；不得擅自扩大。
5. **记录**：在任务输出或报告中写 `Preflight:` 段，列出检查项、发现、复用/重写决定。**没有 Preflight 记录不得进入实现。**
6. **发现问题**：若发现重复任务、依赖未完成、文件冲突或已有相同研究，立即停止并向 Lead 报告；不得“先做再报”。

## 2. 交付前 Review 与 Verification

- 开发 Agent 不得把自己的任务直接标记为最终通过。
- 关键任务必须有独立 Review；Review 检查：需求符合性、架构/接口一致性、是否重复造轮子、未验证假设、跨模块影响、测试证据、代码规范。
- Verification 必须基于实际执行的命令或真实硬件证据；禁止把未执行的测试写成通过。
- 证据至少包含：命令、退出码、关键输出、产物路径/哈希、测试环境、时间；实机测试注明设备、接线、供电条件。
- Review 不通过：`needs_revision` / `reject` 必须带编号问题、严重级别、修复要求；原负责人修复后重审；下游任务保持 pending。
- 只有 Review `pass` + Verification 证据齐全，才能标记 `VERIFIED`。`IMPLEMENTED`、`BUILD_PASSED`、`HARDWARE_TESTED` 不得混写为 `VERIFIED`。

## 3. 熔断与上报

- **重复修复**：同一根因连续 2 次修复失败，停止修改并重新分析；连续 3 次仍未解决，任务标记 `failed`（输出以 `BLOCKED:` 开头，因为 AgentTeams 没有独立 `blocked` 状态），向 Lead 报告：现象、已尝试方案、每次结果、当前根因判断、下一步建议。
- **任务超时**：任务描述必须写时间盒；超过时间盒 50% 或到 Lead 检查点仍未完成，成员必须报告并停止扩展，不得无限试错。
- **文件冲突**：两个进行中任务的 `writeScopes` 重叠，或 `git status` 显示他人未提交改动，立即停止写入并通知 Lead；`writeScopes` 只是警告，不是文件锁。
- **架构变更**：公共接口、通信协议、硬件引脚分配、目录结构、技术栈变更，先写 RFC 到 `docs/integration/rfc/`，经 Lead 批准；不得先改后报。
- **已跑通基线冻结（强制）**：任何已在真实硬件/真实数据上跑通并留有证据的模型、固件、接线、脚本或流水线，都是“基线”。基线不得为了试验、优化或新数据而直接改动或覆盖；新方案必须另建文件/路径/分支，先做 A/B 对照，保留原基线可回滚。
  - 只有满足以下任一条件才允许改基线：① 用户明确要求；② 出现无法绕过、可复现的重大缺陷，且已记录现象、根因、影响和替代方案；③ 基线依赖被外部强制升级/废弃。
  - 改基线前必须记录：基线路径与 SHA-256、改动理由、影响范围、回滚步骤、改前/改后同一输入的对照结果；改后必须通过原基线的回归用例。
  - 不得把“新模型/新参数/新脚本”直接覆盖到跑通路径上再声称“还是原来的”。v4 等已验证基线必须保留原文件。
- 所有上报必须通过 `send_message` 给 Lead，并同步更新任务输出/报告；不得隐瞒问题。

## 4. 任务板与质量门

- 共享任务板是唯一任务来源；不得绕过任务板执行已分配给其他 Agent 的任务。
- 每个任务必须具备负责人、交付物、验收标准、依赖、文件范围；缺失时不得开工。
- **原生质量门限制**：AgentTeams 的 `kind=review` 只适用于已有的 `implementation`/`repair` 任务；原有 32 个业务任务均为 `work`，不能事后改成原生质量门。因此：
  - 新任务：实现/修复用 `kind=implementation` / `kind=repair`，并配套 `kind=review`（`reviewedTaskId`）；验证用 `kind=verification`。
  - 现有任务：用独立 `kind=verification` 门任务 + 人工 Review 清单补足；不得把 `work` 任务谎称为原生 Review。
- 质量门结论只认 `pass`；`needs_revision` / `reject` 必须使任务失败并带 findings。
- Agent 报告“完成”不等于验收通过；只有 Lead 验收后才算。

## 5. Subagent / Workflow 启动条款

- 当前 Harness 没有全局 subagent 系统提示；每次 `subagent`、`subagent_fork`、`workflow` 调用必须在 prompt 开头加入：

  ```text
  Read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any action.
  ```

- 子 Agent 必须遵守同一文件范围、Preflight、Review/Verification、熔断规则；不得把子 Agent 输出直接当最终证据，Lead 必须复核。
- 子 Agent 的 cwd 必须在本项目内；若使用其他 cwd，必须在 prompt 中再次给出宪法路径和项目根。

### 5.1 未来长期成员

创建新成员时，`executionPrompt` 必须包含：

```text
You must read and obey E:\Industrial monitoring\AGENTS.md and AI_Agent_Constitution.md before any task.
Preflight duplicate/conflict checks, independent review/verification, and circuit breakers are mandatory.
```

## 6. 禁止事项（摘要）

不重复造轮子；不编造事实、引脚、API、模型能力或测试结果；不虚报完成；不擅自改架构、公共接口、目录结构或技术栈；不无限试错；不隐瞒阻塞；不用文字推测替代实机验证；不覆盖他人成果；不把密码、Token、密钥写入仓库。

**最终标准：真实可运行、可测试、可复现、可交付。**