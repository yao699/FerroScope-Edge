# 项目决策记录（DECISIONS）

> 本文件记录影响范围较大、需要跨 Agent 复用的关键决策。新决策追加，不删除历史；被取代时标注“已被 D-xxx 取代”。
>
> 维护：Lead；执行：所有 Agent。

## D-001 采用《AI Agent 开发宪法》V1.0

- **日期**：2026-11-24
- **状态**：已采用并执行（A1–A6 于 2026-11-24 获用户全部批准）
- **决策**：
  1. 以 `AI_Agent_Constitution.md`（V1.0 + 2026-11-24 K230 修正，528 行）为项目最高开发治理文件；
  2. 新增根 `AGENTS.md` 作为 DSH 自动注入的执行入口，要求所有 Agent 首次任务前完整阅读宪法；
  3. 新增 `docs/governance/CONSTITUTION_ENFORCEMENT.md` 作为能力矩阵与执行程序；
  4. 宪法合规纳入任务板质量门控：已新增 t33（requirements）与 t34（verification），t32 依赖已改为 t31,t34。
- **依据**：用户 m00295 的直接要求；DSH `@deepseek-ai/dsh-agent-instructions` 实际支持 `AGENTS.md` 自动注入；AgentTeams 实际任务/成员 Schema。
- **影响**：
  - 所有 Lead/长期 Agent/临时 Subagent 必须执行 Preflight、独立 Review/Verification、熔断与上报；
  - 原有 32 个 `work` 业务任务不能事后改成原生 `kind=review`，用独立 verification 门 + 人工 Review 清单补足；
  - 不改变现有项目目录、业务代码、硬件接线或团队任务状态。
- **备选方案**：
  - 只把宪法放在根目录、不建 `AGENTS.md`：否决，因为 DSH 不会自动加载任意文件名，Agent 不会自动看到。
  - 重建团队并给每个成员写 `executionPrompt`：否决，因为会打断 t3/t4 进行中的工作，且运行中不能改成员。
  - 修改用户全局 `~/.dsh/AGENTS.md`：否决，因为超出项目范围且影响其他项目。
- **回滚**：删除 `AGENTS.md` 与 `docs/governance/` 新增文件；恢复 `docs/DECISIONS.md` 到新增前状态；不涉及业务代码或团队任务回滚。
- **证据**：
  - `AI_Agent_Constitution.md` SHA-256 记录在 `docs/governance/CONSTITUTION_ENFORCEMENT.md` 验收段；
  - `AGENTS.md` 已被 DSH 注入到当前会话（系统 workspace instructions 出现其全文）。

## D-002 本项目以 K230 取代 K210

- **日期**：2026-11-24
- **状态**：已生效；宪法正文已修正，原文备份保留
- **决策**：自用户 m00028 起，项目平台由 K210 改为 K230；团队使用 `k230_agent`，代码/文档目录使用 `k230/`，工具链为 CanMV K230 / Kendryte K230 SDK，模型转换使用 NNCase/kmodel。
- **依据**：用户 m00028 明确“不是K210而是K230”；当前团队、任务和目录已按 K230 重建。
- **影响**：
  - 宪法正文中的 K210 字样按 K230 解释执行；
  - 任何 K210 引脚、工具链、模型格式不得套用到 K230；
  - `k210_agent` 旧称不再使用。
- **备选方案**：保留 K210 并行做对比——否决，用户已明确改为 K230，20 天周期不支持双平台再加一块 K210。
- **回滚**：若用户恢复 K210，需重新批准平台变更并重建任务/目录；不得静默切回。
- **证据**：`AGENTS.md` 第 0 节；`PROJECT_PLAN.md` 的 K230 任务表；团队 `k230_agent`。

## D-003 质量门与状态口径

- **日期**：2026-11-24
- **状态**：生效
- **决策**：
  - 状态严格区分 `PLANNED / IN_PROGRESS / IMPLEMENTED / BUILD_PASSED / HARDWARE_TESTED / VERIFIED / BLOCKED / FAILED`；
  - `VERIFIED` 必须同时有独立 Review `pass` 和 Verification 证据；
  - AgentTeams 无 `blocked` 状态，阻塞任务用 `failed` + 输出前缀 `BLOCKED:` 表达；
  - 现有 `work` 任务不伪装成原生 Review 门；新增任务使用 `implementation`/`repair` + `review`，验证使用 `verification`。
- **依据**：宪法第 3、11、18、19、20 条；AgentTeams 实际 Schema。
- **影响**：任务报告必须带证据；Review 不通过时下游保持 pending。
- **回滚**：不适用；该口径为项目质量基线。

## D-004 引脚表维护与审批

- **日期**：2026-11-24
- **状态**：生效
- **决策**：
  - `hardware/IO_PIN_MAP.md`、`hardware/k230/IO_PIN_MAP.md`、`hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md` 由 hardware_agent 维护；
  - 引脚分配、电气电平、复用、正式接线变更由 Lead 审批；
  - 未经审批，表内候选只算 DRAFT/UNVERIFIED，不得写入驱动或正式接线；
  - 宪法第 26 条“Lead 维护硬件引脚表”解释为 Lead 最终审批，日常维护归 hardware_agent。
- **依据**：宪法第 9、23、26 条；`PROJECT_PLAN.md` 文件所有权；T02 实践。
- **影响**：解决“hardware_agent 拥有 hardware/**”与“Lead 维护引脚表”的表面冲突；不改变 T02 现有文档。
- **回滚**：若用户要求 Lead 直接维护，可改为 Lead 编辑、hardware_agent 仅提供资料。

## D-005 历史任务（T02/T05）的验收口径

- **日期**：2026-11-24
- **状态**：生效
- **决策**：
  - T02、T05 完成于宪法激活前，均为 `work`，不能事后改原生 `kind=review`；
  - 任务状态保持 `completed`，但项目口径为“交付完成、待独立验收”，不得自称 `VERIFIED`；
  - T02：资料级有条件通过，实物核验为 0；`2026-11-24_K230_WTDK_IO_review.md` 是作者自查，需独立复核；
  - T05：环境/工具链交付已验收，但缺 `Preflight:` 段，需补 append-only 证据说明；
  - 二者由 t34 最终宪法审计抽查；不为此重建历史任务。
- **依据**：宪法第 3、19、20 条；AgentTeams 质量 kind 限制。
- **影响**：避免把“completed”误读为“VERIFIED”；后续任务必须写 Preflight 和时间盒。
- **回滚**：若用户要求对 T02/T05 单独开 verification 任务，再按新任务批准流程处理。