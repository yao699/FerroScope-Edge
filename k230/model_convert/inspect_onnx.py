#!/usr/bin/env python3
"""Static inspection of the T05-equivalent YOLO11n ONNX model.

This does not execute the model.  It records graph I/O, opset, operator
histogram and a conservative list of operators that deserve explicit NNCase
validation.  No claim of NNCase support is made until the compiler run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def shape_of(value_info) -> list:
    result = []
    for dim in value_info.type.tensor_type.shape.dim:
        if dim.HasField("dim_value"):
            result.append(int(dim.dim_value))
        elif dim.HasField("dim_param"):
            result.append(dim.dim_param)
        else:
            result.append(None)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect ONNX graph for T45")
    parser.add_argument("onnx", help="path to ONNX model")
    parser.add_argument("--json", default="k230/model_convert/logs/onnx_inspection.json")
    args = parser.parse_args()

    import onnx

    path = Path(args.onnx).resolve()
    if not path.is_file():
        raise SystemExit(f"ERROR: ONNX not found: {path}")
    proto = onnx.load(str(path))
    onnx.checker.check_model(proto)
    try:
        proto = onnx.shape_inference.infer_shapes(proto)
        shape_inference = "ok"
    except Exception as exc:  # pragma: no cover - depends on model
        shape_inference = f"failed: {exc}"

    counts = Counter(node.op_type for node in proto.graph.node)
    opset = None
    for item in proto.opset_import:
        if item.domain in ("", "ai.onnx"):
            opset = int(item.version)

    # NNCase 2.x has broad ONNX coverage, but these are the usual risk points
    # for detection models.  Presence is a warning, not a support verdict.
    risk_ops = {
        "NonMaxSuppression": "NMS is usually removed from raw YOLO heads; NNCase support depends on version",
        "Einsum": "check NNCase version/operator support",
        "GridSample": "often unsupported or lowered with constraints",
        "ScatterND": "check NNCase version",
        "TopK": "check NNCase version",
        "If": "control flow may be rejected by NNCase",
        "Loop": "control flow may be rejected by NNCase",
        "Scan": "control flow may be rejected by NNCase",
        "LSTM": "recurrent ops are not typical for K230",
        "GRU": "recurrent ops are not typical for K230",
        "RNN": "recurrent ops are not typical for K230",
        "NonZero": "dynamic shape risk",
        "Trilu": "check NNCase version",
    }
    warnings = [
        {"op": op, "count": counts[op], "reason": reason}
        for op, reason in risk_ops.items()
        if counts.get(op)
    ]

    record = {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "ir_version": proto.ir_version,
        "opset": opset,
        "producer": f"{proto.producer_name} {proto.producer_version}".strip(),
        "inputs": [{"name": v.name, "shape": shape_of(v), "dtype": v.type.tensor_type.elem_type} for v in proto.graph.input],
        "outputs": [{"name": v.name, "shape": shape_of(v), "dtype": v.type.tensor_type.elem_type} for v in proto.graph.output],
        "node_count": len(proto.graph.node),
        "op_types": dict(sorted(counts.items())),
        "risk_ops": warnings,
        "shape_inference": shape_inference,
        "initializer_count": len(proto.graph.initializer),
        "note": "Static audit only; NNCase support must be established by an actual compiler run.",
    }
    out = Path(args.json).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"INSPECT_OK": True, "path": str(path), "size_bytes": record["size_bytes"], "sha256": record["sha256"], "opset": opset, "inputs": record["inputs"], "outputs": record["outputs"], "node_count": record["node_count"], "op_types": record["op_types"], "risk_ops": warnings}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())