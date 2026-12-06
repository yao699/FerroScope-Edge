"""Build v9 4-channel no-crack dataset from v6 + new v2 K230 images.

New v2 images are pseudo-labelled by the v4 4-class model with class-specific
filtering (scratch+dent+stain only; crack boxes are mapped to scratch).  Good
images get empty labels.  The pseudo labels are a bootstrap, not human boxes.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import yaml
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "algorithm/artifacts/full_v6_dataset"
NEW = ROOT / "k230/datasets/raw/v2_20261203"
DST = ROOT / "algorithm/artifacts/full_v9_4class_dataset"
V4 = ROOT / "algorithm/train/runs/t08_full_v4_e120/weights/best.pt"
EXPECTED = {"scratch": {0, 2}, "dent": {1}, "stain": {3}}
OUT_LABEL = {"scratch": 0, "dent": 1, "stain": 3}


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def convert_old_label(text: str) -> str:
    """v6 4-class -> v9 4-class: crack->scratch, duplicate scratch into class 2."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        cls = int(parts[0])
        rest = " ".join(parts[1:])
        if cls == 2:          # crack -> scratch
            cls = 0
        if cls == 0:          # scratch: keep 0 + duplicate as 2
            out.append(f"0 {rest}")
            out.append(f"2 {rest}")
        elif cls in (1, 3):
            out.append(f"{cls} {rest}")
    return "\n".join(out) + ("\n" if out else "")


def write_label(path: Path, boxes: list[tuple[int, float, float, float, float]]) -> None:
    text = "".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in boxes)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    for split in ("train", "val", "test"):
        ensure_dir(DST / "images" / split)
        ensure_dir(DST / "labels" / split)

    # Old v6 train/val/test: convert labels and copy.
    for split in ("train", "val", "test"):
        for img in (OLD / "images" / split).glob("*"):
            if not img.is_file():
                continue
            shutil.copy2(img, DST / "images" / split / img.name)
        for lbl in (OLD / "labels" / split).glob("*.txt"):
            (DST / "labels" / split / lbl.name).write_text(
                convert_old_label(lbl.read_text(encoding="utf-8")), encoding="utf-8")

    # New v2 images: pseudo-label with v4, class-specific filter, all train.
    model = YOLO(str(V4))
    summary = Counter()
    pseudo_images = 0
    with_boxes = 0
    for cls_name, expected in EXPECTED.items():
        files = sorted((NEW / cls_name).glob("*.jpg"))
        results = model.predict(
            source=[str(p) for p in files], imgsz=320, conf=0.15, iou=0.6,
            max_det=10, device=0, verbose=False,
        )
        for path, r in zip(files, results):
            boxes = []
            if r.boxes is not None:
                xywhn = r.boxes.xywhn.cpu().numpy()
                clss = r.boxes.cls.cpu().numpy().astype(int)
                for (x, y, w, h), c in zip(xywhn, clss):
                    if int(c) not in expected:
                        continue
                    boxes.append((OUT_LABEL[cls_name], float(x), float(y), float(w), float(h)))
                    summary[cls_name] += 1
            # duplicate scratch into class 2
            if cls_name == "scratch":
                boxes = boxes + [(2, x, y, w, h) for _, x, y, w, h in boxes]
            with_boxes += 1 if boxes else 0
            pseudo_images += 1
            write_label(DST / "labels" / "train" / (path.stem + ".txt"), boxes)
            shutil.copy2(path, DST / "images" / "train" / path.name)

    for path in sorted((NEW / "good").glob("*.jpg")):
        (DST / "labels" / "train" / (path.stem + ".txt")).write_text("", encoding="utf-8")
        shutil.copy2(path, DST / "images" / "train" / path.name)
        pseudo_images += 1

    data = {
        "path": str(DST),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {0: "scratch", 1: "dent", 2: "scratch_alt", 3: "stain"},
    }
    (DST / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    summary_out = {
        "pseudo_images": pseudo_images,
        "pseudo_images_with_boxes": with_boxes,
        "boxes": dict(summary),
        "note": "v4 pseudo-labels, class-filtered; good empty; scratch duplicated to class 2",
    }
    (ROOT / "docs/algorithm/evidence/v9_pseudo_summary.json").write_text(
        json.dumps(summary_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary_out, indent=2, ensure_ascii=False))
    print("WROTE", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())