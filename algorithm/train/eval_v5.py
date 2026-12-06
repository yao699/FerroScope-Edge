"""Evaluate v5: test mAP + good/clean false positives + per-class folder hits."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
CLASS_NAMES = {0: "scratch", 1: "dent", 2: "crack", 3: "stain"}


def predict_counts(model: YOLO, folder: Path, pattern: str, conf: float) -> dict:
    files = sorted(p for p in folder.glob(pattern) if p.is_file())
    counts: Counter[str] = Counter()
    per_image: dict[str, list[str]] = {}
    for path in files:
        r = model.predict(str(path), imgsz=320, conf=conf, iou=0.7, verbose=False, device=0)[0]
        labels = []
        if r.boxes is not None:
            for c in r.boxes.cls.tolist():
                labels.append(CLASS_NAMES.get(int(c), str(int(c))))
        counts.update(labels)
        per_image[path.name] = labels
    return {
        "images": len(files),
        "boxes": sum(counts.values()),
        "class_counts": dict(counts),
        "per_image": per_image,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--weights",
        type=Path,
        default=ROOT / "algorithm/train/runs/t08_full_v5_e120/weights/best.pt",
    )
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "docs/algorithm/evidence/t08_full_v5_eval.json",
    )
    args = parser.parse_args()
    model = YOLO(str(args.weights))

    metrics = model.val(
        data=str(ROOT / "algorithm/artifacts/full_v5_dataset/data.yaml"),
        split="test",
        imgsz=320,
        conf=args.conf,
        iou=0.7,
        device=0,
        verbose=False,
    )
    test_summary = {
        "map50": float(metrics.box.map50),
        "map50_95": float(metrics.box.map),
        "per_class": {
            name: {
                "p": float(metrics.box.p[i]),
                "r": float(metrics.box.r[i]),
                "map50": float(metrics.box.ap50[i]),
                "map50_95": float(metrics.box.ap[i]),
            }
            for i, name in enumerate(("scratch", "dent", "crack", "stain"))
            if i < len(metrics.box.p)
        },
    }

    raw = ROOT / "dataset/raw/k230_ov5647/v1_20261130"
    images = raw / "images"
    good = predict_counts(model, images, "good_*.png", args.conf)
    clean = predict_counts(model, raw / "hard_negatives_clean", "*.jpg", args.conf)
    per_class = {
        name: predict_counts(model, images, f"{name}_*.png", args.conf)
        for name in ("scratch", "dent", "crack", "stain")
    }
    result = {
        "weights": str(args.weights),
        "data": str(ROOT / "algorithm/artifacts/full_v5_dataset/data.yaml"),
        "conf": args.conf,
        "test": test_summary,
        "good": good,
        "clean": clean,
        "per_class_folders": per_class,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "test": test_summary,
                "good_boxes": good["boxes"],
                "good_images_with_boxes": sum(1 for v in good["per_image"].values() if v),
                "good_class_counts": good["class_counts"],
                "clean_boxes": clean["boxes"],
                "clean_images_with_boxes": sum(1 for v in clean["per_image"].values() if v),
                "clean_class_counts": clean["class_counts"],
                "per_class_folders": {
                    k: {
                        "boxes": v["boxes"],
                        "images_with_boxes": sum(1 for x in v["per_image"].values() if x),
                    }
                    for k, v in per_class.items()
                },
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print(f"WROTE {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())