"""K230 synthetic stream for PC-host live-link testing.

This does not run the camera or the KPU. It sends valid ``k230.detection.v1``
frames over UART2 to the P4 bridge, which forwards them to C5/MQTT.
"""

import time

import ujson
from machine import Pin, UART

DEVICE = "k230-stream-test"
MODEL = "synthetic-v1"
FRAMES = 12
INTERVAL_S = 2


def frame(i: int) -> dict:
    ts = "2026-12-03T21:59:%02d+08:00" % (i % 60)
    return {
        "schema": "k230.detection.v1",
        "message_id": "%s:%03d" % (DEVICE, i),
        "device": {
            "device_id": DEVICE,
            "board": "01Studio CanMV-K230-LP4-V3.0",
            "firmware": "CanMV v1.8-85",
            "run_id": "stream_%03d" % i,
        },
        "model": {
            "name": MODEL,
            "version": "synthetic",
            "input_size": [320, 320],
            "quantization": "none",
            "class_names": ["scratch", "dent", "stain"],
        },
        "trigger": {
            "trigger_id": i,
            "trigger_timestamp": ts,
            "trigger_source": "software",
            "clock_synced": False,
        },
        "capture": {
            "trigger_id": i,
            "trigger_timestamp": ts,
            "capture_latency_ms": 1.0,
            "image_sha256": "0" * 64,
            "image_bytes": 0,
            "roi": [400, 300],
            "conf_threshold": 0.5,
            "nms_iou": 0.45,
        },
        "result": {
            "status": "no_detection",
            "count": 0,
            "is_defect": False,
            "max_score": 0.0,
        },
        "detections": [],
        "timing_ms": {"total": 1.0, "inference": 0.0},
        "error": None,
    }


def main() -> None:
    uart = UART(2, baudrate=115200, tx=Pin(44), rx=Pin(45))
    print("K230_STREAM_READY uart=2 tx=44 rx=45 baud=115200 frames=%d" % FRAMES)
    for i in range(1, FRAMES + 1):
        payload = (ujson.dumps(frame(i)) + "\n").encode()
        n = uart.write(payload)
        print("K230_STREAM_SENT seq=%d bytes=%s" % (i, n))
        time.sleep(INTERVAL_S)
    print("K230_STREAM_DONE")


main()