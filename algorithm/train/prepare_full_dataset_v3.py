"""Build full-frame 640x480 YOLO dataset v3 with hard negatives.

Uses the existing T08 split for 68 images, adds the two later stain images to
train, and appends the 10 real-good K230 frames (640x480, empty labels) to
train only.  Source files are copied, never modified.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from PIL import Image

CLASS_NAMES = ("scratch", "dent", "crack", "stain")
SPLITS = ("train", "val", "test")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    out = (args.out or root / "algorithm/artifacts/full_v3_dataset").resolve()
    src_images = root / "dataset/raw/k230_ov5647/v1_20261130/images"
    src_labels = root / "dataset/raw/k230_ov5647/v1_20261130/labels"
    hard_dir = root / "dataset/raw/k230_ov5647/v1_20261130/hard_negatives_640"

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    stats: dict[str, dict[str, int]] = {}
    for split in SPLITS:
        names = [Path(line.strip()).name for line in (root / f"dataset/splits/{split}.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
        if split == "train":
            for extra in ("stain_009.png", "stain_010.png"):
                if (src_images / extra).exists() and extra not in names:
                    names.append(extra)
        boxes = 0
        for name in names:
            shutil.copy2(src_images / name, out / "images" / split / name)
            label = src_labels / (Path(name).stem + ".txt")
            text = label.read_text(encoding="utf-8") if label.exists() else ""
            (out / "labels" / split / (Path(name).stem + ".txt")).write_text(text, encoding="utf-8")
            boxes += sum(1 for line in text.splitlines() if line.strip())
        stats[split] = {"images": len(names), "boxes": boxes}

    hard_count = 0
    for img_path in sorted(hard_dir.glob("*.jpg")):
        with Image.open(img_path) as im:
            if im.size != (640, 480):
                continue
        name = "hardneg_" + img_path.stem + ".jpg"
        shutil.copy2(img_path, out / "images/train" / name)
        (out / "labels/train" / (Path(name).stem + ".txt")).write_text("", encoding="utf-8")
        hard_count += 1
    stats["train"]["images"] += hard_count

    data_yaml = out / "data.yaml"
    lines = [f"path: {out.as_posix()}", "train: images/train", "val: images/val", "test: images/test", "nc: 4", "names:"]
    lines += [f"  {i}: {name}" for i, name in enumerate(CLASS_NAMES)]
    data_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {"output": str(out), "source_split": "dataset/splits/*.txt + 2 stain", "splits": stats, "hard_negatives_train": hard_count}
    (out / "dataset_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())