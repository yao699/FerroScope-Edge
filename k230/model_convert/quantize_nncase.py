#!/usr/bin/env python3
"""Create a uint8 PTQ K230 kmodel from the T45-equivalent YOLO11n ONNX.

The calibration set is synthetic (fixed-seed uniform noise), not real images.
It is sufficient for a speed/feasibility probe only; accuracy is meaningless.

This script records every compiler stage and writes a JSON log even on failure.
It never fabricates a kmodel: the output path is only reported after gencode.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_calibration(samples: int, seed: int) -> np.ndarray:
    rng = np.random.RandomState(seed)
    # NHWC is not needed: NNCase expects NCHW here.  The ONNX input is float32
    # [1,3,320,320], so calibration tensors use the same shape/dtype.
    return rng.rand(samples, 1, 3, 320, 320).astype(np.float32)


def main() -> int:
    parser = argparse.ArgumentParser(description="NNCase 2.11 uint8 PTQ for K230")
    parser.add_argument("--onnx", default="artifacts/yolo11n_320_t05_equivalent.onnx")
    parser.add_argument("--kmodel", default="artifacts/yolo11n_320_t05_uint8.kmodel")
    parser.add_argument("--json", default="logs/nncase_quantize.json")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--seed", type=int, default=20261130)
    parser.add_argument("--calibrate-method", choices=("Kld", "NoClip"), default="Kld")
    parser.add_argument("--quant-type", choices=("uint8", "int8"), default="uint8")
    parser.add_argument("--w-quant-type", choices=("uint8", "int8"), default="uint8")
    parser.add_argument("--input-mean", type=float, default=0.0)
    parser.add_argument("--input-std", type=float, default=1.0)
    parser.add_argument("--target", default="k230")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    json_path = Path(args.json).resolve()
    json_path.parent.mkdir(parents=True, exist_ok=True)
    kmodel_path.parent.mkdir(parents=True, exist_ok=True)

    record = {
        "task": "T51",
        "onnx": str(onnx_path),
        "onnx_size_bytes": onnx_path.stat().st_size if onnx_path.is_file() else None,
        "onnx_sha256": sha256_file(onnx_path) if onnx_path.is_file() else None,
        "kmodel": str(kmodel_path),
        "target": args.target,
        "synthetic_calibration": True,
        "accuracy_evaluated": False,
        "calibration": {
            "samples": args.samples,
            "seed": args.seed,
            "shape": [1, 3, 320, 320],
            "dtype": "float32",
            "distribution": "numpy RandomState.rand -> [0,1)",
            "real_data": False,
        },
        "quant_options": {
            "quant_type": args.quant_type,
            "w_quant_type": args.w_quant_type,
            "calibrate_method": args.calibrate_method,
            "input_mean": args.input_mean,
            "input_std": args.input_std,
            "samples_count": args.samples,
        },
        "dotnet_roll_forward": os.environ.get("DOTNET_ROLL_FORWARD"),
        "python": sys.version.split()[0],
        "stage": "start",
        "ok": False,
    }

    started = time.perf_counter()
    try:
        import nncase

        record["nncase_version"] = importlib.metadata.version("nncase")
        record["nncase_target_k230"] = bool(nncase.check_target(args.target))
        record["stage"] = "calibration"
        images = make_calibration(args.samples, args.seed)
        record["calibration"]["tensor_sha256"] = hashlib.sha256(images.tobytes()).hexdigest()

        record["stage"] = "compile_options"
        options = nncase.CompileOptions()
        options.target = args.target
        options.dump_ir = False

        record["stage"] = "compiler_init"
        compiler = nncase.Compiler(options)

        record["stage"] = "import_onnx"
        model = onnx_path.read_bytes()
        compiler.import_onnx(model, nncase.ImportOptions())

        record["stage"] = "ptq"
        ptq = nncase.PTQTensorOptions()
        ptq.samples_count = args.samples
        ptq.quant_type = args.quant_type
        ptq.w_quant_type = args.w_quant_type
        ptq.calibrate_method = args.calibrate_method
        ptq.input_mean = args.input_mean
        ptq.input_std = args.input_std
        # One input: each sample is [tensor]; set_tensor_data transposes this
        # into the flat tensor list expected by CalibrationDatasetProvider.
        ptq.set_tensor_data([[img] for img in images])
        compiler.use_ptq(ptq)

        record["stage"] = "compile"
        compiler.compile()

        record["stage"] = "gencode"
        with kmodel_path.open("wb") as handle:
            compiler.gencode(handle)
        record["stage"] = "done"
        record["ok"] = kmodel_path.is_file() and kmodel_path.stat().st_size > 0
    except Exception as exc:  # noqa: BLE001 - preserve the full failure chain
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        record["traceback"] = traceback.format_exc()
        record["ok"] = False
    finally:
        record["elapsed_s"] = round(time.perf_counter() - started, 3)
        if kmodel_path.is_file():
            record["kmodel_size_bytes"] = kmodel_path.stat().st_size
            record["kmodel_sha256"] = sha256_file(kmodel_path)
            with kmodel_path.open("rb") as handle:
                record["kmodel_header_hex"] = handle.read(16).hex()
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        k: record[k]
        for k in (
            "ok", "stage", "nncase_version", "target", "onnx", "kmodel",
            "kmodel_size_bytes", "kmodel_sha256", "kmodel_header_hex",
            "quant_options", "calibration", "elapsed_s", "error_type", "error",
        )
        if k in record
    }, ensure_ascii=False))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())