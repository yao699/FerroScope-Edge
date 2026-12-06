"""Validate human-reviewed v2 labels before v9 training."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / "k230/datasets/raw/v2_20261203_review"
IMAGES = REVIEW / "images"
LABELS = REVIEW / "labels"


def main() -> int:
    images = sorted(IMAGES.glob("*.jpg"))
    errors = []
    class_counts = Counter()
    boxes_per_class = Counter()
    empty_defect = []
    good_with_boxes = []
    for img in images:
        cls_folder = img.name.split("_")[0]
        lbl = LABELS / (img.stem + ".txt")
        if not lbl.exists():
            errors.append(f"missing label: {img.name}")
            continue
        lines = [x for x in lbl.read_text(encoding="utf-8").splitlines() if x.strip()]
        if cls_folder == "good":
            if lines:
                good_with_boxes.append(img.name)
            continue
        if not lines:
            empty_defect.append(img.name)
            continue
        for line in lines:
            parts = line.split()
            if len(parts) != 5:
                errors.append(f"bad line count {img.name}: {line}")
                continue
            c = int(parts[0])
            x, y, w, h = map(float, parts[1:])
            if c not in (0, 1, 2):
                errors.append(f"bad class {img.name}: {c}")
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
                errors.append(f"bad box {img.name}: {line}")
            if x - w / 2 < -0.001 or x + w / 2 > 1.001 or y - h / 2 < -0.001 or y + h / 2 > 1.001:
                errors.append(f"box outside {img.name}: {line}")
            class_counts[c] += 1
            boxes_per_class[cls_folder] += 1
    summary = {
        "images": len(images),
        "labels": len(list(LABELS.glob("*.txt"))) - 1,
        "errors": errors,
        "class_counts": dict(class_counts),
        "boxes_per_folder": dict(boxes_per_class),
        "defect_images_without_box": empty_defect,
        "good_images_with_boxes": good_with_boxes,
    }
    out = ROOT / "docs/algorithm/evidence/v2_review_validation.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("WROTE", out)
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())