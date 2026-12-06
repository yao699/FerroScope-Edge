#!/usr/bin/env python3
"""Bake the uint8 -> [0,1] normalisation into the ONNX before PTQ.

Everything else we tried relies on nncase deciding how runtime uint8 bytes map
onto the calibration domain, and every kmodel so far disagreed with the float
model by a wide margin (PC 0.71 vs board 0.00-0.30 on the same pixels).

If the graph itself divides by 255 right after the input, the question
disappears: calibration and runtime both carry raw 0-255 bytes, and the
division happens inside the network where quantisation sees it.

Output: algorithm/train/exports/<name>_deploy.onnx plus the matching
        calibration tensor scaled to 0-255.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
from onnx import helper, numpy_helper, TensorProto

ROOT = Path(__file__).resolve().parents[2]


def bake_div255(src: Path, dst: Path) -> dict:
    model = onnx.load(str(src))
    graph = model.graph
    old_in = graph.input[0]
    name = old_in.name
    shape = [d.dim_value for d in old_in.type.tensor_type.shape.dim]

    scale = numpy_helper.from_array(np.array(1.0 / 255.0, dtype=np.float32), "div255_scale")
    div_out = name + "_scaled"
    div = helper.make_node("Mul", [name, "div255_scale"], [div_out], name="div255")

    consumers = [n for n in graph.node if name in n.input]
    for node in consumers:
        for i, inp in enumerate(node.input):
            if inp == name:
                node.input[i] = div_out

    graph.node.insert(0, div)
    graph.initializer.append(scale)
    onnx.checker.check_model(model)
    dst.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(dst))
    return {
        "src": str(src),
        "dst": str(dst),
        "input": name,
        "input_shape": shape,
        "rewired_consumers": [n.name for n in consumers],
        "dst_sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
        "dst_bytes": dst.stat().st_size,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onnx", default="algorithm/train/exports/t08_full_v9b_3class_320.onnx")
    ap.add_argument("--out", default="algorithm/train/exports/t08_full_v9b_deploy.onnx")
    ap.add_argument("--calib", default="k230/model_convert/artifacts/calib_roi64_v2.npy")
    ap.add_argument("--calib-out", default="k230/model_convert/artifacts/calib_roi64_v2_255.npy")
    args = ap.parse_args()

    info = bake_div255(ROOT / args.onnx, ROOT / args.out)

    arr = np.load(ROOT / args.calib)
    scaled = (arr * 255.0).astype(np.float32)
    calib_out = ROOT / args.calib_out
    np.save(calib_out, scaled)
    info["calibration"] = {
        "src": str(ROOT / args.calib),
        "out": str(calib_out),
        "range": [float(scaled.min()), float(scaled.max())],
        "sha256": hashlib.sha256(calib_out.read_bytes()).hexdigest(),
    }
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())