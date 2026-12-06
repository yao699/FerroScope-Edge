"""Create 3-class prelabels for the new v2 images, for human review.

scratch/dent <- v8 3-class model (scratch/dent/stain), conf 0.10
stain       <- v6 4-class model, class 3 only, conf 0.05
good        <- empty
Output is a LabelImg-ready review folder with 3 classes:
0 scratch, 1 dent, 2 stain.
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
NEW = ROOT / "k230/datasets/raw/v2_20261203"
REVIEW = ROOT / "k230/datasets/raw/v2_20261203_review"
V8 = ROOT / "algorithm/train/runs/t08_full_v8_3class_e60/weights/best.pt"
V6 = ROOT / "algorithm/train/runs/t08_full_v6_e120/weights/best.pt"
OUT_CLASS = {"scratch": 0, "dent": 1, "stain": 2}


def write_label(path: Path, boxes: list[tuple[int, float, float, float, float]]) -> None:
    path.write_text(
        "".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in boxes),
        encoding="utf-8",
    )


def main() -> int:
    if REVIEW.exists():
        shutil.rmtree(REVIEW)
    (REVIEW / "images").mkdir(parents=True)
    (REVIEW / "labels").mkdir(parents=True)

    v8 = YOLO(str(V8))
    v6 = YOLO(str(V6))
    summary = Counter()
    total_boxes = 0

    for cls_name in ("scratch", "dent", "stain", "good"):
        files = sorted((NEW / cls_name).glob("*.jpg"))
        boxes_by_file: dict[str, list[tuple[int, float, float, float, float]]] = {}
        if cls_name in ("scratch", "dent"):
            expected = 0 if cls_name == "scratch" else 1
            results = v8.predict(
                source=[str(p) for p in files], imgsz=320, conf=0.03, iou=0.6,
                max_det=5, device=0, verbose=False,
            )
            for path, r in zip(files, results):
                boxes = []
                if r.boxes is not None:
                    xywhn = r.boxes.xywhn.cpu().numpy()
                    clss = r.boxes.cls.cpu().numpy().astype(int)
                    for (x, y, w, h), c in zip(xywhn, clss):
                        if int(c) == expected:
                            boxes.append((OUT_CLASS[cls_name], float(x), float(y), float(w), float(h)))
                boxes_by_file[path.name] = boxes
        elif cls_name == "stain":
            results = v6.predict(
                source=[str(p) for p in files], imgsz=320, conf=0.03, iou=0.6,
                max_det=5, device=0, verbose=False,
            )
            for path, r in zip(files, results):
                boxes = []
                if r.boxes is not None:
                    xywhn = r.boxes.xywhn.cpu().numpy()
                    clss = r.boxes.cls.cpu().numpy().astype(int)
                    for (x, y, w, h), c in zip(xywhn, clss):
                        if int(c) == 3:
                            boxes.append((OUT_CLASS[cls_name], float(x), float(y), float(w), float(h)))
                boxes_by_file[path.name] = boxes
        else:
            boxes_by_file = {p.name: [] for p in files}

        for path in files:
            boxes = boxes_by_file[path.name]
            shutil.copy2(path, REVIEW / "images" / path.name)
            write_label(REVIEW / "labels" / (path.stem + ".txt"), boxes)
            total_boxes += len(boxes)
            if boxes:
                summary[cls_name] += 1

    (REVIEW / "classes.txt").write_text("scratch\ndent\nstain\n", encoding="utf-8")
    summary_out = {
        "images": 180,
        "images_with_boxes": dict(summary),
        "total_boxes": total_boxes,
        "note": "prelabels for human review; scratch/dent=v8, stain=v6, good empty",
    }
    (ROOT / "docs/algorithm/evidence/v2_prelabels_summary.json").write_text(
        json.dumps(summary_out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary_out, indent=2, ensure_ascii=False))
    print("WROTE", REVIEW)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())