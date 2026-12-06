# LabelImg YOLO 模板

类别顺序固定为 `scratch,dent,crack,stain`，与 `classes.txt` 和
`dataset.yaml` 的 `names` 一致；`good` 不是画框类别。

## 使用

1. LabelImg 选择 **YOLO** 格式，打开 `dataset/raw/k230_ov5647/v1_20261130/images/`；
2. 按 `annotation_queue.csv` 顺序标注，`priority=review` 的先人工裁决；
3. 只画真实缺陷的外接框，不画整图框、不画空框；
4. `label_status=unlabelled/uncertain` 的图不要生成空 `.txt` 冒充负样本；
5. 完成后运行 `algorithm/scripts/annotate_yolo.py --check`，再由复核人
   把状态改为 `reviewed`/`negative` 并写 `manifests/uncertain.csv`。

## 当前批次

- 68 张，640×480；`scratch_004` 与红点图（`good_scratch_006/009/010`）为
  `uncertain`，先裁决再画框；
- 本目录只是模板，不包含任何人工标签，也没有空标签负样本。
