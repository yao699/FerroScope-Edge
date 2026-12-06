"""Evaluate v9 3-class model: test mAP + good/clean/class folders."""
from __future__ import annotations

import json
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "algorithm/train/runs/t08_full_v9_3class_e60/weights/best.pt"
DATA = ROOT / "algorithm/artifacts/full_v9_3class_dataset/data.yaml"
OUT = ROOT / "docs/algorithm/evidence/t08_full_v9_3class_eval.json"
CLASSES = ["scratch", "dent", "stain"]


def count_folder(model, folder: Path, conf=0.25):
    boxes = 0
    images_with = 0
    counts = {c: 0 for c in CLASSES}
    for img in sorted(folder.glob("*.jpg")) + sorted(folder.glob("*.png")):
        res = model.predict(str(img), imgsz=320, conf=conf, verbose=False)[0]
        n = 0 if res.boxes is None else len(res.boxes)
        boxes += n
        images_with += int(n > 0)
        if res.boxes is not None:
            for c in res.boxes.cls.tolist():
                counts[CLASSES[int(c)]] += 1
    return {"boxes": boxes, "images_with_boxes": images_with, "class_counts": counts}


def main() -> int:
    model = YOLO(str(WEIGHTS))
    metrics = model.val(data=str(DATA), split="test", imgsz=320, verbose=False)
    names = model.names
    per_class = {}
    for i, name in names.items():
        per_class[name] = {
            "p": float(metrics.box.p[i]),
            "r": float(metrics.box.r[i]),
            "map50": float(metrics.box.ap50[i]),
            "map50_95": float(metrics.box.ap[i]),
        }
    raw = ROOT / "k230/datasets/raw"
    out = {
        "test": {
            "map50": float(metrics.box.map50),
            "map50_95": float(metrics.box.map),
            "per_class": per_class,
        },
        "good": count_folder(model, raw / "v2_20261203_review/good"),
        "clean": count_folder(model, raw / "v1_20261130/hard_negatives_clean"),
        "scratch_folder": count_folder(model, raw / "v2_20261203_review/scratch"),
        "dent_folder": count_folder(model, raw / "v2_20261203_review/dent"),
        "stain_folder": count_folder(model, raw / "v2_20261203_review/stain"),
    }
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print("WROTE", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())