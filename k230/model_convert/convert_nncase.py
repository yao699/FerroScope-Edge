#!/usr/bin/env python3
"""Compile the T05-equivalent YOLO11n ONNX to a K230 kmodel with NNCase 2.11.

The host has .NET 6/8/9 but the nncase 2.11 wheel hosts a .NET 7 compiler.
``DOTNET_ROLL_FORWARD=LatestMajor`` is set before importing nncase so the
compiler can run on the installed .NET 8/9 runtime.  This is recorded as an
environment workaround, not as a supported production toolchain.

If this fails, the JSON log is the authoritative failure record: stage,
exception type/message, nncase version and paths.  No kmodel is fabricated.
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
# The PyPI nncase wheel contains the generic compiler; the K230 target lives in
# the separate nncase-kpu wheel's nncase/modules/kpu directory.  Point the
# plugin loader at the copy installed in this isolated venv.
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
    parser = argparse.ArgumentParser(description="Compile ONNX to K230 kmodel with NNCase 2.11")
    parser.add_argument("--onnx", default="k230/model_convert/artifacts/yolo11n_320_t05_equivalent.onnx")
    parser.add_argument("--kmodel", default="k230/model_convert/artifacts/yolo11n_320_t05_equivalent.kmodel")
    parser.add_argument("--target", default="k230")
    parser.add_argument("--json", default="k230/model_convert/logs/nncase_compile.json")
    parser.add_argument("--dump-dir", default="k230/model_convert/logs/nncase_dump")
    args = parser.parse_args()

    onnx_path = Path(args.onnx).resolve()
    kmodel_path = Path(args.kmodel).resolve()
    json_path = Path(args.json).resolve()
    dump_dir = Path(args.dump_dir).resolve()
    json_path.parent.mkdir(parents=True, exist_ok=True)
    kmodel_path.parent.mkdir(parents=True, exist_ok=True)
    dump_dir.mkdir(parents=True, exist_ok=True)

    record = {
        "task": "T45",
        "onnx": str(onnx_path),
        "onnx_size_bytes": onnx_path.stat().st_size if onnx_path.is_file() else None,
        "onnx_sha256": sha256_file(onnx_path) if onnx_path.is_file() else None,
        "kmodel": str(kmodel_path),
        "target": args.target,
        "dotnet_roll_forward": os.environ.get("DOTNET_ROLL_FORWARD"),
        "python": sys.version.split()[0],
        "stage": "start",
        "ok": False,
    }

    started = time.perf_counter()
    try:
        import nncase

        record["nncase_version"] = importlib.metadata.version("nncase")
        record["stage"] = "compile_options"
        options = nncase.CompileOptions()
        options.target = args.target
        options.dump_dir = str(dump_dir)
        options.dump_ir = True

        record["stage"] = "compiler_init"
        compiler = nncase.Compiler(options)

        record["stage"] = "import_onnx"
        with onnx_path.open("rb") as handle:
            model = handle.read()
        compiler.import_onnx(model, nncase.ImportOptions())

        record["stage"] = "compile"
        compiler.compile()

        record["stage"] = "gencode"
        with kmodel_path.open("wb") as handle:
            compiler.gencode(handle)
        record["stage"] = "done"
        record["ok"] = kmodel_path.is_file() and kmodel_path.stat().st_size > 0
    except Exception as exc:  # noqa: BLE001 - evidence must capture every compiler failure
        record["stage"] = record.get("stage", "unknown")
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        record["traceback"] = traceback.format_exc()
        record["ok"] = False
    finally:
        record["elapsed_s"] = round(time.perf_counter() - started, 3)
        if kmodel_path.is_file():
            record["kmodel_size_bytes"] = kmodel_path.stat().st_size
            record["kmodel_sha256"] = sha256_file(kmodel_path)
        json_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({k: record[k] for k in ("ok", "stage", "nncase_version", "target", "onnx", "kmodel", "kmodel_size_bytes", "kmodel_sha256", "elapsed_s", "error_type", "error") if k in record}, ensure_ascii=False))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())