# T07 数据集构建：BLOCKED（无 K230 实机图像输入）

- 任务：`t7` / T07「K230 数据集构建、标注与训练/验证/测试划分」
- 负责人：`algorithm_agent`
- Attempt：1，`attempt_id=dec11c2c-4302-491b-aaf1-79d6bcb2995f`
- 日期：2026-11-27（Asia/Shanghai）
- 结论：**BLOCKED — 输入不存在**。仓库、本机常用目录与 K230 样张目录中均没有
  任何 K230 板载 OV5647 实机图像；T04 只完成了单帧摄像头探测，`capture_samples.py`
  从未执行。没有图像就不存在可标注的真值，无法生成划分、统计与数据卡。
  本轮**没有**合成图片、没有用截图/公开数据充数、没有写空标签或伪造数据卡。
- 后续（同日）：按队长新要求（t35/t36/t37 触发采集）转入“就绪工具”交付，见 §9；
  最终数据集仍 **BLOCKED**，不得冻结，t8 保持 pending。

## 1. 目标与验收项

任务要求：仅使用 K230 板载 OV5647 采集的图像，完成标注、train/val/test 划分、
SHA-256 泄漏检测与数据卡。对应验收拆解：

| # | 验收项 | 本轮结果 |
|---|---|---|
| A1 | 仅使用 K230 OV5647 实机图像 | **FAILED**：候选图像 0 张 |
| A2 | 完成四类缺陷标注（scratch/dent/crack/stain） | **FAILED**：无图可标 |
| A3 | train/val/test 划分（70/20/10，按批次/场景分组） | **FAILED**：无输入 |
| A4 | SHA-256 跨 split 泄漏检测 | **FAILED**：无数据集可检；T05 校验器已具备该能力 |
| A5 | 数据卡（来源、许可、采集条件、统计） | **FAILED**：无真实统计可写 |

## 2. Preflight（AGENTS.md §1）

1. **任务板**：t7 由 `algorithm_agent` 持有 attempt 1；依赖 t5（完成）、t4（camera 范围
   已收口，LCD/样张 UNVERIFIED）；t6 已按 D-006 取消。t8 仍为 pending，未提前 claim。
   无其他进行中任务与 `dataset/**` 写入冲突。
2. **现有成果**：`dataset/` 只有 `README.md`/`.gitkeep`；T05 已交付
   `validate_dataset.py`（含 `split_leakage`）、`convert_annotations.py` 与数据目录约定；
   K230 侧已有 `capture_samples.py`、`verify_samples.py` 与 runbook。未发现此前构建过
   数据集或标注的痕迹（`git log -- dataset` 仅 T01/T05 两次提交）。
3. **复用判断**：不重写标注格式转换、校验器或采集脚本；T07 应复用 T05 工具与 K230
   采集链路。本轮未新建重复工具。
4. **范围**：`dataset/**`、`algorithm/**`、`docs/algorithm/**`；本轮只新增本报告，
   未改 K230、硬件、上位机或根文档。
5. **时间盒**：任务合同未给出时间盒（流程缺口）；本轮以 30 min 为诊断上限，在
   “输入不存在”处停止，未进入标注/划分实现。
6. **冲突/差异**：
   - `PROJECT_PLAN.md:76` 要求 T07 ≥1800 样本；`PROJECT_PLAN.md:157` 允许“公开数据集
     补充并标注来源与许可”。本任务文字却要求“**仅使用** K230 板载 OV5647 采集的图像”，
     两者在数据来源与规模上冲突，需要 Lead/用户裁决。
   - T04 报告把 camera 标为 PASS，但明确 `0 张实机样张`；T07 被派发时该输入缺口未补齐。

## 3. 输入盘点（实际命令与结果）

| 检查位置 | 预期 | 实际 | 证据 |
|---|---|---|---|
| `dataset/` 全树 | 原始图/标签/划分 | 仅 `README.md`（1731 B）与 `.gitkeep`（0 B）；0 张图、0 个标签 | `Get-ChildItem dataset -Recurse -File` |
| `k230/camera_lcd/samples/` | 10 张实机 JPEG + manifest | 仅 `README.md`；JPEG=0，manifest=0 | 目录计数 = 1 个文件 |
| `k230/camera_lcd/logs/` | capture/preview CSV/JSON | 仅 `README.md`；0 个运行日志 | 目录列表 |
| 全仓库图片（排除离线仿真/venv） | K230 实机图 | **0 张** | `Get-ChildItem . -Recurse -Include *.jpg,*.jpeg,*.png` 过滤后计数 0 |
| `k230/camera_lcd/tests/offline_sim/_out/samples/` | 仅测试夹具 | 4 个合成 JPEG（3 张同名同哈希 `9C7FE6D4…E7F3`，6629 B）+ manifest；**明确不是实机证据** | `k230/camera_lcd/samples/README.md` 禁止放入；T04 报告第 24 行 |
| `E:\k230_tools` | 采集图 | 0 张图片（仅工具/镜像） | 递归图片搜索为空 |
| `E:\CanMV-K230-1.1V` | 采集图 | 仅 CanMV IDE 自带示例 PNG/JPG，非 OV5647 采集 | 递归搜索 |
| 用户 Pictures/Desktop/Downloads | 可能的导出图 | 仅有桌面截图（2026-11-20~26），非 OV5647、无采集元数据 | 时间/路径核对；不得冒充数据集 |
| 公开缺陷数据集目录 | 可复用数据 | 未发现 NEU-DET/DAGM/MVTec/severstal 等本地副本 | E:\ 一级/二级目录关键词搜索 |
| 串口/板卡 | 可现场采集 | 仅蓝牙口、CH343 COM12、USB CDC COM16；无 K230 CH342K/CanMV CDC；本会话无法操作板卡 | `Get-CimInstance Win32_SerialPort`、`Get-PnpDevice -Class Ports` |

T04 报告的原文边界（`k230/docs/reports/2026-11-24_T04_k230_env_camera_lcd.md`）：

- 第 24 行：`10 张实机样张可打开 | UNVERIFIED | 0 张实机样张；仅有离线合成 JPEG，明确非实机证据`
- 第 145–146 行：验收矩阵同为 `0 张实机样张；未运行 capture_samples.py`
- 第 157 行：待办 `capture_samples.py --count 10`

即：摄像头单帧 `ok=True` 只能证明链路可用，不能提供 T07 所需的图像集。

## 4. 为什么不能继续

1. **无图像 → 无标注真值**。目标检测标注必须基于真实像素；没有图就无法产生 bbox，
   任何标签都会是编造。
2. **合成/截图/公开数据均被排除**：
   - 合成 stub 被 K230 侧明确标注为“非实机证据”，不得进入数据集；
   - 桌面截图不是 OV5647 采集，且无采集批次/曝光等元数据；
   - 任务文字限定“仅使用 K230 板载 OV5647 采集的图像”，未经 Lead 批准不能改用公开数据。
3. **规模冲突未决**：计划要求 ≥1800 样本，当前为 0；即使接通板卡，也需要准备四类
   缺陷试样、场景与拍摄批次，不能靠重复帧凑数（同图/近重复会被 SHA-256 与分组规则拦截）。
4. **下游不可解锁**：T08 训练依赖 T07 的 `dataset.yaml`、标签与划分；在无数据时写
   空配置或空划分会让 T08 产出无意义指标，违反“不伪造指标”。

## 5. 本轮交付与未交付

**已交付**：本 BLOCKED 报告（含 Preflight、盘点命令、T04 缺口证据、解锁方案）。
**同日追加交付**：数据集结构/标注规范/划分脚本/数据卡模板，见 §9。

**明确未交付**（避免下游误用）：

- `dataset/raw/k230_ov5647/**` 原始图：0；
- `dataset/labels/{train,val,test}/**`：0；
- `dataset/splits/*.txt`：未生成；
- `dataset/dataset.yaml`、`dataset/stats.json`、`dataset/DATA_CARD.md`：未生成；
- `dataset/manifests/sources.md`：未生成（无来源可登记）。

T05 的 `validate_dataset.py` 可直接复用；但空目录运行只会得到 `split_missing`，
不构成 T07 验收证据，故本轮未把它包装成“已通过”。

## 6. 解锁方案（需 Lead/用户决策）

### 方案 A（推荐）：K230 实机采集战役

1. 准备四类缺陷试样与拍摄场景（`scratch` 划痕、`dent` 凹坑、`crack` 裂纹、
   `stain` 污渍），每类至少 2–3 个样本/光照条件，避免同一场景重复帧。
2. 按 `k230/docs/runbook_camera_lcd.md` 接通板卡；LCD 未接时用 `--no-display` 关闭显示后执行：
   `capture_samples.py --count <N> --interval <s> --no-display`，保存 `samples/` +
   `manifest.csv/jsonl`（`cli_utils.py` 支持 `--no-<bool>` 取反）。
3. 将每次采集作为一个批次复制到 `dataset/raw/k230_ov5647/<batch_id>/`，保留
   manifest 与采集条件（日期、板卡、传感器、分辨率、曝光/增益、场景）。
4. 用 LabelImg/CVAT 按四类画框，导出 YOLO；由 `algorithm_agent` 按批次/场景分组做
   70/20/10 划分（固定种子，例 20261124），运行 `validate_dataset.py` 确认
   `split_leakage=0`，再生成 `dataset.yaml`、`stats.json` 与数据卡。

**需要先定**：目标数量。计划口径 1800 张需要大量试样与拍摄时间；建议先做
**300 张 pilot**（可训练/可评测的最小集），再决定是否扩到 1800。无论哪种，都必须
有真实缺陷样本，不能用重复帧充数。

### 方案 B：批准公开数据补充（需修改任务文字）

按 `PROJECT_PLAN.md:157`，允许使用许可明确的金属缺陷公开数据集补充，登记来源 URL、
许可、下载日期、原始 SHA-256，并与 K230 实拍集分开标注来源。此方案与当前任务
“仅使用 K230 图像”冲突，必须由 Lead/用户**书面明确覆盖**后才可执行。

### 方案 C：推迟 T07/T08

保持 t8 pending，待采集战役完成后再重派 t7；期间可先做与数据无关的 T05 工具维护，
但不得用空数据启动 T08。

## 7. 需要 Lead/用户回答的问题

1. 选 A（K230 实拍）、B（允许公开数据补充）还是 C（推迟）？
2. 若选 A：目标数量是 300（pilot）还是 1800（计划）；谁负责准备试样与操作板卡；
   预计哪一天把首批 `samples/` 交付到 `dataset/raw/`？
3. 若选 B：允许哪些数据集/许可范围；是否同意修改“仅 K230 图像”的任务约束？
4. 四类名称是否固定为 `scratch/dent/crack/stain`（`README.md:10`、`PROJECT_PLAN.md:16`
   已给出）；标注框规则（是否允许截断框、最小框尺寸）是否需要单独规范？

## 8. 结论

**BLOCKED: no K230 OV5647 images available; T07 cannot produce a real annotated dataset.**
本轮没有伪造数据、没有用合成图/截图/公开数据替代、没有生成空数据卡。T08 必须保持
pending。拿到真实采集样张与上述决策后，可按方案 A 在现有 T05 工具链上继续。

## 9. 追加：T07 就绪工具与规范（2026-11-27，触发采集新约束）

队长在 m00404 明确：新增 t35（光电传感器选型/IO 评审）→ t36（K230 触发采集与防抖）
→ t37（实机验证）；**最终数据集必须是“产品进入检测区触发一次、采集一张”**，连续帧
不得作为最终训练集。据此把 T07 从“等待输入”转为“先交付可复用的结构与门禁”，最终
数据集仍不冻结。

### 9.1 新增/更新文件

| 文件 | 内容 |
|---|---|
| `dataset/ANNOTATION_GUIDE.md` | 四类定义与优先级、YOLO 紧框规则、截断/遮挡/最小框、QC（10% 双标、5% 抽查）、批次分组划分、触发/非触发目录区分、冻结条件 |
| `dataset/manifests/README.md` | 来源与采集清单规范；`sources.md`、`capture_manifest.csv`、`build.json` 字段；构建门禁 |
| `dataset/README.md` | 当前状态（BLOCKED/DRAFT）、目录约定、触发采集与四类顺序、构建命令 |
| `algorithm/scripts/split_dataset.py` | 确定性分组划分器：按 `batch` 整组 70/20/10、SHA-256 全量查重、manifest/许可/触发门、四类覆盖门、`FROZEN`/`DRAFT` 数据卡、`splits/assignments.csv` 与 `build.json` |
| `algorithm/tests/test_split_dataset.py` | 12 个合成夹具测试（分组不跨 split、冻结门、非触发拒绝、重复图拒绝、缺 manifest 行、公开数据许可、孤儿标签、overwrite 保留 sources、确定性、CLI、空类拒绝、输出目录边界） |
| `algorithm/docs/data_toolchain.md` §1/§4 | 四类顺序、test split、`splits/`、触发规则；`split_dataset.py` 用法与门禁 |
| `algorithm/README.md` | 工具/测试索引；示例类别顺序改为四类 |

### 9.2 执行与结果

```powershell
# 单元测试（合成夹具，不依赖板卡）
& algorithm\.venv\Scripts\python.exe -m pytest algorithm/tests -q
# 22 passed in 2.22s

# 端到端演练（合成 6 图，仅验证脚本，不是数据证据；输出在 gitignored artifacts）
& algorithm\.venv\Scripts\python.exe algorithm\scripts\split_dataset.py `
  --images algorithm\artifacts\t07_demo\source\images `
  --labels algorithm\artifacts\t07_demo\source\labels `
  --manifest algorithm\artifacts\t07_demo\source\manifest.csv `
  --out algorithm\artifacts\t07_demo\out --require-trigger --freeze --qc-pass `
  --qc-note "demo only, 6 synthetic images"
# EXIT=0
# train images=2 val=2 test=2；validation errors=0 warnings=0
# DATA_CARD.md = FROZEN（仅该合成演练；不代表真实数据集）

# 生成的 dataset.yaml 再走一遍校验 CLI（exit 0，classes=4）
& algorithm\.venv\Scripts\python.exe algorithm\scripts\validate_dataset.py `
  --root algorithm\artifacts\t07_demo\out --splits train,val,test `
  --data algorithm\artifacts\t07_demo\out\dataset.yaml `
  --json algorithm\artifacts\t07_demo\out\stats_cli.json
# VALIDATE_EXIT=0；errors=0 warnings=0
```

演练确认了：默认 hardlink 模式在 Windows 可用；`--freeze` 需要 `--require-trigger`、
`--qc-pass`、四类均有实例；未冻结时数据卡固定 `DRAFT — NOT FOR TRAINING`。
演练图全部为合成图，已明确不进入 `dataset/`，不作为 T07 数据证据。

### 9.3 “触发采集版本”与“非触发临时数据”的区分

| 项 | 触发采集版本（最终） | 非触发临时数据 |
|---|---|---|
| 采集方式 | 光电传感器一次触发、采集一张 | 连续帧/录像抽帧/调试连拍 |
| 目录 | `dataset/raw/k230_ov5647/<batch>/` | `dataset/raw/non_trigger/` |
| manifest | `trigger=true` + `trigger_id` | `trigger=false` |
| 划分脚本 | `--require-trigger` 才可进入 | 该开关下直接拒绝 |
| 数据卡 | t36+t37 完成、QC 通过后可 `FROZEN` | 永远 `DRAFT`，不得训练/评测 |
| 当前状态 | **0 张**，等待 t36 | 0 张 |

因此本报告中的“FROZEN”只出现在合成夹具演练目录，**仓库数据集没有冻结**，也没有
`dataset/dataset.yaml`、`dataset/splits/`、`dataset/stats.json`、`dataset/DATA_CARD.md`。
只有 t36 完成并交付真实触发图后，才按 §6 方案 A 构建并重新出数据卡。

### 9.4 下游影响

- t8 继续保持 pending；不得用合成夹具或非触发帧启动训练。
- t36 完成后，T07 只需：整理 `raw/k230_ov5647/<batch>/` + manifest → 标注/QC →
  运行 `split_dataset.py --require-trigger --freeze --qc-pass` → 复核 `stats.json`
  与 `DATA_CARD.md` → 向 Lead 申请验收。
- 若最终采用公开数据补充，必须先获得 Lead 书面覆盖，并在 `sources.md` 登记许可；
  当前默认仍“仅 K230 图像”。