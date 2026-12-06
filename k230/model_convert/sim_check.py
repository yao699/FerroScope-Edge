#!/usr/bin/env python3
"""Run a kmodel in nncase's simulator and compare with the ONNX reference.

Needs only numpy + nncase, so it runs inside the nncase venv:
    k230/model_convert/.venv/Scripts/python.exe k230/model_convert/sim_check.py \
        --kmodel <path.kmodel>

Inputs come from sim_prep.py (run in the algorithm venv):
    artifacts/sim_input_uint8.npy   uint8 NHWC 1x320x320x3 (what the board feeds)
    artifacts/sim_ref_onnx.npy      float ONNX output for the same image

This exists because the board result disagreed with the PC for weeks: the
first kmodels were compiled with calibration in [0,1] while the K230 runtime
feeds uint8 0-255.  With the simulator we can verify a candidate kmodel in
seconds instead of one SD-card round trip per attempt.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("DOTNET_ROLL_FORWARD", "LatestMajor")
_plugin = Path(sys.prefix) / "Lib" / "site-packages" / "nncase" / "modules" / "kpu"
if _plugin.is_dir():
    os.environ.setdefault("NNCASE_PLUGIN_PATH", str(_plugin))

import numpy as np

LABELS = ["scratch", "dent", "stain"]
CONF = 0.05
ART = Path(__file__).resolve().parent / "artifacts"


def decode(p: np.ndarray, conf: float = CONF):
    while p.ndim > 2:
        p = p[0]
    if p.shape[0] != 4 + len(LABELS):
        p = p.T
    scores = p[4:]
    best = scores.max(axis=0)
    cls = scores.argmax(axis=0)
    out = []
    for i in np.nonzero(best >= conf)[0]:
        cx, cy, bw, bh = (float(p[0, i]), float(p[1, i]),
                          float(p[2, i]), float(p[3, i]))
        out.append((float(best[i]), LABELS[int(cls[i])],
                    cx - bw / 2, cy - bh / 2, bw, bh))
    out.sort(key=lambda t: -t[0])
    return out[:10]


def show(tag: str, dets):
    print(f"\n[{tag}] {len(dets)} dets >= {CONF}")
    for s, name, x, y, w, h in dets[:6]:
        print("  %-8s %.4f  x=%.1f y=%.1f w=%.1f h=%.1f" % (name, s, x, y, w, h))
    if not dets:
        print("  (none)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kmodel", required=True)
    args = ap.parse_args()

    inp = np.load(ART / "sim_input_uint8.npy")
    ref = np.load(ART / "sim_ref_onnx.npy")
    show("onnx float reference", decode(ref))

    import nncase
    sim = nncase.Simulator()
    sim.load_model(Path(args.kmodel).read_bytes())
    print("\ninput desc:", sim.get_input_desc(0))
    sim.set_input_tensor(0, nncase.RuntimeTensor.from_numpy(inp[None, ...]))
    sim.run()
    out = sim.get_output_tensor(0).to_numpy()
    print("output shape", out.shape, out.dtype,
          "min/max", float(out.min()), float(out.max()))
    show("kmodel sim", decode(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())