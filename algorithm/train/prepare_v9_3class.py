"""Build v9 3-class dataset from v8 3-class + human-reviewed v2 labels."""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "algorithm/artifacts/full_v8_3class_dataset"
REVIEW = ROOT / "k230/datasets/raw/v2_20261203_review"
DST = ROOT / "algorithm/artifacts/full_v9_3class_dataset"


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    for split in ("train", "val", "test"):
        (DST / "images" / split).mkdir(parents=True)
        (DST / "labels" / split).mkdir(parents=True)
        for img in (OLD / "images" / split).glob("*"):
            if img.is_file():
                shutil.copy2(img, DST / "images" / split / img.name)
        for lbl in (OLD / "labels" / split).glob("*.txt"):
            shutil.copy2(lbl, DST / "labels" / split / lbl.name)

    counts = Counter()
    for img in sorted((REVIEW / "images").glob("*.jpg")):
        lbl = REVIEW / "labels" / (img.stem + ".txt")
        text = lbl.read_text(encoding="utf-8") if lbl.exists() else ""
        (DST / "labels" / "train" / (img.stem + ".txt")).write_text(text, encoding="utf-8")
        shutil.copy2(img, DST / "images" / "train" / img.name)
        for line in text.splitlines():
            parts = line.split()
            if not parts:
                continue
            counts[int(parts[0])] += 1

    data = {
        "path": str(DST),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {0: "scratch", 1: "dent", 2: "stain"},
    }
    (DST / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    summary = {
        "train": len(list((DST / "images/train").glob("*"))),
        "val": len(list((DST / "images/val").glob("*"))),
        "test": len(list((DST / "images/test").glob("*"))),
        "new_boxes": dict(counts),
    }
    (ROOT / "docs/algorithm/evidence/v9_3class_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("WROTE", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())