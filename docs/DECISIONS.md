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

## D-006 项目视觉源收敛为 K230，P4/C5 仅保留通信

- **日期**：2026-11-27
- **状态**：生效
- **决策**：
  1. 项目只使用 **K230 板载 OV5647（CSI2）** 作为视觉源；不再使用 P4 摄像头、USB 摄像头或其他摄像头。
  2. ESP32-P4/C5 保留，但角色改为**通信/上传桥**：接收或转发 K230 检测 JSON，完成 UART/MQTT 链路；不做摄像头采集、不做视觉推理。
  3. 性能只报 **K230 端侧指标**（时延、FPS、内存、温度、功耗）；取消原“双平台视觉性能对比”。
  4. K230 LCD 不作为当前交付主链路；LCD 未接时相关项保持 UNVERIFIED，不阻塞项目落地；后续有需求再单独加。
  5. 任务板调整：
     - 取消 `t6`（P4 摄像头采集）、`t10`（P4 模型转换）、`t12`（P4 实机推理）、`t15`（P4 检测协议适配）；
     - `t7` 只依赖 `t5,t4`，不再等 P4 摄像头；
     - `t14` 只依赖 `t13`；`t17` 只依赖 `t16`；`t18` 只依赖 `t16,t17`；
     - `t19` 改为 P4/C5 通信桥，依赖 `t3,t14,t16`；
     - `t13` 去掉 LCD 验收；`t20` 改为 K230 单平台上位机评测；
     - `t21` 改为 K230 单平台性能分析，`t22` 改为该报告评审；
     - `t23` 纳入 P4/C5 通信稳定性；`t24` 改为 P4/C5 通信问题修复。
- **依据**：用户 m02850 明确“整个项目只需要用 K230 作为视觉，不使用其他的摄像头”；m02853 的选择：P4/C5 保留通信/上传、只报 K230 指标、LCD 未选且要求先落地。
- **影响**：
  - P4 摄像头 bring-up 的构建/烧录/日志保留为历史资料，不进入主链路；
  - T04 已按 camera PASS、LCD UNVERIFIED 收口；
  - 取消的任务不删除历史输出；后续若恢复 P4 视觉，需重新批准并重排任务；
  - 项目文档中的“双平台视觉对比”表述需在后续文档任务中改为“K230 单平台视觉 + P4/C5 通信”。
- **回滚**：若用户恢复 P4 视觉，需新建/重开 P4 摄像头、转换、推理任务并重新评审依赖；不得静默恢复 t6/t10/t12/t15。
- **证据**：任务板 34 任务、56 依赖；`t6/t10/t12/t15` 已 cancelled；`t7` 依赖 `t5,t4`；`t13` 依赖 `t11,t4`。

## D-007 增加光电传感器触发采集

- **日期**：2026-11-27
- **状态**：生效，待硬件选型与实机验证
- **决策**：
  1. 工业监测不能持续拍照；增加光电传感器检测“产品进入检测区”，只在触发时采集一张。
  2. 触发链路：光电传感器 → 隔离/电平转换 → K230 GPIO 输入 → 防抖 → 单次采集 → 推理/上传。
  3. K230 侧候选 GPIO 仍为 `GPIO52/JP1-29`（DRAFT）；必须核对 Bank/复用、3.3V 电平、SDK PinMux 与 I2C3/UART3 冲突。12/24V 传感器必须光耦隔离，禁止直接进 K230。
  4. 新增任务：`t35` 硬件选型/接线/IO 评审（hardware_agent）；`t36` K230 触发采集与防抖（k230_agent，implementation）；`t37` 实机触发验证（hardware_agent，verification）。
  5. `t13` 增加 `t36` 依赖；`t16` JSON 增加 `trigger_id/trigger_timestamp/capture_latency_ms`；`t18` 增加触发延迟指标；`t23` 增加漏触发/误触发/连续产品测试。
  6. 最终数据集必须使用“触发一次、采集一张”的图片；t7 进行中可先做结构/标注/公开数据，但不得把连续帧当最终数据集，最终冻结等 t36。
- **依据**：用户 m02903 明确要求光电传感器监测产品进入后才采集。
- **影响**：
  - 触发硬件与 GPIO 方案未确认前，不得写驱动或正式接线；
  - 摄像头连续采集只作为调试，不作为最终数据；
  - 若传感器型号/输出未知，t35 先出候选与隔离方案，实物项标 UNVERIFIED。
- **回滚**：若取消触发采集，删除 `t35–t37` 并将 `t13` 依赖恢复为 `t11,t4`、`t16/t18/t23` 描述回退；不影响已有图像数据。
- **证据**：任务板 37 任务、61 依赖；`t35` 依赖 `t2`，`t36` 依赖 `t35,t4`，`t37` 依赖 `t36`。

## D-008 数据集 v0 去重与统一负样本

- **日期**：2026-11-30
- **状态**：生效，T07 重开中
- **决策**：
  1. `k230/datasets/raw` 的 80 张 640×480 PNG 全部保留，不删除原始目录。
  2. 以 SHA-256 为唯一标识：80 张只有 68 个唯一值；`stain_good/` 10 张与 `crack_good/` 字节相同，不能作为 stain 负样本；`stain/stain_009.png`、`stain_010.png` 分别是 `stain_001.png`、`stain_002.png` 的重复。
  3. 建立统一负样本 `k230/datasets/raw/good/`：从 `scratch_good/`、`dent_good/`、`crack_good/` 各取 10 张唯一图，命名 `good_scratch_001..010.png`、`good_dent_001..010.png`、`good_crack_001..010.png`；`sources.csv` 记录来源与 SHA-256。
  4. T07 的 manifest 必须按唯一 hash 分组划分，禁止跨 split 泄漏；`stain_good` 不作为 stain 负样本，`stain` 实际只有 8 张唯一图，需补 2 张。
  5. `scratch_004` 划痕极不明显，标记 `uncertain`，不得直接当 scratch 正样本；`scratch_good_006/009/010` 红点需确认是否为固定干扰。
  6. dent/crack/stain 的视觉复核未完成，不能宣称数据集合格，也不能据此训练最终模型。
- **依据**：`k230/datasets/raw/_review/dataset_validation_v0.json`；80 条记录、68 unique、12 dup；4 张接触表。
- **影响**：
  - T07 只做 manifest/去重/划分/标注队列/数据卡，不训练、不导出模型；
  - T08 必须等 T07 完成且人工框/验收通过；
  - T11 的 K230 转换预研（T45）可用 T05 的 YOLO11n ONNX，但不得替代 T11。
- **回滚**：保留原目录与 `good/sources.csv`；若统一负样本不适用，删除 `good/` 即可，原始 80 张不受影响。
- **证据**：`dataset_validation_v0.json`；`good/sources.csv`；T07 evidence note（2026-11-30）。

## D-009 T07 v1 intake 接受、T08 暂停与数据冻结门

- **日期**：2026-11-30
- **状态**：生效
- **决策**：
  1. 接受 T07 本轮 **数据 intake** 交付为 completed：`dataset/manifests/k230_80_v1.csv` 68 行、68 unique、train 47/val 14/test 7、`annotation_queue.csv` 68 行、LabelImg 模板、`DATA_CARD.md` DRAFT、38 tests passed。
  2. 该完成**不等于可训练**：64 unlabelled + 4 uncertain、0 boxes、stain 仅 8 张、无 `trigger=true`、无 sample ID；`DATA_CARD` 仍为 `DRAFT — NOT FOR TRAINING`。
  3. 暂停 T08：不得在 0 框数据集上训练/导出；T08 已标记 `failed / BLOCKED: dataset not trainable`，保留后续重开。
  4. 新增 T47 数据冻结门：只有人工标注完成（`annotate_yolo.py --check` exit 0）、stain 补 2、`trigger=true` 或 Lead 例外、sample/批次分组后才可 PASS；T47 当前 BLOCKED。
  5. 不删除原始 80 张与 `good/`；不生成 `dataset.yaml`/`stats.json` 假数据；不伪造标签。
- **影响**：T08/T11/T13 继续阻塞；T45（NNCase 预研）可用 T05 ONNX 独立推进；T46（P4/C5 传输预研）独立推进。
- **回滚**：T47 PASS 后重开 T08；若数据集方案改变，按 D-008 回滚 manifest/good，原图不受影响。
- **证据**：`dataset/manifests/k230_80_v1.csv`、`dataset/splits/split_manifest.json`、`dataset/DATA_CARD.md`、`docs/algorithm/reports/2026-11-30_T07_dataset_v1_intake.md`。

## D-010 死循环熔断与重新审视规则

- **日期**：2026-11-30
- **状态**：生效
- **触发条件**（满足任一即停手，不得继续重复同一操作）：
  1. 同一命令/同一错误连续出现 2 次，仍无新信息；
  2. 同一症状排查 3 轮仍无新证据；
  3. 连续 15 分钟没有产生新的日志、文件、错误码或可验证结论；
  4. 反复轮询 COM/USB/进程状态，但设备状态没有变化；
  5. 任务超过时间盒 50% 仍未接近验收。
- **强制动作**：
  1. 停止重复调用/重复脚本；保留现有日志和证据，不删除失败记录；
  2. 输出 `LOOP_BREAK:` 段，至少写清：目标、已尝试方案、每次结果、当前证据、最强假设、仍缺什么；
  3. 必须改变一个变量后再试：换方法/换工具/换输入/缩小范围/换假设；不得原样重试；
  4. 若无法在现有条件下推进，标记 `BLOCKED`（AgentTeams 用 `failed` + 输出前缀 `BLOCKED:`），向 Lead 报告并等待用户/硬件；
  5. 不允许用“再试一次”代替分析，不允许伪造成功，不允许无限轮询。
- **依据**：用户 m04191 明确要求；与宪法第 11–13 条、`AGENTS.md` §3 一致。
- **当前应用**：T07 等人工标注、T37/T42/T47 等光电传感器、T46 等 C5 模块，均为 BLOCKED，不重复轮询；T45 已收口。

## D-011 T48 板端 float32 kmodel 非实时，T13 必须走量化/KPU 路径

- **日期**：2026-11-30
- **状态**：生效
- **事实**：
  - T48 在真实 K230（01Studio K230-LP4 V3.0 / COM16 / CanMV v1.8-85）加载 T45 kmodel：10,477,584 B，load 550.208 ms。
  - 同一进程连续 3 次 `[1,3,320,320]` float32 推理：68,640.12 / 68,647.97 / 68,651.87 ms；无预热下降；输出 `[1,84,2100]`，三次 SHA 相同，host ORT 数值对齐。
  - 结论：float32 kmodel 在 K230 上走的是 CPU/非实时路径，68.64 s 不是 KPU 性能，也不是可接受的端侧延迟。
- **决策**：
  1. T45/T48 只证明“能加载/能算/数值对齐”，**不证明实时性、不证明精度**。
  2. T11 必须产出 **uint8 量化 kmodel**（带校准集与量化参数），T13 必须在真实 K230 上测 KPU 路径的加载、单帧推理、预处理/后处理时延；不得拿 T45/T48 的 float32 结果做性能结论。
  3. T13 验收必须包含：量化模型、KPU 运行证据、单帧时延、预处理/后处理、无 NMS 假通过；若量化掉点不可接受，再评估混合量化/算子替换，不得直接退回 float32 当实时方案。
  4. 量化校准图必须来自训练集/触发采集集，不能用测试集或伪造图；校准/评估分离。
- **影响**：T11/T13 方案改为“量化优先”；T45 kmodel 仅作工具链证据；T18 性能基线以量化模型为准。
- **证据**：`k230/model_convert/logs/board_runtime_warmup.log`、`board_smoke_result_warmup.json`、`docs/k230/reports/2026-11-30_T48_board_kmodel_smoke.md`。

## D-012 T51 uint8 PTQ 速度探测：量化路径可行，但精度未评估

- **日期**：2026-11-30
- **状态**：生效（仅预研，不替代 T11/T13）
- **事实**：
  - T51 用 NNCase 2.11.0 PTQ 将 T45-equivalent ONNX 转为 uint8/uint8 kmodel：3,073,312 B，SHA-256 `bf842149a4c8442a80aead071d009a7f637ad28bf62a845e040084b328d34fa5`；校准为 32 张固定种子合成噪声，非真实图像。
  - 真实 K230 / COM16 / CanMV v1.8-85：load 771–773 ms；3 次 `[1,3,320,320]` uint8 推理 20.943–21.320 ms；输出 `[1,84,2100]` float32，三次 SHA 相同。
  - 与 T48 float32 68,640.86 ms 相比约 3,258×；速度量级表明走量化/KPU 路径，但无 profiler 计数器直接证明 KPU 占用率。
- **决策**：
  1. 接受 T51 为“量化路径可行性/速度探测”证据，不写成 T11/T13 通过，不写成检测精度或端到端 FPS。
  2. T11 必须用训练后 ONNX + 真实训练集校准图重做 PTQ；T13 必须测 摄像头→AI2D→KPU→后处理/NMS 的端到端时延与精度。
  3. 不得把 21 ms 单帧前向换算成 47 FPS 端到端；不得用合成校准模型做任何精度结论。
  4. 正式量化建议 100–300 张真实图、按类别分层、导出量化方案并审查 Resize/Split/Softmax 等敏感层。
- **影响**：项目实时性风险显著下降；下一步应优先完成数据标注/T47，训练后进入 T11 真量化。
- **证据**：`docs/k230/reports/2026-11-30_T51_uint8_kpu_probe.md`、`k230/model_convert/logs/{nncase_quantize.json,quantize_stdout.log,board_quant_smoke.log,board_quant_result.json}`、`k230/model_convert/artifacts/yolo11n_320_t05_uint8.kmodel`。

## D-013 数据集 v1 baseline 例外：仅用于首版训练，不作为最终冻结

- **日期**：2026-12-01
- **状态**：生效，范围受限
- **事实**：
  - 用户完成 38 张缺陷图标注；`validate_labels.py` 结果 `images=68 labels=68 boxes=38 errors=0 warnings=30`，PASS。
  - 分类框：scratch 10 / dent 10 / crack 10 / stain 8；good 30 张空标签。
  - 原 LabelImg 写入 class_id 15/16/17/18，已机械重映射为 2/1/0/3（crack/dent/scratch/stain），原标签备份在 `dataset/raw/k230_ov5647/v1_20261130/_review/labels_before_remap_20261201_150447/`。
  - 仍缺：2 张唯一 stain（目标 10，实有 8）；全部图片 `trigger=false`（无光电传感器）；无 sample/批次分组；4 张 uncertain 未单独复核（`scratch_004` 已被用户标为 scratch；`good_scratch_006/009/010` 保持 good 空标签）。
- **决策**：
  1. 允许用该 68 张 v1 数据集训练 **首版 baseline**，用于验证训练/量化/部署链路，不作为最终数据集冻结，也不作为最终精度结论。
  2. T47 的最终冻结仍要求：stain 补到 10 张、trigger=true 或再次明确例外、uncertain 复核、sample/批次分组；在满足前，`dataset/DATA_CARD.md` 保持 DRAFT。
  3. baseline 必须保留 test split 47/14/7，不跨 split 泄漏；训练报告必须标注“8 张 stain、非触发、单批次、可能过拟合”。
  4. 不允许把 baseline 指标写成最终验收指标；最终对比需用补样/触发采集后的数据重训。
  5. 类别不平衡（stain 8 vs 其他 10）可用增强/过采样缓解，但不得复制图片跨 split。
- **影响**：T08 可从 `failed` 重开为 baseline 训练；T11 量化可用该模型做工具链验证，但 T13 最终验收仍需真实触发数据和补样。
- **回滚**：若用户补 2 张 stain 或接入光电传感器，重新生成 manifest/冻结门并重训；旧 baseline 保留为历史。
- **证据**：`dataset/raw/k230_ov5647/v1_20261130/_review/labels_after_annotation.json`、`labels_after_annotation.md`、`dataset/manifests/k230_80_v1.csv`。

## D-014 采集基线定为 800×480 RGB565；高分辨率仅灰度可用；曝光需下调

> 本决策已按 T39 attempt 3 的实测结果修正。attempt 2 曾记录“720p/1080p 复位板子”，attempt 3 证明复位只发生在 **RGB565 彩色高分辨率**路径，灰度模式三档分辨率均可稳定出帧。

- **日期**：2026-12-01（修正：同日 attempt 3）
- **状态**：生效
- **事实**（T39 attempt 3，真实 01Studio K230-LP4 V3.0 / COM16 / CanMV v1.8-85，各 30 帧真实板端数据）：
  - **800×480 RGB565**：29.175 FPS，JPEG 36,314 B，SHA-256 `c900843a…e8189f`。
  - **1280×720 grayscale**：29.204 FPS，JPEG 35,066 B，SHA-256 `465e367c…c542a5`。
  - **1920×1080 grayscale**：29.234 FPS，JPEG 64,134 B，SHA-256 `4f5cc9a7…43fde9`。
  - 三档曝光均 `30,004.83 µs`；frame p50 33 ms / p95 34 ms；`mem_free` 约 3.97 MB；gain `UNVERIFIED`（固件不支持 `get_gain_db()`）。
  - **限制**：RGB565 在 720p/1080p 下于 `image.copy()`/`compress()` 时板端 USB 复位；高分辨率只能用 grayscale。
  - `set_framesize` 必须用 `width=`/`height=`/`chn=` 关键字参数，位置参数会把 720 当作 `chn`。
  - FOV 与 px-per-mm 未标定（现场无直尺/棋盘格目标）→ `UNVERIFIED`；未用镜头标称值代替。
  - 相对 ROI 400×300 对 800 宽的水平密度增益为 2.0×。
- **决策**：
  1. 项目默认采集锁定 **800×480 RGB565**：缺陷判定需要颜色（stain 尤其依赖色差），灰度会削弱该类别判别力，故高分辨率灰度不作默认。
  2. ROI 居中 400×300；模型输入 320 优先、416 备选、512 不作默认。
  3. 720p/1080p **灰度**可用，标记为“可选/待评估”，不进入 T13 默认链路；**RGB565 高分辨率标记 `BLOCKED: RGB565 high-res resets board`**。若要启用，需先确认 5V/2A 独立供电与 USB 线质量，另开任务，不得反复试。
  4. 曝光 30 ms 对运动中工件会产生明显拖影。T13/T18 必须实测“降低曝光 + 提高补光”的可行范围；若无法在可接受拖影内成像，报告须明确该限制，不得用模糊图宣称检测精度。
  5. 数据集现状（640×480）与基线（800×480 RGB565）不一致：尺寸差异由 letterbox 处理，但最终数据集应改用 800×480 重采，或在 DATA_CARD 记录尺寸差异。
  6. T39 中未完成的 **FOV/px-per-mm 标定**不阻塞 T13：T13 只需已确定的默认分辨率/ROI/输入建议。该标定另立任务 t52，待用户在视野内放置直尺/棋盘格并提供已知距离后执行。
- **影响**：T13 可基于 800×480 RGB565 推进端到端链路，不必等 FOV 标定；t13 对 t39 的依赖已解除，理由记录在本条。
- **回滚**：若后续高分辨率 RGB565 在独立供电下可用，重开分辨率基线任务并更新本决策。
- **证据**：`k230/docs/reports/2026-12-01_T39_resolution_roi_attempt3.md`、`k230/docs/resolution_roi_baseline.md`、`k230/docs/evidence/resolution_roi/`。

## D-015 板端预处理只许走硬件路径；串口链路必须可重连

- **日期**：2026-12-01
- **状态**：生效
- **事实**（T39 + T13，真实 01Studio CanMV-K230-LP4-V3.0 / COM16 / CanMV v1.8-85）：
  - T13 attempt 1：`probe_numpy_roi` / `probe_pipeline` 在 Python 层做 ROI / `to_rgb888()` 时触发板端 USB 复位，主机侧 `ClearCommError` / `PermissionError(13)`，随后 `1209:abd1` 从设备树消失，COM16 不再枚举。
  - T39 attempt 2：RGB565 高分辨率下 `image.copy()` / `compress()` 同样复位板子。
  - T39 attempt 3：800×480 RGB565 连续 30 帧稳定 29.175 FPS；灰度 720p/1080p 亦稳定。
  - 结论：复位发生在 **Python 层整帧格式转换/大缓冲拷贝**，不是相机、不是供电、不是 Python 异常。
- **决策**：
  1. 板端预处理禁止在 Python 层对整帧调用 `to_rgb888()` / `copy()` / `compress()` 做输入准备；必须走硬件路径：
     - 方案 A：sensor 通道直出 `RGB888` 小尺寸（400×300 或 320×320），由 VICAP 硬件转换；
     - 方案 B：AI2D 硬件 crop + resize 到 320×320 直接喂 KPU（优先，最接近部署形态）。
  2. `set_framesize` 必须使用 `width=` / `height=` / `chn=` 关键字参数；位置参数会把宽度当成 `chn`。
  3. 计时链路内不得开 `Display`；抓帧前 `gc.collect()`，每段打印 `gc.mem_free()` 前后值，便于复位时定位。
  4. 一旦端到端跑通，T20 上位机串口链路必须具备**断线重连**，不得因单次 USB 掉线导致整条链路停摆；T23 稳定性测试须覆盖“相机运行中 USB 掉线后自动恢复”场景。
  5. 任何因该复位导致的分段数据必须保留并如实标注 `UNVERIFIED`，不得丢弃也不得用单帧前向时间替代端到端 FPS。
- **影响**：T13 需在板卡重新枚举后按硬件路径重跑；T11 的 18.8 ms 单帧前向仍不得当作端到端性能。
- **回滚**：若后续固件版本修复该内存限制，可重新评估 Python 层转换路径，但需有实测证据。
- **证据**：`k230/docs/reports/2026-12-01_T13_kpu_trigger_e2e_BLOCKED.md`（6,616 B，SHA-256 `369B1DA062E8146252DC1CBEBC190ADCB1C59B5F42A8F7215E7A18837D484D62`）、`k230/docs/reports/2026-12-01_T39_resolution_roi_attempt2.md`、`2026-12-01_T39_resolution_roi_attempt3.md`。
---

## D-016 相机常开 + KPU 并发触发 K230 硬复位：判定为供电能力不足，不得据此给性能结论

- **日期**：2026-12-01
- **背景**：T53（稳态吞吐验证）要求模型常驻、相机持续 `run()`、不 `stop()`，连续 ≥30 次触发。实际执行时 K230 反复硬复位，主机侧统一报 `ClearCommError failed (PermissionError(13,...))`。
- **实测现象**（`k230/docs/evidence/t53/` 9 份日志）：
  1. 相机先 `run()` → 再 import/load YOLO：复位；
  2. 模型先 load → 再 `sensor.run()`：复位；
  3. 偶发 `SNAPSHOT 400 300` 成功，随后在 `copy/convert/CHW/reshape` 复位；
  4. 单 chn0 400×300 也在 `TRANSPOSE` 后复位。
- **关键对照**：T13 能跑通，恰恰因为它的顺序是 **先 `sensor.stop()`（996 ms）→ 再 load 模型（740 ms）→ 推理**，即相机与 KPU 峰值电流**从不同时出现**。T53 把两者叠在一起，就复位。因此这是**峰值电流/供电能力**问题，概率高于内存问题；D-015 的“Python 层大缓冲转换”是另一条已证实的复位路径，两者并存。
- **决策**：
  1. **不承认任何 t53 性能数字**：有效 steady run 为 0，`t53_runs.jsonl` 0 B，30 次 p50/p95、稳态 FPS、5 min `mem_free` 曲线、低曝光可达值**全部未取得**，一律 `UNVERIFIED`。禁止用 T13 的 96 ms/帧或 20 ms 前向**推算**稳态 FPS 写进报告。
  2. **恢复测试的前置条件**：必须改为**外部独立 5V/2A 供电**（带电源的 USB Hub，或经 JP1-1 `VDD_5V` / JP1-2 `GND` 由独立 5V 电源供电）。仅靠 PC USB 口供电不再接受为有效测试条件。
  3. **对照实验**：供电改造后先跑板载 `/sdcard/examples/20-YOLO-Module-Examples/` 官方例程。若官方例程同样复位，则问题在板卡/固件/供电链路，不在本项目代码，需如实记录并上报。
  4. **供电未修复前**，t53 保持 `failed / BLOCKED`，不得重开重跑；t13 的“先停相机再加载模型”串行模式仍是当前唯一可稳定运行的形态，可作为演示兜底，但**不得**声称实时连续检测。
  5. 正式接线与产线形态（相机常开 + 实时推理）**必须在外部供电下重新验收**，并纳入 t18/t23 的稳定性场景。
- **未验证项**：JP1-1 直接馈 5V 时与 USB 5V 是否形成双电源倒灌、板载 PMU 是否具备电源路径管理 —— 需查原理图页 6（U10/U13 PMU）并实测，当前 `UNVERIFIED`；在确认前优先使用“带电源的 USB Hub”方案。
- **证据**：`k230/docs/reports/2026-12-02_T53_steady_state_throughput.md`、`k230/docs/evidence/t53/README.md`（9 个复位日志）、`k230/kpu_pipeline/steady_state.py`、`k230/kpu_pipeline/tests/verify_t53.py`（`T53_STATIC_OK` → `T53_BLOCKED`，exit 2）。

---

## D-017 C5 UART1 改用 IO4/IO5，P4↔C5 合成链路通过

- **日期**：2026-12-02
- **状态**：生效（仅链路验证，不代表真实 K230 检测通过）
- **背景**：P4/C5 板内 SDIO 不占用 J2 UART；C5 UART0 被 TTL 调试占用。改用 C5 UART1 的 `C5_IO4`/`C5_IO5` 与 P4 `GPIO10`/`GPIO11` 对接。
- **决策**：
  1. C5 UART1：TX=`GPIO5`（J2-17），RX=`GPIO4`（J2-15），115200 8N1。
  2. P4 UART1：TX=`GPIO10`（J2-37），RX=`GPIO11`（J2-30），115200 8N1。
  3. 接线：P4 J2-37 → C5 J2-15；P4 J2-30 ← C5 J2-17；GND 共地。
  4. C5 固件 `c5_mqtt_bridge` 的 `CONFIG_COMM_C5_UART_TX_GPIO=5`、`RX_GPIO=4`；Kconfig 默认值同步，旧 27/26 仅保留在历史文档，不得混用。
  5. 本次验证使用 P4 合成 KDET 帧；不得据此声称真实 K230 推理、真实触发或精度通过。
- **验证**：
  - P4 日志 `P4_KDET_SENT seq=21..23`，`P4_UART_RX ... KACK 21/22/23 OK`。
  - C5 日志 `frames=22 pub_ok=21 pub_fail=0 acks=22 wifi_retry=0`，`C5_BRIDGE_PUB` topic `industrial/k230/k230-test-01/detection`。
  - PC MQTT 订阅 10 秒收到 3 条 310 B `k230.detection.v1`。
- **限制**：合成 payload 的 `trigger_id` 固定 `syn-0001`、`image_sha256` 全 0、`image_bytes=1`；真实 K230 链路仍需恢复 `p4_k230_bridge` 并接 K230 验证。
- **证据**：`docs/esp32p4/evidence/c5_p4_uart_mqtt_20261202.md`；`esp32p4/comm/c5_mqtt_bridge/build_55/c5_mqtt_bridge.bin`（1,065,024 B）。

---

## D-018 K230 UART2 → P4 UART2 → C5 MQTT 合成链路通过

- **日期**：2026-12-02
- **状态**：生效（合成 JSON 链路；不代表真实检测/触发通过）
- **接线**：K230 `JP1-10 / GPIO44 / UART2_TXD` → P4 `J2-38 / GPIO23 / UART2_RX`；K230 `JP1-2 GND` → P4 `J2-6 GND`；只接 TX→RX 与 GND。
- **决策**：
  1. K230 侧使用 UART2，TX=GPIO44（J1-10），RX=GPIO45（J1-12，当前不接）；115200 8N1。
  2. P4 侧保持 `UART_NUM_2`，通过 `uart_set_pin` 将 RX 路由到 GPIO23；GPIO23 不是 IO_MUX 默认 UART2_RX，但 GPIO 矩阵路由有效，已实测。
  3. 不使用 P4 `GPIO38 / UART0_RXD`：该脚已接 CH343 USB 串口，用于烧录/日志，接入 K230 TX 会与 CH343 输出对顶并破坏烧录/日志。
- **验证**：
  - K230 两次运行各 5 帧，每帧 311 B；CanMV IDE 输出 `K230_UART_SENT seq=1..5`。
  - P4 累计 `k230=10 tx=11 fwd=10 failed=0 ack_ok=9 ack_timeout=1 ack_dup=1`。
  - C5 累计 `frames=10 pub_ok=10 pub_fail=0 dup=1 acks=11`。
  - PC 订阅第二次 5 条，topic `industrial/k230/k230-test-01/detection`，310 B。
- **限制**：合成 JSON；`trigger_id=syn-0001`、`image_sha256` 全 0；未接光电、未跑真实 T13、未用外部 5V/2A；MQTT 明文。
- **证据**：`docs/esp32p4/evidence/k230_p4_uart_mqtt_20261202.md`、`mqtt_k230_live.jsonl`、`k230/uart_p4_smoke.py`。

---

## D-019 真实 T13 JSON 经 UART2 → P4 → C5 → MQTT 首次通过；首帧解析失败待修

- **日期**：2026-12-02
- **状态**：链路验证（真实 T13 1 帧成功；非精度/非连续实时）
- **事实**：
  - K230 真实相机 + T11 uint8 kmodel + NMS，`--transport uart --uart-id 2 --tx 44 --rx 45 --retries 0`。
  - 第二次运行 `T16_UPLOAD sent=true bytes=1183`；P4 `k230=12 fwd=11 parse=1 ack_ok=10`；C5 `frames=11 pub_ok=11`；PC MQTT 收到 1 条 `industrial/k230/k230-lp4-01/detection`，`no_detection`。
  - T13 冷启动计时：`total=1864 ms`、`stop=995 ms`、`load=742 ms`、`inference=19 ms`。
  - 第一次真实 T13 帧被 P4 判 `parse=1`；第二次成功，首帧失败根因未定位。
- **决策**：
  1. 接受真实 T13 链路为“单帧链路 PASS”，不写 VERIFIED，不写精度/连续实时通过。
  2. K230 UART2 首帧可靠性列入修复项：在 `UartTransport` 写后 flush/短延时，P4 侧记录首帧丢弃原因；修复后连续 10 帧验证。
  3. 连续吞吐仍按 t53 的稳态路径验收；不得把本次 1864 ms 冷启动或 19 ms 单帧前向混写成端到端 FPS。
- **证据**：`docs/esp32p4/evidence/k230_t13_real_mqtt_20261202.md`、`mqtt_t13_real.jsonl`、K230 `/sdcard/kpu_pipeline/runs/t13_20250101_080204_125523_v1.json`。

---

## D-020 真实 T13 连续 10 帧链路通过，但模型将划痕判为 crack，停止精度宣称

- **日期**：2026-12-02
- **状态**：链路 PASS；模型分类 FAIL
- **事实**：
  - K230 真实 T13 10/10 `sent=true`；P4 新增 10 帧全部 `fwd`（`k230=22 fwd=21 parse=1`）；C5 `frames=21 pub_ok=21`；MQTT 10 个唯一 message_id / 11 次投递（1 次 QoS1 重复）。
  - 10 帧共 70 个检测框，**全部 label=crack**，score 0.2522–0.89697；实际样件为 scratch。
  - 每帧 `total 1880–1898 ms`、`stop 993–994 ms`、`load 743–745 ms`、`inference 19–20 ms`；仍是冷启动。
- **决策**：
  1. 接受 K230→P4→C5→MQTT 的**连续 10 帧链路**为 PASS，不写 VERIFIED、不写精度通过。
  2. 模型分类错误列为 **P0**：在修正前，不得用 T08/T11 基线做“四类检测”演示或简历精度描述。
  3. 下一步先做数据/标签审计（scratch 与 crack 混淆、样本级泄漏、每类单块板），再决定补数据/重训/改二分类。
  4. t53 稳态吞吐仍可做，但只能报告“链路吞吐”，不得覆盖模型质量问题。
- **证据**：`docs/esp32p4/evidence/k230_t13_10frames_20261202.md`、`mqtt_10frames.jsonl`、`t13_10frames_console.txt`。

---

## D-021 good 样件 10 帧全部误报 crack，冻结模型并先修训练/推理对齐

- **日期**：2026-12-02
- **状态**：模型 FAIL；链路 PASS
- **事实**：
  - good 样件 10/10 帧 `sent=true`，P4 新增 10 帧全部 fwd，C5 pub 10/10，MQTT 10 条。
  - 10 帧共 44 个框，**全部 label=crack**，score 0.2522–0.80811；每帧 3–7 个。
  - scratch 样件此前也是 70 框全 crack；T08 test per-class AP50：crack 0.9950，scratch 0.0293，dent 0.0452，stain 0.0585。
- **决策**：
  1. 冻结 T08/T11 模型：不再用于四类检测演示、精度表述或简历数字；只保留“链路验证模型”。
  2. 先修 **训练/推理尺度与预处理对齐**：T08 训练 640×480 全幅 vs T13 400×300 中心 ROI 再缩放 320，是不一致点；下一步用 640×480 全幅推理或按 400×300 ROI 重训，做 A/B。
  3. 对齐后再做数据审计：68 张/5 块板/单类单板/随机 split/样本级泄漏，不能靠现有 val 0.7576 宣称泛化。
  4. t53 稳态吞吐可以做，但只能报告链路吞吐，不得覆盖模型质量问题。
  5. 任何“四类检测完成/精度达标”表述暂停，直到新模型在独立 good/defect 集上通过。
- **证据**：`docs/esp32p4/evidence/k230_t13_good_10frames_20261202.md`、`mqtt_good_10frames.jsonl`、D-020。

---

## D-022 已跑通基线冻结：不再直接改动能跑通的模型/流水线

- **日期**：2026-12-02
- **状态**：生效（用户直接指令）
- **背景**：v4 + 400×300 ROI 曾在 K230 上跑通 good 0/10；为适配新 scratch 数据，主链路被切换到 v6 + 640×480 全幅，随后出现 good 误报；期间还反复替换 v6b/v6c/FP32。该过程违反了“先保留基线、再做对照”的原则。
- **决策**：
  1. 任何已在真实硬件/真实数据上跑通并留有证据的模型、固件、接线、脚本或流水线，登记为“基线”，原文件/原路径保留，不得覆盖。
  2. 新模型、新参数、新脚本必须另建文件或分支，先在相同输入上做 A/B，再决定是否替换；不得直接改跑通路径。
  3. 只有用户明确要求，或出现无法绕过、可复现的重大缺陷（且已记录现象/根因/影响/替代方案）时，才允许改基线。
  4. 改基线前必须记录：基线路径、SHA-256、改动理由、影响范围、回滚步骤、改前/改后同输入对照；改后必须通过原基线回归用例。
  5. 已确认基线：`/sdcard/kpu_pipeline/t13_pipeline.py`（v4 + 400×300）为 K230 good 基线；v6/v6b/v6c/FP32 只算实验分支，不得覆盖该路径。
- **依据**：用户 m08243“之前跑good都可以，那就用之前的模板，为什么又要去改”；用户 m08276“只要之前能跑通的模型，就不要再去动它了，除非实在出现了重大问题无法通过”。
- **影响**：
  - 恢复 v4 原模板与原 kmodel 路径；v6 系列不进入主链路；
  - 后续所有模型实验必须使用独立 artifact 路径，并在报告中标注 baseline / experiment；
  - `AGENTS.md` §3 增加“已跑通基线冻结（强制）”。
- **回滚**：删除本条与 `AGENTS.md` §3 新增段；恢复实验前基线文件。业务代码不涉及。
- **证据**：`AGENTS.md` §3；`docs/DECISIONS.md` 本条；K230 原 `t13_pipeline.py` 仍指向 `t08_full_v4_320_uint8.kmodel`。

---

## D-023 项目类别收敛为 scratch/dent/stain，crack 整体移出

- **日期**：2026-12-02
- **状态**：生效（用户直接指令）；v7 独立实验分支
- **决策**：
  1. 项目检测类别从四类收敛为 **scratch、dent、stain**；crack 不再训练、不再推理、不再上传、不在 PC 显示。
  2. 原始 crack 图片和标签**不删除**，保留为历史数据；新数据集不复制、不引用 crack 图，标签中 class 2（crack）整图剔除。
  3. stain 标签从 class 3 重映射为 class 2；新模型输出为 `[1, 7, 2100]`（3 类 + 4 坐标）。
  4. 新建独立数据集 `algorithm/artifacts/full_v7_3class_dataset` 与独立训练分支 `t08_full_v7_3class_e120`；不得覆盖 v4/v6 基线。
  5. v4 + 400×300 仍是 K230 已跑通的 4-class 回滚基线；3-class 模型未在 K230 验证前，不改主链路。
- **依据**：用户 m08344“把整个crack直接去除，我现在只要求跑dent,scratch,stain”。
- **影响**：
  - 数据：v6 源数据剔除 7/2/1 张 crack（train/val/test），stain 3→2；v7 train 72 / val 12 / test 6，boxes 31/6/3。
  - 模型：`nc=3`，输出通道 7；T13/PC 的 `LABELS`、类别过滤、UI 下拉需同步。
  - 文档/简历：不再宣称四类检测；只写三类。
- **回滚**：保留 v4 4-class 模型和原数据集；删除 v7 数据集/训练目录，恢复 T13/PC 的 4 类配置。
- **证据**：`algorithm/train/prepare_full_v7_3class.py`、`algorithm/artifacts/full_v7_3class_dataset/dataset_summary.json`、`algorithm/train/configs/t08_full_v7_3class_e120.yaml`。

## D-024 板端 letterbox 必须与训练一致（2026-12-03）

- **状态**：生效（Lead 实测）
- **问题**：CanMV 厂商 `YOLO11.config_preprocess()` 先对 400x300 ROI 补成 400x380 再压到 320x320，纵横比被拉伸；Ultralytics 训练用的是「等比缩放 + 上下对称补边」。同一张参考 ROI，float 模型在正确 letterbox 下 scratch=0.745，在厂商几何下只有 stain=0.24。
- **决策**：
  1. 板端预处理以训练几何为准：先补到 400x400（上下各 50，补 114），再等比缩放到 320x320。
  2. 用 `k230/kpu_pipeline/pp_fix.py` 覆盖 `YOLO11.config_preprocess`，不修改厂商库文件。
  3. 校验方式：PC 端两种几何 A/B 对比 `0.7445 / 0.7451`；AI2D 实测输出网格与 PC 一致到重采样核差异范围内。
- **影响**：所有上板推理脚本必须先 `import pp_fix`，否则结果不可与 PC 对比。
- **证据**：`k230/kpu_pipeline/pp_fix.py`、`k230/kpu_pipeline/ai2d_probe.py`、`dataset/raw/_tmp_ppfix.txt`。

## D-025 板端文件传输通道（2026-12-03）

- **状态**：生效（Lead 实测）
- **问题**：`mpremote fs cp` 写板恒为 0 字节；`mpremote exec` 超过约 250-320 字符即 `unexpected read during raw paste: b''`；每次 `mpremote` 会话都会重置板端 VM，运行时 patch 无法跨调用保留。
- **决策**：
  1. 小脚本用 base64 分块（100 字符/次）写入 `/sdcard/*.b64` 再用 `a2b_base64` 还原，实测可靠。
  2. 大文件用 `k230/tools/serial_put_fast.py`（普通 REPL，2048 字符/行，逐行等提示符）；单行超过 2 KB 会被静默截断，必须做最终 size 校验。
  3. 3 MB 级 kmodel 仍以 SD 卡拷贝为主，串口约 1.6 KB/s，仅作备用通道。
- **证据**：`k230/tools/serial_put_fast.py`、`k230/kpu_pipeline/det_decode.py` 上传记录。

## D-026 板端主线回到 v4 基线，v9d 仅保留为 PC/训练成果（2026-12-03）

- **状态**：生效（用户授权“哪个更好用哪个，最好能沿用删除之前的进度”）
- **背景**：
  - v9d 三类（scratch/dent/stain）在 PC 上 test mAP50 0.821，good 0/60，scratch 50/50，dent 30/30，stain 40/40。
  - v9d 的 uint8 板和 deploy 两个 kmodel 在 K230 上均失败：conf=0.25 时 0 框；conf=0 时最高分仅 0.016。同一 ROI 在 PC 上 scratch=0.895。
  - 板端 `chw` 数值正常（如 `[8,12,8]`），已修复 `t13_640.py` 在 `sensor.stop()` 后才做 `chw_from_image()` 的顺序问题，但输出仍塌缩；判定为量化后模型失效，不是拷贝/阈值/输入全黑。
  - float16 试编译产物 `t08_full_v9d_512_fp16.kmodel` 为 10,474,680 B，体积仍大、未实机验证，不纳入主线。
- **决策**：
  1. K230 板端演示主线恢复 **v4 + 400×300**：`/sdcard/kpu_pipeline/t13_pipeline.py` + `t08_full_v4_320_uint8.kmodel`；该路径是已跑通、已保留的基线。
  2. v9d 的 `best.pt`、ONNX、数据集、训练记录、`t08_full_v9d_512_uint8.kmodel` **全部保留**，只作为 PC/训练侧结果与后续 QAT 起点，不再声称板端可用。
  3. 不再继续盲试 v9d 的 uint8/float16 kmodel；板端精度若要继续，走 **QAT 或完整量化校准**，并另建 artifact 路径。
  4. 板端/PC 结果必须分开表述：v4 = 实机基线；v9d = PC 精度候选。
- **影响**：
  - `t13_pipeline.py` 与 v4 kmodel 不得被 v9d 覆盖。
  - `t13_640.py`、`demo_v9d_nomul.py` 保留为实验分支，不进入演示主链路。
  - 文档不得把 v9d PC 指标写成 K230 实机指标。
- **回滚**：删除本条；恢复 v9d 实验分支；v4 基线与 v9d artifacts 均未删除。
- **证据**：`k230/docs/evidence/t13_v9d_nomul_20261203.md`、本轮板端 `T13_DET` 输出、PC v9d 0.895 结果；v4 板端一次 `crack 0.26025` 基线运行记录。
