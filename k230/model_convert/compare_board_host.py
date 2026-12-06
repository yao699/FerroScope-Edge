"""Compare the T48 board runtime result with ONNX Runtime on the same input.

This is a PC-side spot check. It does not prove board latency or end-to-end
detection quality; it only checks that the board's kmodel output values agree
with ORT at the points recorded by the board script.
"""

import argparse
import hashlib
import json
import os

import numpy as np
import onnxruntime as ort


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def build_input():
    base = np.sin(np.arange(307200, dtype=np.float32) * 0.001) * 0.5
    return base.reshape(1, 3, 320, 320)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--board-json", default="logs/board_smoke_result.json")
    parser.add_argument(
        "--onnx",
        default="artifacts/yolo11n_320_t05_equivalent.onnx",
    )
    parser.add_argument("--out", default="logs/board_host_compare.json")
    args = parser.parse_args()

    with open(args.board_json, "r", encoding="utf-8") as handle:
        board = json.load(handle)

    x = build_input()
    session = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    y = session.run(None, {session.get_inputs()[0].name: x})[0]
    flat = y.reshape(-1)

    record = {
        "task": "T48",
        "kind": "PC-side spot check; not board latency/accuracy",
        "board_result": args.board_json,
        "onnx": args.onnx,
        "input_shape": list(x.shape),
        "host_input_sha256": sha256_bytes(x.tobytes()),
        "host_input_first4": [float(v) for v in x.reshape(-1)[:4]],
        "output_shape": list(y.shape),
        "host_output_sha256": sha256_bytes(y.tobytes()),
        "host_output_first8": [float(v) for v in flat[:8]],
        "host_output_last4": [float(v) for v in flat[-4:]],
        "host_output_min": float(flat.min()),
        "host_output_max": float(flat.max()),
        "board_output_sha256": board.get("output_sha256"),
        "board_output_first8": board.get("output_first8"),
        "board_output_last4": board.get("output_last4"),
        "board_output_min": board.get("output_min"),
        "board_output_max": board.get("output_max"),
    }

    b8 = board.get("output_first8") or []
    h8 = record["host_output_first8"]
    bl4 = board.get("output_last4") or []
    hl4 = record["host_output_last4"]
    record["first8_max_abs_diff"] = (
        max(abs(float(a) - float(b)) for a, b in zip(b8, h8)) if len(b8) == 8 else None
    )
    record["last4_max_abs_diff"] = (
        max(abs(float(a) - float(b)) for a, b in zip(bl4, hl4)) if len(bl4) == 4 else None
    )
    record["min_abs_diff"] = (
        abs(float(board["output_min"]) - record["host_output_min"])
        if board.get("output_min") is not None
        else None
    )
    record["max_abs_diff"] = (
        abs(float(board["output_max"]) - record["host_output_max"])
        if board.get("output_max") is not None
        else None
    )
    record["hashes_equal"] = record["board_output_sha256"] == record["host_output_sha256"]
    record["note"] = (
        "Hashes differ because float32 values differ at byte level; values are "
        "compared at the recorded output points. This is not a full-array max-abs "
        "comparison and not a substitute for T13."
    )

    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps(record, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()