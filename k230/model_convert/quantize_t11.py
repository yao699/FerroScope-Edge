#!/usr/bin/env python3
"""T11 uint8/uint8 PTQ for the trained T08 YOLO11n ONNX.

Calibration source is the real K230 OV5647 v1 dataset, prepared by
prepare_t11_calibration.py.  It is not synthetic.

Accuracy is NOT evaluated in this task; the purpose is KPU kmodel generation,
board load/infer timing, and memory/flash feasibility.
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


def main() -> int:
    parser = argparse.ArgumentParser(description="T11 real-image uint8 PTQ")
    parser.add_argument("--onnx", default="../../algorithm/train/exports/t08_yolo11n_320.onnx")
    parser.add_argument("--calib-npy", default="artifacts/t11_calibration_64.npy")
    parser.add_argument("--calib-manifest", default="logs/t11_calibration_manifest.json")
    parser.add_argument("--kmodel", default="artifacts/t08_yolo11n_320_uint8.kmodel")
    parser.add_argument("--json", default="logs/t11_uint8_quantize.json")
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--calibrate-method", choices=("Kld", "NoClip"), default="Kld")
    parser.add_argument("--quant-type", choices=("uint8", "int8"), default="uint8")
    parser.add_argument("--w-quant-type", choices=("uint8", "int8"), default="uint8")
    parser.add_argument("--input-mean", type=float, default=0.0)
    parser.add_argument("--input-std", type=float, default=1.0)
    parser.add_argument("--target", default="k230")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    calib_path = Path(args.calib_npy).resolve()
    manifest_path = Path(args.calib_manifest).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    json_path = Path(args.json).resolve()
    kmodel_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    record = {
        "task": "T11",
        "onnx": str(onnx_path),
        "onnx_size_bytes": onnx_path.stat().st_size if onnx_path.is_file() else None,
        "onnx_sha256": sha256_file(onnx_path) if onnx_path.is_file() else None,
        "kmodel": str(kmodel_path),
        "target": args.target,
        "synthetic_calibration": False,
        "calibration_source": "dataset/raw/k230_ov5647/v1_20261130/images",
        "calibration": {
            "npy": str(calib_path),
            "npy_size_bytes": calib_path.stat().st_size if calib_path.is_file() else None,
            "npy_sha256": sha256_file(calib_path) if calib_path.is_file() else None,
            "manifest": str(manifest_path),
            "manifest_sha256": sha256_file(manifest_path) if manifest_path.is_file() else None,
            "samples": args.samples,
            "class_counts": manifest.get("class_counts", {}),
            "preprocess": manifest.get("preprocess", "unknown"),
            "source_files": len(manifest.get("images", [])),
        },
        "accuracy_evaluated": False,
        "quant_options": {
            "quant_type": args.quant_type,
            "w_quant_type": args.w_quant_type,
            "calibrate_method": args.calibrate_method,
            "percentile": None,
            "input_mean": args.input_mean,
            "input_std": args.input_std,
            "samples_count": args.samples,
        },
        "stage": "start",
        "ok": False,
    }
    started = time.perf_counter()
    try:
        images = np.load(calib_path)
        # Derive the expected shape from the tensor itself: the size is a model
        # property (320 for v9b, 512 for v9c), not something this script owns.
        expected = (args.samples, 1, 3) + tuple(images.shape[-2:])
        if tuple(images.shape) != expected:
            raise ValueError("calibration shape %r != %r" % (tuple(images.shape), expected))
        if images.dtype not in (np.float32, np.uint8):
            raise ValueError("calibration dtype %r not in (float32, uint8)" % (images.dtype,))
        if not np.isfinite(images).all():
            raise ValueError("calibration contains non-finite values")
        record["calibration"]["shape"] = list(images.shape)
        record["calibration"]["dtype"] = str(images.dtype)
        record["calibration"]["tensor_sha256"] = hashlib.sha256(images.tobytes()).hexdigest()
        record["calibration"]["range"] = [float(images.min()), float(images.max())]

        import nncase
        record["nncase_version"] = importlib.metadata.version("nncase")
        record["nncase_target_k230"] = bool(nncase.check_target(args.target))

        record["stage"] = "compile_options"
        options = nncase.CompileOptions()
        options.target = args.target
        options.dump_ir = False
        compiler = nncase.Compiler(options)

        record["stage"] = "import_onnx"
        compiler.import_onnx(onnx_path.read_bytes(), nncase.ImportOptions())

        record["stage"] = "ptq"
        ptq = nncase.PTQTensorOptions()
        ptq.samples_count = args.samples
        ptq.quant_type = args.quant_type
        ptq.w_quant_type = args.w_quant_type
        ptq.calibrate_method = args.calibrate_method
        ptq.input_mean = args.input_mean
        ptq.input_std = args.input_std
        ptq.set_tensor_data([[img] for img in images])
        compiler.use_ptq(ptq)

        record["stage"] = "compile"
        compiler.compile()
        record["stage"] = "gencode"
        with kmodel_path.open("wb") as handle:
            compiler.gencode(handle)
        record["stage"] = "done"
        record["ok"] = kmodel_path.is_file() and kmodel_path.stat().st_size > 0
    except Exception as exc:  # noqa: BLE001
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        record["traceback"] = traceback.format_exc()
    finally:
        record["elapsed_s"] = round(time.perf_counter() - started, 3)
        if kmodel_path.is_file():
            record["kmodel_size_bytes"] = kmodel_path.stat().st_size
            record["kmodel_sha256"] = sha256_file(kmodel_path)
            with kmodel_path.open("rb") as handle:
                record["kmodel_header_hex"] = handle.read(16).hex()
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        k: record[k] for k in (
            "ok", "stage", "nncase_version", "target", "onnx", "onnx_sha256",
            "kmodel", "kmodel_size_bytes", "kmodel_sha256", "kmodel_header_hex",
            "calibration", "quant_options", "elapsed_s", "error_type", "error",
        ) if k in record
    }, ensure_ascii=False))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())