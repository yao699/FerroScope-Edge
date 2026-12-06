# T49 标注规范与标签 QA 工具

- 日期：2026-11-30
- Agent：algorithm_agent
- 时间盒：30 分钟（实际约 2 分钟，未超时）
- 状态：**IMPLEMENTED / 未执行任何实际标注**；T47 仍 **BLOCKED**

## 1. Preflight

| 检查项 | 结果 |
| --- | --- |
| 任务板 | t49 已认领（attempt `dd591739-1d5a-4b74-a89d-914381733689`）；T47 为 BLOCKED，T08 已被 Lead 停止 |
| 现有成果 | `dataset/ANNOTATION_GUIDE.md` 已有四类定义/框规则；`algorithm/scripts/annotate_yolo.py` 已有 `CLASS_NAMES`、`parse_label_line`、`label_path_for`、空标签语义；`validate_dataset.py` 面向 split/数据集，不是单图标签 QA |
| 复用判断 | **复用** `annotate_yolo.parse_label_line` 做坐标/类别解析，避免第二套 YOLO 语义；新增独立只读 QA 层做一一对应、孤儿标签、空标签策略、重复框、整图框、图像尺寸检查。未改 `dataset/**`、未改 `k230/**` |
| 范围确认 | 只写 `docs/algorithm/**`、`algorithm/scripts/**`、`algorithm/tests/**`；不生成标签、不生成 `dataset.yaml`、不训练、不 commit |

## 2. 交付物

| 文件 | 说明 |
| --- | --- |
| `docs/algorithm/annotation_guide.md` | 四类边界、典型/非典型示例、YOLO 框规则、`uncertain` 裁决流程、good 空标签策略、禁止事项、QA 门禁 |
| `algorithm/scripts/validate_labels.py` | 只读 QA：图/标签一一对应、类别 id、归一化/越界、空文件、重复框、整图框、极小框、图像尺寸；输出 JSON/Markdown；exit 0/1/2 |
| `algorithm/tests/test_validate_labels.py` | 14 个单测，覆盖缺标签、孤儿标签、类别错、越界、空标签、good 放行、重复框、整图框、极小框、尺寸、JSON/Markdown、只读性、CLI 路径错误 |

## 3. 规范要点（详见交付文档）

- 类别顺序固定 `0 scratch / 1 dent / 2 crack / 3 stain`；`good` 不是类别 id。
- 框紧贴可见轮廓；贴边裁到边界；遮挡只标可见部分；极小缺陷 <4 px 不标；相邻独立缺陷分别成框；反光/污渍混淆进 `uncertain`。
- `scratch_004`、`good_scratch_006/009/010` 只给裁决流程，**未代替用户裁决**；`uncertain.csv` 仍为 pending。
- 空 `.txt` 只能表示“人工已确认 good 负样本”；未标注图必须没有 `.txt`，不能拿空文件凑负样本。
- 禁止整图框、空框、模型预标注直接当人工真值、复制标签、合成图补数。
- QA 必须 0 error，且 `annotate_yolo.py --check` exit 0，才可能进入 T47 讨论。

## 4. 执行命令与结果

```text
algorithm\.venv\Scripts\python.exe -m pytest algorithm/tests/test_validate_labels.py -q
EXIT=0
14 passed in 1.27s
```

```text
algorithm\.venv\Scripts\python.exe -m pytest algorithm/tests -q
EXIT=0
52 passed in 3.71s
```

真实 68 张图、空标签目录：

```text
algorithm\.venv\Scripts\python.exe algorithm/scripts/validate_labels.py ^
  --images dataset/raw/k230_ov5647/v1_20261130/images ^
  --labels dataset/raw/k230_ov5647/v1_20261130/labels ^
  --expect-size 640x480 ^
  --json %TEMP%\t49_labels.json --markdown %TEMP%\t49_labels.md

EXIT=1
images=68 labels=0 empty=0 boxes=0 errors=68 warnings=0 ok=False
issues: label_missing 68
```

- 该 exit 1 是**预期失败**，证明工具能对“未标注/空标签”报错，不是缺陷。
- `annotate_yolo.py --check` 对同一批仍会 exit 1（68 unlabelled）；本次未重复运行。
- 只读性：运行前后 `dataset/manifests/k230_80_v1.csv` SHA-256 均为
  `668dbcc799c1a10ce316ad60893464df64132967faae19135f6e6624374435a5`；
  `dataset/dataset.yaml`、`dataset/stats.json` 均不存在；dataset 下标签文件仍为
  10 个历史空文件、非空 0。
- 未生成任何图片、标签、`dataset.yaml`、模型或指标。

## 5. 结论

- 规范可执行：用户可按 `annotation_guide.md` 直接标注；不确定项与 good 策略已写清。
- QA 工具可对空标签/假标签报错：默认 `--empty-policy error`，实测 68 张全缺标签 exit 1。
- **未执行标注**，未生成假框，未修改 `dataset/manifests` 或原始图。
- **T47 仍 BLOCKED**：缺 68 张人工框、4 个 uncertain 裁决、stain 补 2 张、
  `trigger=true` 或 Lead 例外、按 sample/批次整组划分。

## 6. 阻塞与下一步

- 等用户回来按规范完成人工标注（或提供标注文件），并裁决 4 个 uncertain。
- 标注完成后先跑 `validate_labels.py` 与 `annotate_yolo.py --check`，两者均 exit 0 再讨论 T47。
- 本任务不 commit；由 Lead 验收后统一提交。