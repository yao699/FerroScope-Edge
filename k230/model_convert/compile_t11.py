#!/usr/bin/env python3
"""Compile the T08 trained YOLO11n ONNX to a float32 K230 kmodel (FP32 control).

This is the non-quantized control for T11; it is not the real-time candidate.
Every stage is recorded in JSON even on failure; no kmodel is fabricated.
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
    parser = argparse.ArgumentParser(description="T11 FP32 K230 kmodel compile")
    parser.add_argument("--onnx", default="../../algorithm/train/exports/t08_yolo11n_320.onnx")
    parser.add_argument("--kmodel", default="artifacts/t08_yolo11n_320_fp32.kmodel")
    parser.add_argument("--json", default="logs/t11_fp32_compile.json")
    parser.add_argument("--target", default="k230")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    json_path = Path(args.json).resolve()
    kmodel_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    record = {
        "task": "T11",
        "mode": "FP32 control (not real-time evidence)",
        "onnx": str(onnx_path),
        "onnx_size_bytes": onnx_path.stat().st_size if onnx_path.is_file() else None,
        "onnx_sha256": sha256_file(onnx_path) if onnx_path.is_file() else None,
        "kmodel": str(kmodel_path),
        "target": args.target,
        "nncase_version": None,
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
        options = nncase.CompileOptions()
        options.target = args.target
        options.dump_ir = False
        compiler = nncase.Compiler(options)
        record["stage"] = "import_onnx"
        compiler.import_onnx(onnx_path.read_bytes(), nncase.ImportOptions())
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
            "kmodel", "kmodel_size_bytes", "kmodel_sha256", "elapsed_s",
            "error_type", "error",
        ) if k in record
    }, ensure_ascii=False))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())