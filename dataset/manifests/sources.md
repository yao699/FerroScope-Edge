# 数据来源登记（dataset/manifests/sources.md）

> 维护：algorithm_agent　｜　更新：2026-11-30　｜　对应清单：`k230_80_v1.csv`
>
> 本文件登记进入 `dataset/` 的每一个数据来源。没有登记的来源不得进入训练/验证/测试。
> 公开数据只有在 Lead 明确批准、且许可允许再分发时才可加入；当前 **没有任何公开数据**。
> 本批去重、统一负样本与质量标记以 Lead 复核 `k230/datasets/raw/_review/dataset_review_v0.md`
> 和 `docs/DECISIONS.md` D-008 为准，本文件不重复生成同一份校验。

## 1. 来源表

| source_id | 类型 | URL | license | license_url | downloaded_at | 原始 SHA-256 | 本地路径 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `k230_manual_20261130_80` | K230 OV5647 自采 | 无（用户直接提供） | `user-provided-internal-use` | 无 | 2026-11-29 / 2026-11-30 | 80 个文件逐个 SHA-256；68 个采用行见 `k230_80_v1.csv`，12 个排除行见 `excluded_v1.csv` | `k230/datasets/raw/{scratch,dent,crack,stain,scratch_good,dent_good,crack_good,stain_good}/`；统一 good 在 `k230/datasets/raw/good/`（30 个硬链接） | 640×480 RGB PNG；手持拍摄；非光电触发；`batch=20261130_manual_80` |

## 2. 本批 80 张的盘点与去重

| 项目 | 数量 | 说明 |
| --- | ---: | --- |
| 用户交付文件 | 80 | 8 个目录 × 10 张 |
| 去重后采用 | **68** | scratch 10、dent 10、crack 10、stain 8、good 30 |
| 排除 | **12** | 10 张 `stain_good` 错拷 + 2 张 stain 重复帧 |

排除明细见 `excluded_v1.csv`：

1. `stain_good/crack_001..010.png` 与 `crack_good/crack_001..010.png` **逐字节相同**
   （SHA-256 相同），是错误拷贝；不能当 stain 负样本，也不能进入任何 split。
2. `stain/stain_009.png` = `stain/stain_001.png`，
   `stain/stain_010.png` = `stain/stain_002.png`；stain 实际只有 **8 张唯一图**，
   缺口 2 张，不复制补齐。
3. `scratch_004.png` 视觉上划痕极不明显，**疑似**应归 good 或重拍；未确认前仍保留
   `class=scratch` 并标 `pending_user_confirmation`，不画框。
4. `good_scratch_006/009/010.png` 右下角有红点（激光/反光），需确认是否固定干扰；
   用户此前说明为非缺陷，但本批仍未做完整视觉复核。
5. `dent`/`crack`/`stain` 的视觉复核因视觉后端限流未完成；本批不宣称这些类别已核验。

## 3. 统一 good 目录

`k230/datasets/raw/good/` 只放 30 张唯一 good 图（硬链接，不复制字节）：

- `good_scratch_001..010.png` ← `scratch_good/good_001..010.png`
- `good_dent_001..010.png` ← `dent_good/dent_001..010.png`
- `good_crack_001..010.png` ← `crack_good/crack_001..010.png`

`stain_good/` **不使用**，等用户重拍或直接弃用；不删除原始文件，避免破坏用户数据。
30 个 good 文件 SHA-256 互不相同；good 与其他类也无逐字节重复（除已排除的
`stain_good` 错拷）。

## 4. 未使用来源（明确排除）

| 来源 | 排除原因 |
| --- | --- |
| `k230/camera_lcd/tests/offline_sim/*.jpg` | 离线合成占位图，不是板端真实采集，仅用于工具测试 |
| 桌面截图 / IDE 截图 | 非相机原始数据，禁止作为样本 |
| NEU-DET、DAGM、MVTec、Severstal 等公开缺陷集 | 未获 Lead 批准、未登记许可；当前不混入 |
| 连续帧 / 连拍 | 不能作为最终数据集；本批全部 `trigger=false` |
| `k230/datasets/raw/stain_good/` | 10 张与 crack_good 逐字节相同，错误拷贝，已排除 |

## 5. 许可与再分发

- 这 80 张图片由用户提供，仅限本项目内部使用（`user-provided-internal-use`）。
- 图片本身 **不提交到 Git**（`.gitignore` 排除 `dataset/**/images/*.png|jpg` 等）；
  仓库只保留 manifest、SHA-256、划分和标签。
- 若未来需要公开数据集或对外发布图片，必须先确认许可并获得 Lead 批准，再更新本文件。

## 6. 变更记录

| 日期 | 变更 | 证据 |
| --- | --- | --- |
| 2026-11-30 | 首次登记 20 张 K230 手动采集图（scratch 10 / good 10，v0） | `scratch_good_v0.csv` |
| 2026-11-30 | 登记用户新交付 80 张；去重后采用 68 张（v1）；排除 10 张 stain_good 错拷与 2 张 stain 重复帧 | `k230_80_v1.csv`、`excluded_v1.csv`、`split_manifest.json` |
| 2026-11-30 | manifest 增加 `split`/`label_status`（64 unlabelled、4 uncertain）；生成标注队列与 LabelImg 模板；good 来源改指统一目录并保留 `derived_from` | `k230_80_v1.csv`、`annotation_queue.csv`、`labelimg/` |