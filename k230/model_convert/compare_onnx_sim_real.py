#!/usr/bin/env python3
"""Compare ONNX vs K230 kmodel simulator on a REAL image.

Purpose: decide whether the board-vs-PC mismatch comes from PTQ quantization
or from the on-board AI2D/pre-process path, without burning SD-card round trips.

The kmodel simulator uses the same numerics as the compiler's quantized graph.
If the simulator reproduces the PC ONNX detections, quantization is fine and the
board pipeline is the suspect.  If it collapses scores / shifts classes, PTQ is
the suspect.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("DOTNET_ROLL_FORWARD", "LatestMajor")
_plugin = Path(sys.prefix) / "Lib" / "site-packages" / "nncase" / "modules" / "kpu"
if _plugin.is_dir():
    os.environ.setdefault("NNCASE_PLUGIN_PATH", str(_plugin))

import numpy as np
from PIL import Image


def letterbox(img: np.ndarray, size: int = 320, pad: int = 114) -> np.ndarray:
    h, w = img.shape[:2]
    scale = min(size / w, size / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    resized = np.asarray(Image.fromarray(img).resize((nw, nh), Image.BILINEAR))
    out = np.full((size, size, 3), pad, dtype=np.uint8)
    top, left = (size - nh) // 2, (size - nw) // 2
    out[top:top + nh, left:left + nw] = resized
    return out


def decode(pred: np.ndarray, names: list[str], conf: float) -> list[dict]:
    p = pred[0] if pred.ndim == 3 else pred
    if p.shape[0] > p.shape[1]:
        p = p.T
    boxes, scores = p[:4], p[4:]
    cls = scores.argmax(axis=0)
    best = scores.max(axis=0)
    keep = best >= conf
    out = []
    for i in np.nonzero(keep)[0]:
        cx, cy, bw, bh = boxes[:, i]
        out.append({
            "label": names[int(cls[i])],
            "score": round(float(best[i]), 5),
            "cx": round(float(cx), 1),
            "cy": round(float(cy), 1),
            "w": round(float(bw), 1),
            "h": round(float(bh), 1),
        })
    out.sort(key=lambda d: -d["score"])
    return out[:20]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--kmodel", required=True)
    ap.add_argument("--names", default="scratch,dent,stain")
    ap.add_argument("--conf", type=float, default=0.05)
    ap.add_argument("--json")
    args = ap.parse_args()

    names = [n.strip() for n in args.names.split(",")]
    img = np.asarray(Image.open(args.image).convert("RGB"))
    lb = letterbox(img)
    x = (lb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]

    import onnxruntime as ort
    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    iname = sess.get_inputs()[0].name
    ort_out = sess.run(None, {iname: x})[0]

    import nncase
    sim = nncase.Simulator()
    sim.load_model(Path(args.kmodel).read_bytes())
    sim.set_input_tensor(0, nncase.RuntimeTensor.from_numpy(x))
    sim.run()
    sim_out = sim.get_output_tensor(0).to_numpy()

    rec = {
        "image": str(Path(args.image).resolve()),
        "image_size": [int(img.shape[1]), int(img.shape[0])],
        "onnx": str(Path(args.onnx).resolve()),
        "kmodel": str(Path(args.kmodel).resolve()),
        "names": names,
        "conf": args.conf,
        "ort_output_shape": list(np.shape(ort_out)),
        "sim_output_shape": list(np.shape(sim_out)),
        "ort_out_range": [float(np.min(ort_out)), float(np.max(ort_out))],
        "sim_out_range": [float(np.min(sim_out)), float(np.max(sim_out))],
        "onnx_det": decode(np.asarray(ort_out, dtype=np.float32), names, args.conf),
        "kmodel_det": decode(np.asarray(sim_out, dtype=np.float32), names, args.conf),
    }
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(rec, indent=2, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())