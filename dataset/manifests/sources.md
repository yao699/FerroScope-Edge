# 数据来源登记（dataset/manifests/sources.md）

> 维护：algorithm_agent　｜　更新：2026-11-30　｜　对应清单：`scratch_good_v0.csv`

本文件登记进入 `dataset/` 的每一个数据来源。没有登记的来源不得进入训练/验证/测试。
公开数据只有在 Lead 明确批准、且许可允许再分发时才可加入；当前 **没有任何公开数据**。

## 来源表

| source_id | 类型 | URL | license | license_url | downloaded_at | 原始 SHA-256 | 本地路径 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `k230_manual_20261129_30` | K230 OV5647 自采 | 无（用户直接提供） | `user-provided-internal-use` | 无 | 2026-11-29 / 2026-11-30 | 20 个文件各自独立，逐行记录在 `scratch_good_v0.csv` 的 `sha256` 列 | `k230/datasets/raw/scratch/`、`k230/datasets/raw/good/` | 640×480 PNG；手持拍摄；非光电触发；`batch=20261129_30_manual` |

## 未使用来源（明确排除）

| 来源 | 排除原因 |
| --- | --- |
| `k230/camera_lcd/tests/offline_sim/*.jpg` | 离线合成占位图，不是板端真实采集，仅用于工具测试 |
| 桌面截图 / IDE 截图 | 非相机原始数据，禁止作为样本 |
| NEU-DET、DAGM、MVTec、Severstal 等公开缺陷集 | 未获 Lead 批准、未登记许可；当前不混入 |
| 连续帧 / 连拍 | 不能作为最终数据集；如需保留只能放 `dataset/raw/non_trigger/` 并标 `trigger=false` |

## 许可与再分发

- 这 20 张图片由用户提供，仅限本项目内部使用（`user-provided-internal-use`）。
- 图片本身 **不提交到 Git**（`.gitignore` 排除 `dataset/**/images/*.png|jpg` 等）；仓库只保留
  manifest、SHA-256、划分和标签。
- 若未来需要公开数据集或对外发布图片，必须先确认许可并获得 Lead 批准，再更新本文件。

## 变更记录

| 日期 | 变更 | 证据 |
| --- | --- | --- |
| 2026-11-30 | 首次登记 20 张 K230 手动采集图（scratch 10 / good 10） | `scratch_good_v0.csv`、`splits/split_manifest.json` |