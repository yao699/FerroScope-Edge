"""Evaluate v9b 3-class: test mAP + new-data prefix counts."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "algorithm/train/runs/t08_full_v9b_3class_e40/weights/best.pt"
DATA = ROOT / "algorithm/artifacts/full_v9b_3class_dataset/data.yaml"
NEW = ROOT / "k230/datasets/raw/v2_20261203_review/images"
OUT = ROOT / "docs/algorithm/evidence/t08_full_v9b_3class_eval.json"
CLASSES = ["scratch", "dent", "stain"]


def main() -> int:
    model = YOLO(str(WEIGHTS))
    metrics = model.val(data=str(DATA), split="test", imgsz=320, verbose=False)
    per_class = {}
    for i, name in model.names.items():
        per_class[name] = {
            "p": float(metrics.box.p[i]),
            "r": float(metrics.box.r[i]),
            "map50": float(metrics.box.ap50[i]),
            "map50_95": float(metrics.box.ap[i]),
        }
    out = {
        "test": {
            "map50": float(metrics.box.map50),
            "map50_95": float(metrics.box.map),
            "per_class": per_class,
        },
        "new_data": {},
    }
    for conf in (0.25, 0.50):
        agg = defaultdict(lambda: {"images": 0, "boxes": 0, "with_boxes": 0, "classes": Counter()})
        for img in sorted(NEW.glob("*.jpg")):
            key = img.name.split("_")[0]
            res = model.predict(str(img), imgsz=320, conf=conf, verbose=False)[0]
            n = 0 if res.boxes is None else len(res.boxes)
            a = agg[key]
            a["images"] += 1
            a["boxes"] += n
            a["with_boxes"] += int(n > 0)
            if res.boxes is not None:
                for c in res.boxes.cls.tolist():
                    a["classes"][CLASSES[int(c)]] += 1
        out["new_data"][f"conf_{conf:.2f}"] = {
            k: {**v, "classes": dict(v["classes"])} for k, v in agg.items()
        }
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))
    print("WROTE", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())