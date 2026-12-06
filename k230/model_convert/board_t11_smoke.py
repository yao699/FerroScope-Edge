#!/usr/bin/env python3
"""T11 board smoke: load trained T08 uint8 kmodel and run 3 inferences.

No camera, no AI2D, no NMS, no accuracy evaluation.  This measures only
kmodel loading and single-frame KPU/CPU runtime.  Output shape is [1,8,2100]
(4 classes + 4 box coordinates).
"""
import gc
import hashlib
import json
import time
import ubinascii

import nncase_runtime as nn
import ulab.numpy as np

KMODEL = "/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel"
RESULT = "/sdcard/model_convert/t11_board_result.json"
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
        "task": "T11",
        "board": "01Studio CanMV-K230-LP4-V3.0",
        "runtime": "CanMV v1.8-85-g80daa49 / MicroPython 3.4.0",
        "kmodel": KMODEL,
        "mode": "trained T08 uint8 PTQ: load + three inferences",
        "accuracy_evaluated": False,
        "camera_used": False,
        "preprocess_used": False,
        "nms_used": False,
        "input_shape": [1, 3, 320, 320],
        "input_dtype": "float32 zeros",
        "ok": False,
    }
    kpu = None
    try:
        gc.collect()
        record["mem_free_before_bytes"] = gc.mem_free()
        record["mem_alloc_before_bytes"] = getattr(gc, "mem_alloc", lambda: None)()
        sha, size = sha256_file(KMODEL)
        record["kmodel_size_bytes"] = size
        record["kmodel_sha256"] = sha
        emit("T11_KMODEL", {"size_bytes": size, "sha256": sha})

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
        emit("T11_LOAD", {
            "load_us": record["load_us"], "load_ms": record["load_ms"],
            "inputs_size": kpu.inputs_size(), "outputs_size": kpu.outputs_size(),
            "inputs_desc": inputs, "outputs_desc": outputs,
            "mem_free_after_load": gc.mem_free(),
        })

        x = np.zeros(SHAPE, dtype=np.float)
        runs = []
        for index in range(1, 4):
            tensor = nn.from_numpy(x)
            kpu.set_input_tensor(0, tensor)
            t4 = ticks_us()
            kpu.run()
            t5 = ticks_us()
            infer_us = us_diff(t5, t4)
            y = kpu.get_output_tensor(0).to_numpy()
            flat = y.flatten()
            run = {
                "run": index,
                "infer_us": infer_us,
                "infer_ms": round(infer_us / 1000.0, 3),
                "output_shape": [int(v) for v in y.shape],
                "output_dtype": str(y.dtype),
                "output_sha256": sha256_bytes(y.tobytes()),
                "output_size": len(flat),
                "output_first8": [float(flat[i]) for i in range(8)],
                "output_min": float(np.min(flat)),
                "output_max": float(np.max(flat)),
            }
            runs.append(run)
            emit("T11_INFER", {
                "run": index, "infer_ms": run["infer_ms"],
                "output_shape": run["output_shape"], "output_dtype": run["output_dtype"],
                "output_sha256": run["output_sha256"],
                "output_first8": run["output_first8"],
                "output_min": run["output_min"], "output_max": run["output_max"],
                "mem_free": gc.mem_free(),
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
        emit("T11_ERROR", {"type": type(exc).__name__, "error": str(exc)})
    finally:
        try:
            if kpu is not None:
                del kpu
            gc.collect()
            nn.shrink_memory_pool()
        except Exception:
            pass
        record["mem_free_after_bytes"] = gc.mem_free()
        record["mem_alloc_after_bytes"] = getattr(gc, "mem_alloc", lambda: None)()
        try:
            handle = open(RESULT, "w")
            handle.write(json.dumps(record))
            handle.close()
            emit("T11_RESULT_FILE", RESULT)
        except Exception as exc:
            emit("T11_RESULT_WRITE_ERROR", {"error": repr(exc)})
        emit("T11_DONE", {"ok": record.get("ok", False)})
    return 0 if record.get("ok") else 1


if __name__ == "__main__":
    main()