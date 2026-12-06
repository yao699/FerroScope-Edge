#!/usr/bin/env python3
"""Build a calibration set that matches the board's real runtime geometry.

The first calibration set was built from 640x480 full frames letterboxed with
centred grey padding.  The board, however, feeds a 400x300 ROI that is padded
on the bottom/right with 128 and then squashed to 320x320.  Quantisation
ranges learned from a different geometry under-cover the real activations,
which is one reason the kmodel scores collapsed relative to the float ONNX.

This script reproduces the runtime geometry exactly:
    centre-crop 400x300 -> pad bottom/right to 400x340 with 128
    -> resize to 320x320 -> float32 NCHW in [0,1]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def board_geometry(path: Path, roi=(400, 300), size=320) -> np.ndarray:
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        rw, rh = roi
        # centre crop to the ROI aspect, then resize to the ROI size
        scale = max(rw / w, rh / h)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        resized = rgb.resize((nw, nh), Image.BILINEAR)
        left = (nw - rw) // 2
        top = (nh - rh) // 2
        crop = resized.crop((left, top, left + rw, top + rh))
    arr = np.asarray(crop, dtype=np.uint8)
    # pad bottom/right exactly like libs.Utils.letterbox_pad_param(size=320)
    r = min(size / rh, size / rw)
    new_w, new_h = int(round(rw * r)), int(round(rh * r))
    pad_b, pad_r = size - new_h, size - new_w
    canvas = np.full((rh + pad_b, rw + pad_r, 3), 128, dtype=np.uint8)
    canvas[:rh, :rw] = arr
    img = Image.fromarray(canvas).resize((size, size), Image.BILINEAR)
    out = np.asarray(img, dtype=np.float32) / 255.0
    return np.transpose(out, (2, 0, 1))[None, ...]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="k230/datasets/raw/v2_20261203_review/images")
    ap.add_argument("--out-npy", default="k230/model_convert/artifacts/calib_roi64_v2.npy")
    ap.add_argument("--manifest", default="k230/model_convert/logs/calib_roi64_v2_manifest.json")
    ap.add_argument("--count", type=int, default=64)
    args = ap.parse_args()

    root = Path(__file__).resolve().parents[2]
    src = (root / args.images) if not Path(args.images).is_absolute() else Path(args.images)
    files = sorted(list(src.glob("*.jpg")) + list(src.glob("*.png")))
    if not files:
        raise SystemExit("no images in %s" % src)

    # deterministic, class-balanced pick
    buckets: dict[str, list[Path]] = {}
    for p in files:
        key = p.stem.split("_")[0]
        buckets.setdefault(key, []).append(p)
    per = max(1, args.count // max(1, len(buckets)))
    picked: list[Path] = []
    for key in sorted(buckets):
        picked.extend(buckets[key][:per])
    picked = picked[: args.count]

    tensors, entries = [], []
    for path in picked:
        t = board_geometry(path).astype(np.float32)
        tensors.append(t)
        entries.append({
            "file": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })

    array = np.stack(tensors).astype(np.float32)
    out_npy = (root / args.out_npy) if not Path(args.out_npy).is_absolute() else Path(args.out_npy)
    man = (root / args.manifest) if not Path(args.manifest).is_absolute() else Path(args.manifest)
    out_npy.parent.mkdir(parents=True, exist_ok=True)
    man.parent.mkdir(parents=True, exist_ok=True)
    np.save(out_npy, array)

    record = {
        "task": "quant-calib",
        "source_dir": str(src),
        "count": len(entries),
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "range": [float(array.min()), float(array.max())],
        "geometry": "centre-crop 400x300 -> pad bottom/right 128 -> resize 320x320",
        "npy": str(out_npy),
        "npy_sha256": hashlib.sha256(out_npy.read_bytes()).hexdigest(),
        "tensor_sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        "images": entries,
    }
    man.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("count", "shape", "range", "npy", "npy_sha256")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())