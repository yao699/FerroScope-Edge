"""Build a new 3-class dataset (scratch/dent/stain) by merging crack into scratch.

This is a v8 branch.  It does not mutate v4/v6/v7.  The source is full_v6_dataset
(4 classes).  Crack boxes (class 2) are relabelled as scratch (class 0), and
stain boxes (class 3) become class 2.  The resulting dataset has no crack class;
the model cannot output crack.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

CLASS_NAMES = ("scratch", "dent", "stain")
SPLITS = ("train", "val", "test")
CRACK_OLD = 2
SCRATCH_NEW = 0
STAIN_OLD = 3
STAIN_NEW = 2


def remap_label(text: str) -> tuple[str, int, int]:
    kept: list[str] = []
    merged = 0
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 5:
            continue
        cls = int(float(parts[0]))
        if cls == CRACK_OLD:
            cls = SCRATCH_NEW
            merged += 1
        elif cls == STAIN_OLD:
            cls = STAIN_NEW
        kept.append(" ".join([str(cls), *parts[1:]]))
    return ("\n".join(kept) + ("\n" if kept else ""), len(kept), merged)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--src", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    src = (args.src or root / "algorithm/artifacts/full_v6_dataset").resolve()
    out = (args.out or root / "algorithm/artifacts/full_v8_3class_dataset").resolve()

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    stats: dict[str, dict[str, int]] = {}
    for split in SPLITS:
        images = sorted((src / "images" / split).glob("*"))
        n_images = 0
        n_boxes = 0
        n_merged = 0
        for img in images:
            label = src / "labels" / split / (img.stem + ".txt")
            text = label.read_text(encoding="utf-8") if label.exists() else ""
            new_text, boxes, merged = remap_label(text)
            shutil.copy2(img, out / "images" / split / img.name)
            (out / "labels" / split / (img.stem + ".txt")).write_text(new_text, encoding="utf-8")
            n_images += 1
            n_boxes += boxes
            n_merged += merged
        stats[split] = {"images": n_images, "boxes": n_boxes, "crack_merged_to_scratch": n_merged}

    data_yaml = out / "data.yaml"
    lines = [
        f"path: {out.as_posix()}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "nc: 3",
        "names:",
    ]
    lines += [f"  {i}: {name}" for i, name in enumerate(CLASS_NAMES)]
    data_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {
        "output": str(out),
        "source": str(src),
        "classes": list(CLASS_NAMES),
        "merge": "crack (class 2) -> scratch (class 0); stain 3 -> 2",
        "splits": stats,
        "note": "v8 independent 3-class branch; no crack output; v4/v6/v7 untouched",
    }
    (out / "dataset_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())