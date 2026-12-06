"""Probe why the K230 board and the PC disagree on the same ROI frame.

The board pipeline is:
    chn1 400x300 RGB888 -> to_rgb888() -> CHW [3,300,400]
    -> YOLO11 letterbox (pad bottom/right with 128, then resize to 320x320)
    -> kmodel -> decoder

The PC reference reads the JPEG the board saved and runs the float ONNX.
Both should agree.  This script rebuilds the board's exact input geometry
and also tries the swapped channel order, so a large score gap can be
attributed to a specific mistake instead of guessed at.

Usage:
    python algorithm/train/probe_board_mismatch.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ONNX = ROOT / "algorithm/train/exports/t08_full_v9b_3class_320.onnx"
ROI = ROOT / "dataset/raw/_tmp_roi_103410.jpg"
LABELS = ["scratch", "dent", "stain"]
CONF = 0.05


def letterbox_board(arr: np.ndarray, size: int = 320) -> np.ndarray:
    """Match libs.Utils.letterbox_pad_param: pad bottom/right, then resize."""
    h, w = arr.shape[:2]
    r = min(size / h, size / w)
    new_w, new_h = int(round(w * r)), int(round(h * r))
    top, left = (size - new_h) // 2, (size - new_w) // 2
    bottom, right = size - new_h - top, size - new_w - left
    padded = np.full((h + bottom, w + right, 3), 128, dtype=np.uint8)
    padded[:h, :w] = arr
    img = Image.fromarray(padded).resize((size, size), Image.BILINEAR)
    return np.asarray(img)


def decode(output: np.ndarray, conf: float):
    p = output[0]
    if p.shape[0] != 4 + len(LABELS):
        p = p.T
    scores = p[4:]
    best = scores.max(axis=0)
    cls = scores.argmax(axis=0)
    keep = best >= conf
    out = []
    for i in np.nonzero(keep)[0]:
        cx, cy, bw, bh = p[0, i], p[1, i], p[2, i], p[3, i]
        out.append((float(best[i]), LABELS[int(cls[i])],
                    [float(cx - bw / 2), float(cy - bh / 2),
                     float(bw), float(bh)]))
    out.sort(key=lambda t: -t[0])
    return out[:8]


def run(sess, arr: np.ndarray, tag: str):
    x = arr.astype(np.float32) / 255.0
    x = np.transpose(x, (2, 0, 1))[None]
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0]
    dets = decode(out, CONF)
    print(f"\n[{tag}] top detections:")
    if not dets:
        print("  (none above conf %.2f)" % CONF)
    for s, name, box in dets:
        print("  %-8s %.4f  x=%.1f y=%.1f w=%.1f h=%.1f" %
              (name, s, box[0], box[1], box[2], box[3]))
    return dets


def main() -> int:
    if not ONNX.exists():
        print("missing", ONNX)
        return 1
    if not ROI.exists():
        print("missing", ROI)
        return 1
    rgb = np.asarray(Image.open(ROI).convert("RGB"))
    print("roi shape", rgb.shape)

    sess = ort.InferenceSession(str(ONNX), providers=["CPUExecutionProvider"])

    board = letterbox_board(rgb)
    run(sess, board, "board geometry, RGB")

    bgr = board[:, :, ::-1]
    run(sess, bgr, "board geometry, BGR (swapped channels)")

    # Reference: how Ultralytics preprocesses the same image.
    plain = np.asarray(Image.fromarray(rgb).resize((320, 320), Image.BILINEAR))
    run(sess, plain, "plain resize 320x320, RGB")

    report = {
        "onnx": str(ONNX.relative_to(ROOT)),
        "roi": str(ROI.relative_to(ROOT)),
        "note": "board_geometry_RGB is what the K230 kmodel should receive",
    }
    out = ROOT / "docs/algorithm/evidence/board_pc_mismatch_probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nwrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())