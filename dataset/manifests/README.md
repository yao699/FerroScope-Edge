# dataset/manifests/ — 来源、许可与采集清单

> 入库规则：所有进入数据集的图片都必须能追溯到来源与采集条件；公开数据必须有
> 许可；K230 实拍必须有触发采集元数据。图片本体不入库（`.gitignore` 已排除），
> 本目录只保存可复核的文本清单。

## 1. 当前清单（2026-11-30 盘点）

| 来源 | 数量 | 状态 |
|---|---:|---|
| K230 OV5647 **触发采集**图像 | 0 | 等待 t35/t36/t37；本批全部手动采集 `trigger=false` |
| K230 OV5647 手动采集图像（非触发），v1 去重后采用 | **68** | scratch 10、dent 10、crack 10、stain 8、good 30；见 `k230_80_v1.csv` |
| 同批原始交付文件 | 80 | 8 目录 × 10；排除 12 张（10 张 `stain_good` 错拷 + 2 张 stain 重复帧），见 `excluded_v1.csv` |
| 公开金属缺陷数据集 | 0 | 未下载、未核验许可；任务当前限定 K230 图像 |
| 合成/截图/其他板卡图片 | 0 | 禁止入库 |

68 张只用于工具链、标注试点与划分计划（`DRAFT — NOT FOR TRAINING`），
**不计入**“触发采集”数量。stain 只有 8 张唯一图（缺口 2 张），不复制补齐；
`stain_good/` 不使用。盘点证据见
`docs/algorithm/reports/2026-11-27_T07_dataset_BLOCKED.md`、
`docs/algorithm/reports/2026-11-30_T07_dataset_v0.md` 和
`docs/algorithm/reports/2026-11-30_T07_dataset_v1_intake.md`。
本表只记录“已入库来源”，不把计划中的数量写成已有。

## 2. 文件

| 文件 | 用途 |
|---|---|
| `sources.md` | 外部/内部来源登记（URL、许可、下载日期、原始 SHA-256） |
| `k230_80_v1.csv` | 当前 68 张去重后的 K230 手动采集清单（含 `split`、`label_status`、逐文件 SHA-256、`split_group`、问题备注） |
| `excluded_v1.csv` | 本批 12 张排除记录（错拷/重复帧、SHA-256、重复对象） |
| `../annotation_queue.csv` | 68 条标注队列（顺序、`unlabelled`/`uncertain`、`priority`、图片路径） |
| `../labelimg/classes.txt` | LabelImg 四类顺序（不含 `good`） |
| `scratch_good_v0.csv` | 历史 v0 的 20 张清单（保留，不再作为当前数据卡依据） |
| `capture_manifest.csv` | K230 触发采集批次清单（由采集端/人工汇总；当前尚无） |
| `uncertain.csv` | 标注不确定项与裁决记录（`file,class,issue,status,note`） |
| `split_manifest.json` | `split_manifest.py` 生成（在 `dataset/splits/`）：种子、比例、分组数、各 split 计数、warnings |
| `build.json` | `split_dataset.py` 生成：冻结/校验/trigger 门禁结果 |

`split_manifest.json`、`build.json` 与 `dataset/stats.json` 均由脚本生成，不手工编辑。

> v1 的限制：本批没有试样/工位 ID，`split_group` 只能按单张图设置（每个组一张图），
> 因此只能保证 **逐字节重复（SHA-256）不跨 split**，不能保证同一试样的不同角度/
> 不同缺陷图不跨 split。该限制已写入数据卡与 T07 v1 报告，冻结前必须补 sample ID
> 或改按批次整组。

## 3. `sources.md` 模板

```markdown
| source_id | 类型 | URL | license | license_url | downloaded_at | 原始 SHA-256 | 本地路径 | 备注 |
|---|---|---|---|---|---|---|---|---|
| neu-det | public | https://... | 待核验 | 待核验 | - | - | - | 未使用 |
```

规则：

1. 许可不明、禁止商用、要求署名但未记录署名方式的数据，一律不使用；
2. 下载后先算原始压缩包/文件的 SHA-256，再解压/转换；
3. 转换脚本必须显式给类别映射，四类顺序固定为
   `scratch,dent,crack,stain`（见 `dataset/ANNOTATION_GUIDE.md`）；
4. 数据卡按 `source` 分别统计，禁止把公开数据写成 K230 实拍。

## 4. `capture_manifest.csv` 列

```text
file,class,width,height,sha256,source,captured_at,batch,scene,split_group,
trigger,trigger_id,license,annotator,reviewed,source_path,notes,split,label_status
```

- `file`：相对 `dataset/raw/k230_ov5647/<batch>/images/` 的路径；
- `class`：`scratch|dent|crack|stain|good`（`good` 只用于负样本清单，不进入 `dataset.yaml` 的 `names`）；
- `sha256`：原图 SHA-256，用于拒绝跨 split 重复图；
- `split_group`：划分分组键（同一实体/同次拍摄的多张图必须同名），一组只进一个 split；
- `trigger`：`true` 表示光电传感器触发一次、采集一张；`false` 为手动采集/连续帧/调试帧；
- `batch`：同一场景/光照/试样，划分时作为辅助分组元数据；
- `source`：`k230_ov5647_canmv`（或公开数据 id）；`license/url` 对 K230 可空，
  对公开数据必填；
- `annotator/reviewed`：标注人与复核状态（`pending/pass/fail`）；
- `source_path`：原图在 K230 侧的相对路径，便于回溯；
- `split`：由 `split_manifest.py` 写入，`train|val|test`；
- `label_status`：`unlabelled`（无人工框）或 `uncertain`（待裁决）；不得用空框/
  整图框冒充已标注；只有人工复核后才允许改成 `negative`/`reviewed`。

## 5. 构建门禁

`algorithm/scripts/split_dataset.py` 会：

- 拒绝 manifest 缺行、`batch/scene/trigger` 缺失的图片；
- 拒绝跨组重复图片（SHA-256 相同）；
- `--require-trigger` 下拒绝 `trigger=false`；
- `--freeze` 下还要求 `--qc-pass`、校验 0 error、所有图片 `trigger=true`、四类均有实例，
  才把数据卡标 `FROZEN`；否则保持 `DRAFT — NOT FOR TRAINING`。
- 无 `--freeze` 时数据卡固定标 `DRAFT — NOT FOR TRAINING`。