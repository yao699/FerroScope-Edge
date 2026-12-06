"""Audit the new v2 K230 images: size, brightness, blur, duplicates."""
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "k230/datasets/raw/v2_20261203"
OUT = ROOT / "docs/algorithm/evidence/v2_20261203_audit.json"


def stat(path: Path) -> dict:
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        arr = np.asarray(im, dtype=np.float32)
        gray = np.asarray(im.convert("L"), dtype=np.float32)
    return {
        "file": str(path.relative_to(SRC)).replace("\\", "/"),
        "class": path.parent.name,
        "sha256": sha,
        "bytes": len(raw),
        "width": w,
        "height": h,
        "mean": round(float(gray.mean()), 2),
        "std": round(float(gray.std()), 2),
        "dark_pct": round(float((gray < 20).mean() * 100), 2),
        "blur_var": round(float(np.asarray(im.filter(ImageFilter.FIND_EDGES).convert("L")).var()), 2),
    }


def main() -> int:
    rows = [stat(p) for p in sorted(SRC.rglob("*.jpg"))]
    by_cls = Counter(r["class"] for r in rows)
    by_size = Counter((r["width"], r["height"]) for r in rows)
    by_sha: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        by_sha[r["sha256"]].append(r["file"])
    dups = {k: v for k, v in by_sha.items() if len(v) > 1}
    summary = {
        "total": len(rows),
        "by_class": dict(by_cls),
        "by_size": {f"{w}x{h}": n for (w, h), n in by_size.items()},
        "unique_sha256": len(by_sha),
        "duplicates": dups,
        "per_class_mean_brightness": {
            c: round(float(np.mean([r["mean"] for r in rows if r["class"] == c])), 2)
            for c in by_cls
        },
        "per_class_dark_pct": {
            c: round(float(np.mean([r["dark_pct"] for r in rows if r["class"] == c])), 2)
            for c in by_cls
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("WROTE", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())