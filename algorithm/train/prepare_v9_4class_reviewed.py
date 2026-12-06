"""Build v9 4-channel no-crack dataset from v6 + human-reviewed v2 labels.

Board-compatible classes: 0 scratch, 1 dent, 2 scratch_alt, 3 stain.
Every scratch box is duplicated into class 2, so the K230 head stays 4-channel
and no crack class exists.  v2 defect boxes are human-reviewed; good is empty.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "algorithm/artifacts/full_v6_dataset"
REVIEW = ROOT / "k230/datasets/raw/v2_20261203_review"
DST = ROOT / "algorithm/artifacts/full_v9_4class_dataset"


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def convert_old(text: str) -> str:
    out = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        cls = int(parts[0])
        rest = " ".join(parts[1:])
        if cls == 2:      # v6 crack -> scratch
            cls = 0
        if cls == 0:
            out.append(f"0 {rest}")
            out.append(f"2 {rest}")
        elif cls in (1, 3):
            out.append(f"{cls} {rest}")
    return "\n".join(out) + ("\n" if out else "")


def convert_new(text: str) -> str:
    out = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        cls = int(parts[0])
        rest = " ".join(parts[1:])
        if cls == 0:
            out.append(f"0 {rest}")
            out.append(f"2 {rest}")
        elif cls == 1:
            out.append(f"1 {rest}")
        elif cls == 2:
            out.append(f"3 {rest}")
    return "\n".join(out) + ("\n" if out else "")


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    for split in ("train", "val", "test"):
        ensure_dir(DST / "images" / split)
        ensure_dir(DST / "labels" / split)

    for split in ("train", "val", "test"):
        for img in (OLD / "images" / split).glob("*"):
            if img.is_file():
                shutil.copy2(img, DST / "images" / split / img.name)
        for lbl in (OLD / "labels" / split).glob("*.txt"):
            (DST / "labels" / split / lbl.name).write_text(convert_old(lbl.read_text(encoding="utf-8")), encoding="utf-8")

    counts = Counter()
    for img in sorted((REVIEW / "images").glob("*.jpg")):
        lbl = REVIEW / "labels" / (img.stem + ".txt")
        text = lbl.read_text(encoding="utf-8") if lbl.exists() else ""
        converted = convert_new(text)
        (DST / "labels" / "train" / (img.stem + ".txt")).write_text(converted, encoding="utf-8")
        shutil.copy2(img, DST / "images" / "train" / img.name)
        for line in converted.splitlines():
            counts[int(line.split()[0])] += 1

    data = {
        "path": str(DST),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {0: "scratch", 1: "dent", 2: "scratch_alt", 3: "stain"},
    }
    (DST / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    summary = {
        "train_images": len(list((DST / "images" / "train").glob("*"))),
        "val_images": len(list((DST / "images" / "val").glob("*"))),
        "test_images": len(list((DST / "images" / "test").glob("*"))),
        "new_label_boxes": dict(counts),
        "note": "new v2 labels human-reviewed; scratch duplicated 0->2; stain 2->3",
    }
    (ROOT / "docs/algorithm/evidence/v9_dataset_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("WROTE", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())