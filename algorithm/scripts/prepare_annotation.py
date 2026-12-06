#!/usr/bin/env python3
"""Add split/label_status to a manifest and create an annotation queue.

T07 uses this after ``split_manifest.py``: the split is decided while every
image is still unlabelled, then annotators work through a deterministic queue.
It deliberately does **not** create any YOLO label file.  An empty label means
"verified negative" only after human review; before that the image status is
``unlabelled`` (or ``uncertain`` for flagged images).

Outputs:

* enriched manifest with ``split`` and ``label_status`` columns;
* ``annotation_queue.csv`` ordered by class, split and file;
* ``labelimg/classes.txt`` (four defect classes, no ``good`` box class);
* ``labelimg/README.md`` with import/export instructions.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Iterable, Sequence

CLASS_NAMES: tuple[str, ...] = ("scratch", "dent", "crack", "stain")
NEGATIVE_CLASS = "good"
ALLOWED_CLASSES: tuple[str, ...] = CLASS_NAMES + (NEGATIVE_CLASS,)
SPLITS: tuple[str, ...] = ("train", "val", "test")
SPLIT_ORDER = {split: index for index, split in enumerate(SPLITS)}
QUEUE_FIELDS = (
    "order", "file", "class", "split", "label_status", "priority",
    "image_path", "notes",
)
UNCERTAIN_STATUS = "uncertain"
UNLABELLED_STATUS = "unlabelled"


class PrepareError(ValueError):
    """Raised when the manifest/assignment inputs cannot be merged safely."""


def load_manifest(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        raise PrepareError(f"manifest not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        if "file" not in fields or "class" not in fields:
            raise PrepareError("manifest must contain file,class columns")
        rows = [
            {key: (value or "").strip() for key, value in raw.items()}
            for raw in reader
        ]
    if not rows:
        raise PrepareError(f"manifest has no rows: {path}")
    files = [row["file"] for row in rows]
    if len(files) != len(set(files)):
        raise PrepareError("manifest contains duplicate file values")
    return fields, rows


def load_assignments(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise PrepareError(f"assignments not found: {path}")
    mapping: dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for line_no, row in enumerate(csv.DictReader(handle), 2):
            file_name = (row.get("file") or "").strip()
            split = (row.get("split") or "").strip()
            if not file_name or split not in SPLITS:
                raise PrepareError(f"{path}:{line_no}: bad file/split")
            if file_name in mapping:
                raise PrepareError(f"{path}:{line_no}: duplicate assignment {file_name}")
            mapping[file_name] = split
    if not mapping:
        raise PrepareError(f"assignments has no rows: {path}")
    return mapping


def enrich_rows(
    rows: Iterable[dict[str, str]],
    assignments: dict[str, str],
    uncertain: Iterable[str] = (),
) -> list[dict[str, str]]:
    rows = list(rows)
    uncertain_set = set(uncertain)
    unknown_uncertain = sorted(uncertain_set - {row["file"] for row in rows})
    if unknown_uncertain:
        raise PrepareError(f"uncertain files not in manifest: {unknown_uncertain}")
    missing = sorted({row["file"] for row in rows} - set(assignments))
    if missing:
        raise PrepareError(f"files missing from assignments: {missing}")
    extra = sorted(set(assignments) - {row["file"] for row in rows})
    if extra:
        raise PrepareError(f"assignments not in manifest: {extra}")
    for row in rows:
        cls = row["class"]
        if cls not in ALLOWED_CLASSES:
            raise PrepareError(f"invalid class {cls!r} for {row['file']}")
        row["split"] = assignments[row["file"]]
        row["label_status"] = (
            UNCERTAIN_STATUS if row["file"] in uncertain_set else UNLABELLED_STATUS
        )
    return rows


def _fields_with(fields: list[str], inserts: Sequence[str]) -> list[str]:
    out = list(fields)
    for name in inserts:
        if name not in out:
            out.append(name)
    return out


def write_enriched_manifest(rows: Sequence[dict[str, str]], fields: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out_fields = _fields_with(fields, ("split", "label_status"))
    for row in rows:
        row.setdefault("split", "")
        row.setdefault("label_status", "")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=out_fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in out_fields})


def sort_queue(rows: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    class_order = {cls: index for index, cls in enumerate(ALLOWED_CLASSES)}

    def key(row: dict[str, str]):
        return (
            class_order[row["class"]],
            SPLIT_ORDER.get(row["split"], len(SPLITS)),
            row["file"],
        )

    return sorted(rows, key=key)


def write_queue(
    rows: Sequence[dict[str, str]],
    path: Path,
    image_root: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=QUEUE_FIELDS, lineterminator="\n")
        writer.writeheader()
        for order, row in enumerate(sort_queue(rows), 1):
            writer.writerow(
                {
                    "order": order,
                    "file": row["file"],
                    "class": row["class"],
                    "split": row["split"],
                    "label_status": row["label_status"],
                    "priority": "review" if row["label_status"] == UNCERTAIN_STATUS else "normal",
                    "image_path": f"{image_root.rstrip('/')}/{row['file']}",
                    "notes": row.get("notes", ""),
                }
            )


def write_labelimg(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "classes.txt").write_text(
        "".join(name + "\n" for name in CLASS_NAMES), encoding="utf-8"
    )
    (directory / "README.md").write_text(
        "# LabelImg YOLO 模板\n\n"
        "类别顺序固定为 `scratch,dent,crack,stain`，与 `classes.txt` 和\n"
        "`dataset.yaml` 的 `names` 一致；`good` 不是画框类别。\n\n"
        "## 使用\n\n"
        "1. LabelImg 选择 **YOLO** 格式，打开 `dataset/raw/k230_ov5647/v1_20261130/images/`；\n"
        "2. 按 `annotation_queue.csv` 顺序标注，`priority=review` 的先人工裁决；\n"
        "3. 只画真实缺陷的外接框，不画整图框、不画空框；\n"
        "4. `label_status=unlabelled/uncertain` 的图不要生成空 `.txt` 冒充负样本；\n"
        "5. 完成后运行 `algorithm/scripts/annotate_yolo.py --check`，再由复核人\n"
        "   把状态改为 `reviewed`/`negative` 并写 `manifests/uncertain.csv`。\n\n"
        "## 当前批次\n\n"
        "- 68 张，640×480；`scratch_004` 与红点图（`good_scratch_006/009/010`）为\n"
        "  `uncertain`，先裁决再画框；\n"
        "- 本目录只是模板，不包含任何人工标签，也没有空标签负样本。\n",
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--assignments", type=Path, required=True)
    parser.add_argument("--out-manifest", type=Path, required=True)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--labelimg-dir", type=Path, required=True)
    parser.add_argument("--image-root", default="dataset/raw/k230_ov5647/v1_20261130/images")
    parser.add_argument("--uncertain", default="", help="comma-separated file names")
    return parser


def prepare(
    manifest: Path,
    assignments: Path,
    out_manifest: Path,
    queue: Path,
    labelimg_dir: Path,
    image_root: str = "dataset/raw/k230_ov5647/v1_20261130/images",
    uncertain: Iterable[str] = (),
) -> dict:
    fields, rows = load_manifest(manifest)
    mapping = load_assignments(assignments)
    rows = enrich_rows(rows, mapping, uncertain)
    write_enriched_manifest(rows, fields, out_manifest)
    write_queue(rows, queue, image_root)
    write_labelimg(labelimg_dir)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["label_status"]] = counts.get(row["label_status"], 0) + 1
    return {"images": len(rows), "label_status": counts, "splits": {
        split: sum(1 for row in rows if row["split"] == split) for split in SPLITS
    }}


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    uncertain = [name.strip() for name in args.uncertain.split(",") if name.strip()]
    try:
        summary = prepare(
            args.manifest, args.assignments, args.out_manifest, args.queue,
            args.labelimg_dir, args.image_root, uncertain,
        )
    except PrepareError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    import json

    print(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())