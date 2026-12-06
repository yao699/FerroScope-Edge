import sys
sys.path.append("/sdcard/kpu_pipeline")
import json
import protocol_v1
import serial_upload

payload = {
    "task": "T13", "run_id": "t16smoke", "board": "01Studio CanMV-K230-LP4-V3.0",
    "trigger_source": "software_bench", "trigger_id": 3,
    "trigger_timestamp": "2025-01-01 00:00:03",
    "kmodel": "/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel",
    "labels": ["scratch", "dent", "crack", "stain"],
    "roi": [400, 300], "model_input": [320, 320], "conf": 0.25, "nms": 0.45,
    "status": "ok", "error": None,
    "image_sha256": "0" * 64, "image_bytes": 100, "image_path": "/sdcard/x.jpg",
    "detections": [{"class_id": 2, "label": "crack", "score": 0.5,
                    "x": 1.0, "y": 2.0, "w": 3.0, "h": 4.0}],
    "timings_ms": {"trigger_to_capture": 11, "inference": 20, "total": 1856},
}
msg = protocol_v1.build_v1(payload)
print("T16_BOARD_STATUS", msg["result"]["status"], msg["result"]["count"],
      msg["capture"]["trigger_id"], msg["capture"]["capture_latency_ms"])
print("T16_BOARD_LINE_BYTES", len(protocol_v1.to_line(msg).encode("utf-8")))
report = serial_upload.Uploader(serial_upload.StdoutTransport(), retries=0).send(msg)
print("T16_BOARD_UPLOAD", json.dumps(report))

timeout = {
    "task": "T13", "run_id": "t16timeout", "trigger_source": "gpio",
    "status": "timeout", "error": "no trigger event within 1.000 s",
    "trigger_id": None, "trigger_timestamp": None, "roi": [400, 300],
    "timings_ms": {"wait_trigger": 1000, "inference": 0, "total": 1001},
}
tmsg = protocol_v1.build_v1(timeout)
print("T16_BOARD_TIMEOUT", tmsg["result"]["status"],
      protocol_v1.is_uploadable(tmsg))
print("T16_BOARD_TIMEOUT_UPLOAD",
      json.dumps(serial_upload.Uploader(serial_upload.StdoutTransport(),
                                        retries=0).send(tmsg)))
print("T16_BOARD_DONE")