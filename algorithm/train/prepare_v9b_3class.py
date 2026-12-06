"""Build v9b: 3-class, new 180 split 8:1:1, good hard negatives oversampled 2x."""
from __future__ import annotations

import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "algorithm/artifacts/full_v9_3class_dataset"
NEW = ROOT / "k230/datasets/raw/v2_20261203_review"
DST = ROOT / "algorithm/artifacts/full_v9b_3class_dataset"
SEED = 20261203


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    for split in ("train", "val", "test"):
        (DST / "images" / split).mkdir(parents=True)
        (DST / "labels" / split).mkdir(parents=True)

    # old train/val/test are kept for continuity
    for split in ("train", "val", "test"):
        for img in (OLD / "images" / split).glob("*"):
            if img.is_file():
                shutil.copy2(img, DST / "images" / split / img.name)
        for lbl in (OLD / "labels" / split).glob("*.txt"):
            shutil.copy2(lbl, DST / "labels" / split / lbl.name)

    groups = defaultdict(list)
    for img in sorted((NEW / "images").glob("*.jpg")):
        groups[img.name.split("_")[0]].append(img)
    rng = random.Random(SEED)
    split_count = Counter()
    for key, imgs in groups.items():
        rng.shuffle(imgs)
        n = len(imgs)
        n_val = max(1, round(n * 0.1))
        n_test = max(1, round(n * 0.1))
        n_train = n - n_val - n_test
        parts = {"train": imgs[:n_train], "val": imgs[n_train:n_train + n_val], "test": imgs[n_train + n_val:]}
        for split, files in parts.items():
            for img in files:
                lbl = NEW / "labels" / (img.stem + ".txt")
                shutil.copy2(img, DST / "images" / split / img.name)
                (DST / "labels" / split / (img.stem + ".txt")).write_text(
                    lbl.read_text(encoding="utf-8") if lbl.exists() else "", encoding="utf-8")
                split_count[(split, key)] += 1

    # hard negative oversampling: duplicate train good twice
    good_train = sorted((DST / "images/train").glob("good_*.jpg"))
    for i, img in enumerate(good_train, 1):
        for k in (2, 3):
            dst = DST / "images/train" / f"{img.stem}_hn{k}.jpg"
            shutil.copy2(img, dst)
            (DST / "labels/train" / f"{dst.stem}.txt").write_text("", encoding="utf-8")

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
        "new_split": {f"{k[0]}/{k[1]}": v for k, v in sorted(split_count.items())},
        "hard_negative_train": len(good_train),
        "hard_negative_copies": len(good_train) * 2,
    }
    (ROOT / "docs/algorithm/evidence/v9b_3class_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("WROTE", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())