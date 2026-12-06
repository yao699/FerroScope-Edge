# T07 v1 数据集 intake、去重、划分与标注队列

- 日期：2026-11-30
- 负责人：algorithm_agent
- 任务：t7 [T07] K230 数据集构建、标注与训练/验证/测试划分（重开，attempt 3）
- 状态：**数据工程交付完成；数据集仍为 DRAFT，不可训练**
- 范围：`dataset/**`、`algorithm/**`、`docs/algorithm/**`；未改 `k230/`，未 commit（按 Lead 要求）

## 1. Preflight

| 检查项 | 结论 |
| --- | --- |
| 任务板 | t7 已由 Lead 重开，本人 claim（attempt `4f8c819c-bed8-4329-a6dd-ce8f9f29d30d`）；无重复任务 |
| 依赖 | t5 环境/工具链 completed；t4 camera scope completed；t6 已取消（P4 摄像头移除） |
| 输入证据 | 直接使用 Lead 复核 `k230/datasets/raw/_review/dataset_review_v0.md` 与 `docs/DECISIONS.md` D-008，**不重复生成同一份校验** |
| 现有成果 | 80 张原始 PNG、统一 `good/`（30 张 + `sources.csv`）、`dataset_review_v0.md`；T05 的 `validate_dataset.py`、`split_dataset.py`、`annotate_yolo.py`、`split_manifest.py` |
| 复用判断 | 复用 T05 校验器、现有 `split_manifest.py`/`annotate_yolo.py`；仅新增 `prepare_annotation.py` 做 split/状态回写与队列，不重写去重逻辑 |
| 范围确认 | 只做 manifest/去重/split/标注队列/数据卡；不训练、不导出、不冻结、不改 k230、不 commit |
| 冲突 | `k230/datasets/raw/good/` 已由 Lead 建立，按 D-008 使用；未写 `k230/` 代码或删除原始图 |

## 2. 输入与去重结果

依据 Lead 复核（非本轮重算）：

| 项目 | 数值 |
| --- | ---: |
| 用户交付 PNG | 80（8 目录 × 10） |
| 唯一 SHA-256 | **68** |
| 排除 | **12** |
| 采用图片原始字节 | 30,221,278 B（约 28.8 MiB） |
| 采用类别 | scratch 10、dent 10、crack 10、stain 8、good 30 |
| 分辨率/色彩 | 640×480 RGB PNG |
| 采集方式 | 手动、`trigger=false`（非光电触发） |

排除明细（`dataset/manifests/excluded_v1.csv`，12 行）：

1. `stain_good/crack_001..010.png`：与 `crack_good/crack_001..010.png` 逐字节相同，
   错误拷贝；不作为 stain 负样本，不进入任何 split。
2. `stain/stain_009.png` = `stain_001.png`；`stain_010.png` = `stain_002.png`；
   stain 实际仅 8 张唯一图，缺口 2 张，不复制补齐。

## 3. 交付物

| 路径 | 内容 |
| --- | --- |
| `dataset/manifests/k230_80_v1.csv` | 68 行正式清单；含 `class,source,sha256,width,height,split,label_status` 及 `split_group,trigger,source_path,notes` |
| `dataset/manifests/excluded_v1.csv` | 12 行排除记录（原因、重复对象、SHA-256） |
| `dataset/manifests/sources.md` | 来源/许可/去重/统一 good 登记 |
| `dataset/annotation_queue.csv` | 68 行队列：`order,file,class,split,label_status,priority,image_path,notes` |
| `dataset/labelimg/classes.txt` | LabelImg 四类顺序（不含 `good`） |
| `dataset/labelimg/README.md` | LabelImg 导入/导出/禁止空框说明 |
| `dataset/splits/{train,val,test}.txt` | 可复现的划分列表（`images/<file>`） |
| `dataset/splits/assignments.csv` | 68 行 `split,group,file,class,sha256,width,height,trigger,source_path` |
| `dataset/splits/split_manifest.json` | 种子、比例、计数、warnings（`label_status=unlabelled`、无 trigger） |
| `dataset/DATA_CARD.md` | `DRAFT — NOT FOR TRAINING` 数据卡（80/68/12、限制、冻结条件） |
| `dataset/README.md`、`dataset/ANNOTATION_GUIDE.md`、`dataset/manifests/README.md` | 状态/规范/队列说明 |
| `algorithm/scripts/prepare_annotation.py` | 回写 `split/label_status`、生成队列与 LabelImg 模板；不写标签 |
| `algorithm/tests/test_prepare_annotation.py` | 4 个合成夹具测试 |
| `algorithm/README.md`、`algorithm/docs/data_toolchain.md` | 工具索引与命令 |

## 4. 执行命令、退出码与结果

工作目录 `E:\Industrial monitoring`，解释器 `algorithm\.venv\Scripts\python.exe`。

```powershell
# 1) 划分（68 张，seed 20261124，70/20/10）
& $py algorithm\scripts\split_manifest.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --out dataset\splits --label-status unlabelled
# exit 0

# 2) 回写 split/label_status + 队列 + LabelImg 模板
& $py algorithm\scripts\prepare_annotation.py `
  --manifest dataset\manifests\k230_80_v1.csv `
  --assignments dataset\splits\assignments.csv `
  --out-manifest dataset\manifests\k230_80_v1.csv `
  --queue dataset\annotation_queue.csv --labelimg-dir dataset\labelimg `
  --uncertain "scratch_004.png,good_scratch_006.png,good_scratch_009.png,good_scratch_010.png"
# exit 0；images=68，unlabelled=64，uncertain=4

# 3) 单元测试
& $py -m pytest algorithm\tests -q
# exit 0；38 passed in 3.49s

# 4) 标注状态审计（当前 0 框，--check 按设计失败）
& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\v1_20261130\images `
  --labels dataset\raw\k230_ov5647\v1_20261130\labels --summary
# exit 0；labeled=0，unlabeled=68，boxes_by_class 全 0，invalid=[]

& $py algorithm\scripts\annotate_yolo.py `
  --images dataset\raw\k230_ov5647\v1_20261130\images `
  --labels dataset\raw\k230_ov5647\v1_20261130\labels --check
# exit 1（预期）：CHECK FAILED: 68 unlabelled, 0 invalid

# 5) 独立清单/泄漏复核
# rows 68, unique_sha 68, cross_split_hashes 0, status {unlabelled:64, uncertain:4}
# split {train:47, val:14, test:7}, class {scratch:10,dent:10,crack:10,stain:8,good:30}
# exit 0
```

`split_manifest.json` 的 warnings（预期）：

- `label_status is not complete: this is a split plan, not a trainable dataset`
- `no trigger=true images: this batch is non-trigger / manual capture and is not a final dataset`

## 5. 划分统计（按 `split_group` 整组；seed 20261124）

| split | 图像 | scratch | dent | crack | stain | good |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| train | 47 | 7 | 7 | 7 | 5 | 21 |
| val | 14 | 2 | 2 | 2 | 2 | 6 |
| test | 7 | 1 | 1 | 1 | 1 | 3 |
| 合计 | 68 | 10 | 10 | 10 | 8 | 30 |

- 68 个 `split_group`，68 个唯一 SHA-256；同一 SHA 未跨 split。
- v1 没有试样/工位 ID，`split_group` 为单张图；**只能证明逐字节重复不跨 split，
  不能证明同一试样不同角度不泄漏**。冻结前必须补 sample ID 或按真实批次重划。

## 6. 标签状态与队列

| `label_status` | 数量 | 说明 |
| --- | ---: | --- |
| `unlabelled` | 64 | 无人工框；不得写成空 `.txt` 冒充负样本 |
| `uncertain` | 4 | `scratch_004.png`（划痕极不明显，疑似误分类）；`good_scratch_006/009/010.png`（右下红点待确认） |

- `annotate_yolo.py --check` 当前 exit 1，这是“尚未标注”的预期门禁，不是脚本故障。
- `dataset/labelimg/` 只有 `classes.txt` 与说明，**未生成任何标签**；`good` 不是画框类别。
- `dent`/`crack`/`stain` 的视觉复核仍未完成（Lead 复核结论），本轮不宣称其标注有效。

## 7. 关键文件 SHA-256

| 文件 | SHA-256 |
| --- | --- |
| `dataset/manifests/k230_80_v1.csv` | `668dbcc799c1a10ce316ad60893464df64132967faae19135f6e6624374435a5` |
| `dataset/manifests/excluded_v1.csv` | `a175ed772eb8330bf7c1c62ba0674981e61d47a79672805ba2d5e94a79be184b` |
| `dataset/splits/assignments.csv` | `3f8915e9a8bf74dc35075631c8fb2d9f772901d724e112828acdc39f55ba7582` |
| `dataset/splits/split_manifest.json` | `48a43dfb7934da9a546ff6243e9f0b120491e323640961a146161bd008f06b51` |
| `dataset/annotation_queue.csv` | `d12b633560c98961625ea6105b5f48b690639d6c6f94f1f154b1bd02267b6d27` |
| `dataset/DATA_CARD.md` | `971e570c7d48f5bc87de6926e6fed71d75135c57a0f017302146ae32cb7b53d2` |
| `dataset/labelimg/classes.txt` | `475656c40dfa83fdb855c39fc4e521679f30834c46112b59105b3637fa53c927` |
| `algorithm/scripts/prepare_annotation.py` | `18251931498ae2203ef2956c2736d1682a4cd83b03e2f8db27b57a57774de664` |
| `algorithm/tests/test_prepare_annotation.py` | `a9eedd1095a0f2faeb286fd7647ac870f6229496664b578354c644f685aa482e` |

## 8. 未完成项与阻塞

1. **标注未执行**：68 张 0 框；`dataset.yaml`、`stats.json` 未生成，数据卡不能冻结。
2. `stain` 仅 8 张唯一图，缺口 2；`stain_good/` 整组是错误拷贝，已排除。
3. `scratch_004` 分类待用户裁决；`good_scratch_006/009/010` 红点是否固定干扰待确认。
4. `dent`/`crack`/`stain` 视觉复核未完成，不能宣称三类质量合格。
5. 全部 `trigger=false`，不满足 t36“一触发一图”最终数据集要求。
6. 无试样 ID，当前 split 不能排除同一试样不同角度的泄漏。
7. 按 Lead 要求**未 commit**；`algorithm/README.md` 等文档已更新，等待统一提交。
8. **t8 保持阻塞**：在人工框/复核/触发采集完成前不得训练或导出模型。

## 9. 结论

T07 本轮交付范围（manifest、去重、split、标注队列/LabelImg 模板、数据卡）已完成并通过
38 个单元测试与独立泄漏复核；但数据集本身仍是 `DRAFT — NOT FOR TRAINING`，不是可训练
数据集。下一步需用户补 stain 2 张、裁决 `scratch_004`/红点，完成人工标注与复核；最终
训练集必须等待 t36 触发采集后重建。