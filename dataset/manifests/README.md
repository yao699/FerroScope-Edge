# dataset/manifests/ — 来源、许可与采集清单

> 入库规则：所有进入数据集的图片都必须能追溯到来源与采集条件；公开数据必须有
> 许可；K230 实拍必须有触发采集元数据。图片本体不入库（`.gitignore` 已排除），
> 本目录只保存可复核的文本清单。

## 1. 当前清单（2026-11-27 盘点）

| 来源 | 数量 | 状态 |
|---|---:|---|
| K230 OV5647 **触发采集**图像 | 0 | 等待 t35/t36/t37；T04 只做了单帧探测 |
| K230 OV5647 非触发图像（连续帧/调试） | 0 | 不得进入最终数据集 |
| 公开金属缺陷数据集 | 0 | 未下载、未核验许可；任务当前限定 K230 图像 |
| 合成/截图/其他板卡图片 | 0 | 禁止入库 |

盘点证据见 `docs/algorithm/reports/2026-11-27_T07_dataset_BLOCKED.md`。
本表只记录“已入库来源”，不把计划中的数量写成已有。

## 2. 文件

| 文件 | 用途 |
|---|---|
| `sources.md` | 公开数据集/外部来源登记（URL、许可、下载日期、原始 SHA-256） |
| `capture_manifest.csv` | K230 触发采集批次清单（由采集端/人工汇总） |
| `uncertain.csv` | 标注不确定项与裁决记录（`file,reason,annotator,resolution`） |
| `build.json` | `split_dataset.py` 生成：种子、比例、分组数、各 split 计数、trigger 门禁结果 |

`build.json` 与 `dataset/stats.json` 均由脚本生成，不手工编辑。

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
file,batch,scene,trigger,trigger_id,captured_at,width,height,exposure_us,gain_db,
source,license,url,annotator,reviewed
```

- `file`：相对 `dataset/raw/k230_ov5647/<batch>/images/` 的路径；
- `trigger`：`true` 表示光电传感器触发一次、采集一张；`false` 为连续帧/调试帧；
- `batch`：同一场景/光照/试样，划分时作为分组键；
- `source`：`k230_ov5647`（或公开数据 id）；`license/url` 对 K230 可空，
  对公开数据必填；
- `annotator/reviewed`：标注人与复核状态（`pending/pass/fail`）。

## 5. 构建门禁

`algorithm/scripts/split_dataset.py` 会：

- 拒绝 manifest 缺行、`batch/scene/trigger` 缺失的图片；
- 拒绝跨组重复图片（SHA-256 相同）；
- `--require-trigger` 下拒绝 `trigger=false`；
- `--freeze` 下还要求 `--qc-pass`、校验 0 error、所有图片 `trigger=true`、四类均有实例，
  才把数据卡标 `FROZEN`；否则保持 `DRAFT — NOT FOR TRAINING`。
- 无 `--freeze` 时数据卡固定标 `DRAFT — NOT FOR TRAINING`。