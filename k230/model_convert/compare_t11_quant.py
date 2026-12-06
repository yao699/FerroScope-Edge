#!/usr/bin/env python3
"""T11 one-image numeric comparison: ONNX Runtime vs uint8 K230 simulator.

This is a quantization-error smoke test on ONE real calibration image.  It is
NOT a mAP/precision/recall evaluation and must not be reported as accuracy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

os.environ.setdefault("DOTNET_ROLL_FORWARD", "LatestMajor")
_plugin = Path(sys.prefix) / "Lib" / "site-packages" / "nncase" / "modules" / "kpu"
if _plugin.is_dir():
    os.environ.setdefault("NNCASE_PLUGIN_PATH", str(_plugin))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="T11 one-image quant error smoke")
    parser.add_argument("--onnx", default="../../algorithm/train/exports/t08_yolo11n_320.onnx")
    parser.add_argument("--kmodel", default="artifacts/t08_yolo11n_320_uint8.kmodel")
    parser.add_argument("--calib-npy", default="artifacts/t11_calibration_64.npy")
    parser.add_argument("--manifest", default="logs/t11_calibration_manifest.json")
    parser.add_argument("--json", default="logs/t11_quant_compare.json")
    parser.add_argument("--index", type=int, default=0)
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    npy_path = Path(args.calib_npy).resolve()
    manifest_path = Path(args.manifest).resolve()
    json_path = Path(args.json).resolve()
    json_path.parent.mkdir(parents=True, exist_ok=True)

    record = {
        "task": "T11",
        "purpose": "one-image numeric quantization smoke; NOT accuracy",
        "onnx": str(onnx_path),
        "onnx_sha256": sha256_bytes(onnx_path.read_bytes()),
        "kmodel": str(kmodel_path),
        "kmodel_sha256": sha256_bytes(kmodel_path.read_bytes()),
        "kmodel_size_bytes": kmodel_path.stat().st_size,
        "accuracy_evaluated": False,
        "ok": False,
    }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        images = np.load(npy_path)
        index = int(args.index)
        x = np.ascontiguousarray(images[index], dtype=np.float32)
        entry = manifest["images"][index]
        record["image"] = {
            "file": entry["file"],
            "class": entry["class"],
            "source_sha256": entry["source_sha256"],
            "geometry": entry["geometry"],
            "input_sha256": sha256_bytes(x.tobytes()),
            "input_shape": list(x.shape),
        }

        import onnxruntime as ort
        session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        input_name = session.get_inputs()[0].name
        t0 = time.perf_counter()
        ort_out = session.run(None, {input_name: x})[0]
        record["ort_run_ms"] = round((time.perf_counter() - t0) * 1000, 3)
        record["ort_output_shape"] = list(ort_out.shape)
        record["ort_output_sha256"] = sha256_bytes(ort_out.tobytes())
        record["ort_output_stats"] = {
            "min": float(ort_out.min()), "max": float(ort_out.max()),
            "finite": bool(np.isfinite(ort_out).all()),
        }

        import nncase
        sim = nncase.Simulator()
        sim.load_model(kmodel_path.read_bytes())
        record["sim_input_shape"] = [int(v) for v in sim.get_input_shape(0)]
        record["sim_inputs_size"] = int(sim.inputs_size)
        record["sim_outputs_size"] = int(sim.outputs_size)
        sim.set_input_tensor(0, nncase.RuntimeTensor.from_numpy(x))
        t1 = time.perf_counter()
        sim.run()
        record["sim_run_ms"] = round((time.perf_counter() - t1) * 1000, 3)
        sim_out = sim.get_output_tensor(0).to_numpy()
        record["sim_output_shape"] = list(sim_out.shape)
        record["sim_output_sha256"] = sha256_bytes(sim_out.tobytes())
        record["sim_output_stats"] = {
            "min": float(sim_out.min()), "max": float(sim_out.max()),
            "finite": bool(np.isfinite(sim_out).all()),
        }
        if tuple(sim_out.shape) != tuple(ort_out.shape):
            raise AssertionError("shape mismatch %r vs %r" % (sim_out.shape, ort_out.shape))
        diff = np.abs(sim_out.astype(np.float64) - ort_out.astype(np.float64))
        denom = np.abs(ort_out.astype(np.float64)).mean()
        record["quant_error"] = {
            "max_abs": float(diff.max()),
            "mean_abs": float(diff.mean()),
            "mean_abs_relative_to_ort_abs_mean": float(diff.mean() / denom) if denom else None,
            "p99_abs": float(np.percentile(diff, 99)),
            "allclose_1e-2": bool(np.allclose(sim_out, ort_out, atol=1e-2, rtol=1e-2)),
        }
        record["ok"] = True
    except Exception as exc:  # noqa: BLE001
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        record["traceback"] = traceback.format_exc()
    finally:
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({k: record[k] for k in (
            "ok", "image", "ort_output_shape", "sim_output_shape", "sim_run_ms",
            "quant_error", "error_type", "error",
        ) if k in record}, ensure_ascii=False))
        sys.stdout.flush()
        sys.stderr.flush()
        # nncase's .NET finalizer has crashed after results in prior runs.
        os._exit(0 if record["ok"] else 1)


if __name__ == "__main__":
    raise SystemExit(main())