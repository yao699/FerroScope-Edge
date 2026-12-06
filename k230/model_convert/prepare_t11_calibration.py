#!/usr/bin/env python3
"""Prepare the T11 real-image calibration set for K230 uint8 PTQ.

Source: dataset/raw/k230_ov5647/v1_20261130/images (read-only).
Selection is deterministic: all 40 defect images + the first 24 good images
(sorted by name), so all four defect classes and good are represented.

Preprocessing mirrors the planned runtime input: RGB, letterbox to 320x320
with gray (114,114,114) padding, scale to [0,1], NCHW float32.
Every source file and the resulting tensor get a SHA-256 record.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def class_of(path: Path) -> str:
    name = path.stem
    if name.startswith("good_"):
        return "good"
    return name.split("_", 1)[0]


def letterbox(image: Image.Image, size: int = 320,
              dtype: str = "float32") -> "tuple[np.ndarray, dict]":
    width, height = image.size
    scale = min(size / float(width), size / float(height))
    new_width = max(1, int(round(width * scale)))
    new_height = max(1, int(round(height * scale)))
    resized = image.resize((new_width, new_height), Image.BILINEAR)
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    pad_x = (size - new_width) // 2
    pad_y = (size - new_height) // 2
    canvas.paste(resized, (pad_x, pad_y))
    if dtype == "uint8":
        # The K230 runtime feeds uint8 0-255 into the kmodel, so the
        # calibration tensors must live in the same domain.  Keeping the
        # calibration in [0,1] while the board sends 0-255 scales the input
        # by 255x and saturates every activation.
        array = np.asarray(canvas, dtype=np.uint8)  # HWC RGB 0-255
    else:
        array = np.asarray(canvas, dtype=np.float32) / 255.0  # HWC RGB
    tensor = np.transpose(array, (2, 0, 1))[None, ...]     # 1CHW
    return tensor, {
        "source_width": width,
        "source_height": height,
        "scale": round(scale, 6),
        "resized": [new_width, new_height],
        "pad_xy": [pad_x, pad_y],
        "pad_value": 114,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="T11 real-image calibration set")
    parser.add_argument("--images", default="dataset/raw/k230_ov5647/v1_20261130/images")
    parser.add_argument("--out-npy", default="k230/model_convert/artifacts/t11_calibration_64.npy")
    parser.add_argument("--manifest", default="k230/model_convert/logs/t11_calibration_manifest.json")
    parser.add_argument("--count", type=int, default=64)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--dtype", choices=("float32", "uint8"), default="float32",
                        help="uint8 keeps calibration in the same domain the board feeds")
    args = parser.parse_args()

    image_dir = Path(args.images).resolve()
    files = sorted(image_dir.glob("*.png"))
    if not files:
        raise SystemExit("no PNG images in %s" % image_dir)

    defects = [p for p in files if not p.stem.startswith("good_")]
    good = [p for p in files if p.stem.startswith("good_")]
    selected = defects + good[: max(0, args.count - len(defects))]
    if len(selected) < args.count:
        raise SystemExit("only %d images available, need %d" % (len(selected), args.count))
    selected = selected[: args.count]

    tensors = []
    entries = []
    for path in selected:
        with Image.open(path) as image:
            rgb = image.convert("RGB")
            tensor, geometry = letterbox(rgb, args.imgsz, args.dtype)
        tensor = np.ascontiguousarray(tensor, dtype=np.uint8 if args.dtype == "uint8" else np.float32)
        tensors.append(tensor)
        entries.append({
            "file": path.name,
            "path": str(path),
            "class": class_of(path),
            "source_sha256": sha256_file(path),
            "source_bytes": path.stat().st_size,
            "geometry": geometry,
            "tensor_sha256": hashlib.sha256(tensor.tobytes()).hexdigest(),
        })

    array = np.stack(tensors, axis=0).astype(np.uint8 if args.dtype == "uint8" else np.float32)
    out_npy = Path(args.out_npy).resolve()
    manifest_path = Path(args.manifest).resolve()
    out_npy.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(out_npy, array)

    counts = {}
    for entry in entries:
        counts[entry["class"]] = counts.get(entry["class"], 0) + 1

    manifest = {
        "task": "T11",
        "source_dir": str(image_dir),
        "selection": "all defect images + first good images, sorted by filename",
        "count": len(entries),
        "class_counts": counts,
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "range": [float(array.min()), float(array.max())],
        "finite": bool(np.isfinite(array).all()) if args.dtype != "uint8" else True,
        "preprocess": ("RGB / letterbox 320x320 gray114 / [0,255] / NCHW uint8" if args.dtype == "uint8" else "RGB / letterbox 320x320 gray114 / [0,1] / NCHW float32"),
        "npy": str(out_npy),
        "npy_size_bytes": out_npy.stat().st_size,
        "npy_sha256": sha256_file(out_npy),
        "tensor_sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        "images": entries,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "ok": True,
        "npy": str(out_npy),
        "size_bytes": manifest["npy_size_bytes"],
        "sha256": manifest["npy_sha256"],
        "tensor_sha256": manifest["tensor_sha256"],
        "shape": manifest["shape"],
        "class_counts": counts,
        "range": manifest["range"],
        "manifest": str(manifest_path),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())