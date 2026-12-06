#!/usr/bin/env python3
"""PC-side validation of the generated K230 kmodel.

Two levels:
1. always: hash/size/header inspection;
2. when onnxruntime + nncase simulator are available: run one deterministic
   input through the ONNX model and the K230 kmodel simulator, compare outputs.

This is NOT board inference.  A simulator pass only means the compiler produced
a loadable kmodel whose numerical behaviour matches the source graph on this
host; K230 hardware/kernel behaviour remains UNVERIFIED until T11/T13.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
import time
import traceback
from pathlib import Path

os.environ.setdefault("DOTNET_ROLL_FORWARD", "LatestMajor")
_plugin = Path(sys.prefix) / "Lib" / "site-packages" / "nncase" / "modules" / "kpu"
if _plugin.is_dir():
    os.environ.setdefault("NNCASE_PLUGIN_PATH", str(_plugin))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate K230 kmodel on PC")
    parser.add_argument("--onnx", default="k230/model_convert/artifacts/yolo11n_320_t05_equivalent.onnx")
    parser.add_argument("--kmodel", default="k230/model_convert/artifacts/yolo11n_320_t05_equivalent.kmodel")
    parser.add_argument("--json", default="k230/model_convert/logs/kmodel_validation.json")
    parser.add_argument("--seed", type=int, default=20261124)
    parser.add_argument("--atol", type=float, default=1e-4)
    parser.add_argument("--rtol", type=float, default=1e-3)
    parser.add_argument("--no-hard-exit", action="store_true", help="allow normal Python teardown (may crash in .NET finalizer)")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    out_path = Path(args.json).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    header = kmodel_path.read_bytes()[:32]
    record = {
        "task": "T45",
        "onnx": str(onnx_path),
        "onnx_sha256": sha256_file(onnx_path),
        "kmodel": str(kmodel_path),
        "kmodel_size_bytes": kmodel_path.stat().st_size,
        "kmodel_sha256": sha256_file(kmodel_path),
        "kmodel_header_hex": header.hex(),
        "kmodel_header_ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in header),
        "simulator_ok": False,
        "parity_ok": False,
        "note": "Simulator/PC parity, not K230 board inference.",
    }

    try:
        import numpy as np
        import onnxruntime as ort

        record["onnxruntime_version"] = ort.__version__
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        input_meta = session.get_inputs()[0]
        shape = [int(x) for x in input_meta.shape]
        rng = np.random.default_rng(args.seed)
        data = rng.standard_normal(shape, dtype=np.float32)
        ort_out = session.run(None, {input_meta.name: data})[0]
        record["input_shape"] = shape
        record["ort_output_shape"] = list(ort_out.shape)

        import nncase

        sim = nncase.Simulator()
        sim.load_model(kmodel_path.read_bytes())
        record["inputs_size"] = int(sim.inputs_size)
        record["outputs_size"] = int(sim.outputs_size)
        record["input_shape_sim"] = [int(x) for x in sim.get_input_shape(0)]
        sim.set_input_tensor(0, nncase.RuntimeTensor.from_numpy(data))
        started = time.perf_counter()
        sim.run()
        record["sim_run_ms"] = round((time.perf_counter() - started) * 1000, 3)
        sim_out = sim.get_output_tensor(0).to_numpy()
        record["sim_output_shape"] = list(sim_out.shape)
        record["simulator_ok"] = True

        if tuple(sim_out.shape) != tuple(ort_out.shape):
            raise AssertionError(f"shape mismatch: ORT {ort_out.shape} vs kmodel {sim_out.shape}")
        diff = np.abs(sim_out.astype(np.float64) - ort_out.astype(np.float64))
        record["max_abs_error"] = float(diff.max())
        record["mean_abs_error"] = float(diff.mean())
        record["parity_ok"] = bool(np.allclose(sim_out, ort_out, atol=args.atol, rtol=args.rtol))
        record["atol"] = args.atol
        record["rtol"] = args.rtol
    except Exception as exc:  # noqa: BLE001 - evidence must capture every failure
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        record["traceback"] = traceback.format_exc()
    finally:
        record["teardown"] = "normal" if args.no_hard_exit else "os._exit after flush (avoids .NET finalizer crash observed once)"
        out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({k: record.get(k) for k in ("kmodel_sha256", "kmodel_size_bytes", "kmodel_header_ascii", "simulator_ok", "parity_ok", "max_abs_error", "ort_output_shape", "sim_output_shape", "error_type", "error") if k in record}, ensure_ascii=False))
    sys.stdout.flush()
    sys.stderr.flush()
    code = 0 if record["parity_ok"] else (1 if record.get("simulator_ok") else 2)
    if not args.no_hard_exit:
        # The .NET 7 compiler hosted on .NET 8/9 via roll-forward can raise an
        # access violation in its finalizer *after* all results are written.
        # Hard-exit preserves the real result and a deterministic exit code.
        os._exit(code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())