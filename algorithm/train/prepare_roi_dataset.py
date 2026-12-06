"""Build a 400x300 ROI YOLO dataset matching K230 T13 inference.

T08 trained on full 640x480 images, while T13 infers on a centered 400x300
crop.  This builder creates the same crop for training/val/test and transforms
YOLO boxes accordingly.  It also adds hard negatives captured from the real
K230 at the same 400x300 size (good sample, empty labels) to train only.

Source images are never modified.  Output is a new staging dataset.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from PIL import Image

CLASS_NAMES = ("scratch", "dent", "crack", "stain")
SPLITS = ("train", "val", "test")
CROP_W, CROP_H = 400, 300
SRC_W, SRC_H = 640, 480
X0, Y0 = (SRC_W - CROP_W) // 2, (SRC_H - CROP_H) // 2


def transform_label(src: Path, dst: Path) -> int:
    boxes = 0
    out_lines: list[str] = []
    for line in src.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            raise SystemExit(f"bad label line in {src}: {line!r}")
        cls = int(parts[0])
        cx, cy, w, h = (float(v) for v in parts[1:])
        x1 = cx * SRC_W - w * SRC_W / 2 - X0
        y1 = cy * SRC_H - h * SRC_H / 2 - Y0
        x2 = cx * SRC_W + w * SRC_W / 2 - X0
        y2 = cy * SRC_H + h * SRC_H / 2 - Y0
        x1, x2 = max(0.0, x1), min(float(CROP_W), x2)
        y1, y2 = max(0.0, y1), min(float(CROP_H), y2)
        bw, bh = x2 - x1, y2 - y1
        if bw <= 1.0 or bh <= 1.0:
            continue
        ncx = (x1 + x2) / 2 / CROP_W
        ncy = (y1 + y2) / 2 / CROP_H
        nw = bw / CROP_W
        nh = bh / CROP_H
        out_lines.append(f"{cls} {ncx:.6f} {ncy:.6f} {nw:.6f} {nh:.6f}")
        boxes += 1
    dst.write_text("\n".join(out_lines) + ("\n" if out_lines else ""), encoding="utf-8")
    return boxes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    out = (args.out or root / "algorithm/artifacts/roi_v2_dataset").resolve()
    src_images = root / "dataset/raw/k230_ov5647/v1_20261130/images"
    src_labels = root / "dataset/raw/k230_ov5647/v1_20261130/labels"
    hard = root / "dataset/raw/k230_ov5647/v1_20261130/hard_negatives"

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    stats: dict[str, dict[str, int]] = {}
    for split in SPLITS:
        names = [Path(line.strip()).name for line in (root / f"dataset/splits/{split}.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
        boxes = 0
        for name in names:
            img = Image.open(src_images / name).convert("RGB")
            if img.size != (SRC_W, SRC_H):
                raise SystemExit(f"unexpected source size {img.size} for {name}")
            crop = img.crop((X0, Y0, X0 + CROP_W, Y0 + CROP_H))
            crop.save(out / "images" / split / name)
            boxes += transform_label(src_labels / (Path(name).stem + ".txt"), out / "labels" / split / (Path(name).stem + ".txt"))
        stats[split] = {"images": len(names), "boxes": boxes}

    # Hard negatives: already 400x300, good-only, train split.
    hard_count = 0
    if hard.is_dir():
        for img_path in sorted(hard.glob("*.jpg")):
            with Image.open(img_path) as im:
                if im.size != (CROP_W, CROP_H):
                    continue
            name = "hardneg_" + img_path.stem + ".png"
            Image.open(img_path).convert("RGB").save(out / "images/train" / name)
            (out / "labels/train" / (Path(name).stem + ".txt")).write_text("", encoding="utf-8")
            hard_count += 1
    stats["train"]["images"] += hard_count

    data_yaml = out / "data.yaml"
    lines = [f"path: {out.as_posix()}", "train: images/train", "val: images/val", "test: images/test", "nc: 4", "names:"]
    lines += [f"  {i}: {name}" for i, name in enumerate(CLASS_NAMES)]
    data_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {"output": str(out), "crop": [CROP_W, CROP_H], "offset": [X0, Y0], "splits": stats, "hard_negatives_train": hard_count}
    (out / "dataset_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())