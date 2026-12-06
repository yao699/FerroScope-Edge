"""Build a 3-class full-frame YOLO dataset (scratch/dent/stain).

This is an independent v7 branch. It never mutates the v4/v6 baselines or the
source dataset. Crack images are excluded entirely; remaining stain labels are
remapped from class 3 to class 2.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

CLASS_NAMES = ("scratch", "dent", "stain")
SPLITS = ("train", "val", "test")
REMOVE_CLASS = 2  # crack in the 4-class source
STAIN_OLD = 3
STAIN_NEW = 2


def remap_label(text: str) -> tuple[str, int, bool]:
    """Return (new_text, kept_boxes, has_removed_class)."""
    kept: list[str] = []
    has_removed = False
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 5:
            continue
        cls = int(float(parts[0]))
        if cls == REMOVE_CLASS:
            has_removed = True
            continue
        if cls == STAIN_OLD:
            cls = STAIN_NEW
        kept.append(" ".join([str(cls), *parts[1:]]))
    return ("\n".join(kept) + ("\n" if kept else ""), len(kept), has_removed)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--src", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    src = (args.src or root / "algorithm/artifacts/full_v6_dataset").resolve()
    out = (args.out or root / "algorithm/artifacts/full_v7_3class_dataset").resolve()

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    stats: dict[str, dict[str, int]] = {}
    removed_by_split: dict[str, int] = {}
    for split in SPLITS:
        images = sorted((src / "images" / split).glob("*"))
        kept_images = 0
        kept_boxes = 0
        removed_images = 0
        for img in images:
            label = src / "labels" / split / (img.stem + ".txt")
            text = label.read_text(encoding="utf-8") if label.exists() else ""
            new_text, n_boxes, has_removed = remap_label(text)
            if has_removed:
                removed_images += 1
                continue
            shutil.copy2(img, out / "images" / split / img.name)
            (out / "labels" / split / (img.stem + ".txt")).write_text(new_text, encoding="utf-8")
            kept_images += 1
            kept_boxes += n_boxes
        stats[split] = {"images": kept_images, "boxes": kept_boxes}
        removed_by_split[split] = removed_images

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
        "removed_class": "crack (source class 2)",
        "stain_remap": "3 -> 2",
        "splits": stats,
        "removed_images": removed_by_split,
        "note": "v7 independent 3-class branch; v4/v6 baselines untouched",
    }
    (out / "dataset_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())