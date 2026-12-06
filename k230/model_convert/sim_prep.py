#!/usr/bin/env python3
"""Prepare the simulator inputs offline (runs in the algorithm venv).

The nncase venv has no Pillow/onnxruntime, so everything that needs them is
done here and dumped as .npy for sim_check.py to consume.

Outputs (under k230/model_convert/artifacts/):
    sim_input_uint8.npy   uint8 NHWC 1x320x320x3, exactly what the board feeds
    sim_ref_onnx.npy      float ONNX output for the same image
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

LABELS = ["scratch", "dent", "stain"]


def board_input(path: Path, size: int = 320) -> np.ndarray:
    rgb = np.asarray(Image.open(path).convert("RGB"))
    h, w = rgb.shape[:2]
    r = min(size / h, size / w)
    new_w, new_h = int(round(w * r)), int(round(h * r))
    top, left = (size - new_h) // 2, (size - new_w) // 2
    bottom, right = size - new_h - top, size - new_w - left
    padded = np.full((h + bottom, w + right, 3), 128, dtype=np.uint8)
    padded[:h, :w] = rgb
    img = Image.fromarray(padded).resize((size, size), Image.BILINEAR)
    return np.asarray(img, dtype=np.uint8)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="dataset/raw/_tmp_roi_103410.jpg")
    ap.add_argument("--onnx", default="algorithm/train/exports/t08_full_v9b_3class_320.onnx")
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[2]
    out_dir = root / "k230/model_convert/artifacts"

    rgb320 = board_input(root / args.image)
    np.save(out_dir / "sim_input_uint8.npy", rgb320)

    import onnxruntime as ort
    sess = ort.InferenceSession(str(root / args.onnx), providers=["CPUExecutionProvider"])
    x = np.transpose(rgb320.astype(np.float32) / 255.0, (2, 0, 1))[None]
    ref = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    np.save(out_dir / "sim_ref_onnx.npy", ref)
    print("wrote sim_input_uint8.npy", rgb320.shape, rgb320.dtype)
    print("wrote sim_ref_onnx.npy", ref.shape, ref.dtype,
          "min/max", float(ref.min()), float(ref.max()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())