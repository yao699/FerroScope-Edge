#!/usr/bin/env python3
"""Board-side smoke test for the T51 uint8 K230 kmodel.

Loads the quantized kmodel on a real K230 via nncase_runtime, runs three
inferences with a deterministic uint8 input, and writes a JSON result.
No camera, no AI2D, no NMS, no accuracy evaluation.
"""
import gc
import hashlib
import json
import os
import time
import ubinascii

import nncase_runtime as nn
import ulab.numpy as np

KMODEL = "/sdcard/model_convert/yolo11n_320_t05_uint8.kmodel"
RESULT = "/sdcard/model_convert/board_quant_result.json"
SHAPE = (1, 3, 320, 320)


def ticks_us():
    try:
        return time.ticks_us()
    except AttributeError:
        return time.ticks_ms() * 1000


def us_diff(later, earlier):
    value = later - earlier
    if value < 0:
        value += 1 << 30
    return value


def now_text():
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    except Exception:
        return "unknown"


def emit(tag, obj):
    print(tag, json.dumps(obj))


def sha256_file(path):
    digest = hashlib.sha256()
    total = 0
    handle = open(path, "rb")
    try:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    finally:
        handle.close()
    return ubinascii.hexlify(digest.digest()).decode(), total


def sha256_bytes(data):
    return ubinascii.hexlify(hashlib.sha256(data).digest()).decode()


def main():
    record = {
        "task": "T51",
        "board": "01Studio CanMV-K230-LP4-V3.0",
        "runtime": "CanMV v1.8-85-g80daa49 / MicroPython 3.4.0",
        "kmodel": KMODEL,
        "mode": "uint8 PTQ kmodel: load + three inferences",
        "synthetic_calibration": True,
        "accuracy_evaluated": False,
        "camera_used": False,
        "preprocess_used": False,
        "nms_used": False,
        "started": now_text(),
        "ok": False,
    }
    kpu = None

    try:
        gc.collect()
        record["mem_free_before_bytes"] = gc.mem_free()
        sha, size = sha256_file(KMODEL)
        record["kmodel_size_bytes"] = size
        record["kmodel_sha256"] = sha
        emit("T51_KMODEL", {"size_bytes": size, "sha256": sha})

        kpu = nn.kpu()
        t0 = ticks_us()
        kpu.load_kmodel(KMODEL)
        t1 = ticks_us()
        record["load_us"] = us_diff(t1, t0)
        record["load_ms"] = round(record["load_us"] / 1000.0, 3)
        inputs = [kpu.inputs_desc(i) for i in range(kpu.inputs_size())]
        outputs = [kpu.outputs_desc(i) for i in range(kpu.outputs_size())]
        record["inputs_desc"] = inputs
        record["outputs_desc"] = outputs
        emit("T51_LOAD", {
            "load_us": record["load_us"],
            "load_ms": record["load_ms"],
            "inputs_size": kpu.inputs_size(),
            "outputs_size": kpu.outputs_size(),
            "inputs_desc": inputs,
            "outputs_desc": outputs,
        })

        # Deterministic zero input: the goal is runtime speed, not detection.
        x = np.zeros(SHAPE, dtype=np.uint8)
        try:
            record["input_sha256"] = sha256_bytes(x.tobytes())
        except Exception as exc:
            record["input_sha256"] = "unavailable: %s" % repr(exc)
        record["input_shape"] = [1, 3, 320, 320]
        record["input_dtype"] = "uint8"

        runs = []
        for run_index in range(1, 4):
            tensor = nn.from_numpy(x)
            kpu.set_input_tensor(0, tensor)
            t4 = ticks_us()
            kpu.run()
            t5 = ticks_us()
            infer_us = us_diff(t5, t4)
            infer_ms = round(infer_us / 1000.0, 3)
            y = kpu.get_output_tensor(0).to_numpy()
            shape = [int(v) for v in y.shape]
            flat = y.flatten()
            try:
                out_sha = sha256_bytes(y.tobytes())
            except Exception as exc:
                out_sha = "unavailable: %s" % repr(exc)
            run_record = {
                "run": run_index,
                "infer_us": infer_us,
                "infer_ms": infer_ms,
                "output_shape": shape,
                "output_dtype": str(y.dtype),
                "output_sha256": out_sha,
                "output_size": len(flat),
                "output_first8": [float(flat[i]) for i in range(8)],
                "output_min": float(np.min(flat)),
                "output_max": float(np.max(flat)),
            }
            runs.append(run_record)
            emit("T51_INFER", {
                "run": run_index,
                "load_ms": record["load_ms"],
                "infer_ms": infer_ms,
                "output_shape": shape,
                "output_dtype": str(y.dtype),
                "output_sha256": out_sha,
                "output_first8": run_record["output_first8"],
                "output_min": run_record["output_min"],
                "output_max": run_record["output_max"],
            })

        record["runs"] = runs
        record["infer_ms"] = runs[0]["infer_ms"]
        record["output_shape"] = runs[0]["output_shape"]
        record["output_dtype"] = runs[0]["output_dtype"]
        record["output_sha256"] = runs[0]["output_sha256"]
        record["ok"] = True
    except Exception as exc:
        record["error_type"] = type(exc).__name__
        record["error"] = str(exc)
        emit("T51_ERROR", {"type": type(exc).__name__, "error": str(exc)})
    finally:
        try:
            if kpu is not None:
                del kpu
            gc.collect()
            nn.shrink_memory_pool()
        except Exception:
            pass
        record["mem_free_after_bytes"] = gc.mem_free()
        record["finished"] = now_text()
        try:
            handle = open(RESULT, "w")
            handle.write(json.dumps(record))
            handle.close()
            emit("T51_RESULT_FILE", RESULT)
        except Exception as exc:
            emit("T51_RESULT_WRITE_ERROR", {"error": repr(exc)})
        emit("T51_DONE", {"ok": record.get("ok", False)})

    return 0 if record.get("ok") else 1


if __name__ == "__main__":
    main()