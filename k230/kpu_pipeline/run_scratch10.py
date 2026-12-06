"""Run 10 scratch frames with the current v4 baseline on K230."""
import sys

sys.path.insert(0, "/sdcard/kpu_pipeline")
import t13_pipeline as t

for i in range(10):
    payload, rc, path = t.run([
        "--trigger", "software_bench",
        "--out-dir", "/sdcard/kpu_pipeline/runs",
        "--conf", "0.25",
    ])
    dets = payload.get("detections", [])
    print("RUN", i, payload.get("status"), len(dets), [d.get("label") for d in dets])
print("DONE10")