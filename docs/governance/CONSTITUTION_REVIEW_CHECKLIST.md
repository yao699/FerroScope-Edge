# 宪法合规检查清单（任务级）

> 每个任务复制本清单到任务输出/报告，并填写结果。未填写的任务不得标记 `VERIFIED`。
>
> 依据：`AI_Agent_Constitution.md`、`AGENTS.md`、`docs/governance/CONSTITUTION_ENFORCEMENT.md`。

## A. Preflight（开工前）

- [ ] 任务 id、负责人、目标、输入、输出、文件范围、依赖、验收标准已确认。
- [ ] `agent_teams_status` 已检查：任务未被他人认领，无重复任务。
- [ ] 所有前置依赖已 `completed`；没有依赖未完成就开工。
- [ ] `writeScopes` 与其他进行中任务无重叠；`git status` 无他人未提交改动。
- [ ] 已读 `AGENT_REPORTS.md`、`docs/DECISIONS.md`、相关域报告。
- [ ] 已用 `grep`/`glob`/`git log` 查找已有实现/研究。
- [ ] 复用/重写判断已记录；若重写，已说明现有方案问题、不能复用原因、收益、成本，并获 Lead 同意。
- [ ] 已识别未验证假设并标 `UNVERIFIED`。
- [ ] 已写 `Preflight:` 段；结论为 `GO`，或已上报 `NO-GO`。

## B. 实现/研究（执行中）

- [ ] 只在授权文件范围内修改；跨域修改有 Lead 批准记录。
- [ ] 未覆盖他人成果，未擅自重构，未改公共接口/目录/技术栈。
- [ ] 硬件接口依据官方资料；未编造 GPIO/外设/API/模型能力。
- [ ] 新方案先做最小可行性验证，未在底层未验证时大规模开发上层。
- [ ] 失败记录现象、命令、日志、根因假设、下一步。
- [ ] 同根因连续 2 次失败已暂停分析；连续 3 次已标 `BLOCKED:` 并上报。

## C. 交付前 Review / Verification

- [ ] 作者未自审通过；Review 由非作者完成。
- [ ] Review 覆盖：需求符合性、架构/接口、重复造轮子、未验证假设、跨模块影响、测试证据、规范。
- [ ] Verification 有实际命令、退出码、关键输出、产物路径/哈希、环境、时间。
- [ ] 实机测试记录设备、接线、供电、重复次数；未实测项标 `UNVERIFIED`。
- [ ] Review 结论为 `pass`；`needs_revision`/`reject` 已带 findings 并回到修复。
- [ ] 下游任务仍为 pending，未被提前解锁。
- [ ] 任务报告写 `Verification:` 与 `Review:` 段。
- [ ] 只有 Review pass + Verification 齐全，才标 `VERIFIED`。

## D. 收尾

- [ ] 变更文件清单与 `writeScopes` 一致。
- [ ] 关键决策已写入 `docs/DECISIONS.md`（如适用）。
- [ ] 交付物路径、哈希、运行命令已记录。
- [ ] 未把密钥/Token/密码写入仓库。
- [ ] 已向 Lead 报告完成/阻塞/失败；未虚报。

## 任务输出模板

```text
Preflight:
- task:
- owner:
- deps:
- writeScopes:
- duplicate check:
- existing work:
- reuse/rewrite decision:
- assumptions (UNVERIFIED):
- result: GO / NO-GO

Implementation:
- changed:
- commands:
- issues:

Verification:
- command:
- exit code:
- output/evidence:
- artifact/hash:
- environment:
- hardware (if any):

Review:
- reviewer:
- verdict: pass / needs_revision / reject
- findings:

Status:
- PLANNED / IN_PROGRESS / IMPLEMENTED / BUILD_PASSED / HARDWARE_TESTED / VERIFIED / BLOCKED / FAILED
```