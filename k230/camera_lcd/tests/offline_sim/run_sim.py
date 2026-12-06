"""Offline end-to-end simulation of preview_lcd.py and capture_samples.py.

This proves the script control flow, file naming, manifests, CSV/JSON logging and
the host verifier work.  It is NOT a board test: all media calls are stubs and
the JPEGs are synthetic.  Never copy this output into samples/ as evidence.

Run from k230/camera_lcd:
    python tests/offline_sim/run_sim.py
"""

import glob
import json
import os
import runpy
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(HERE))
STUBS = os.path.join(HERE, "stubs")
OUT = os.path.join(HERE, "_out")
VERIFY = os.path.join(APP, "host", "verify_samples.py")


def patch_runtime():
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
    time.ticks_diff = lambda later, earlier: later - earlier
    time.sleep_ms = lambda ms: time.sleep(ms / 1000.0)
    os.exitpoint = lambda *args, **kwargs: None
    os.EXITPOINT_SLEEP = 1


def run_script(name, args):
    script = os.path.join(APP, name)
    old_argv = sys.argv
    sys.argv = [script] + args
    try:
        runpy.run_path(script, run_name="__main__")
    finally:
        sys.argv = old_argv


def load_only(pattern):
    files = sorted(glob.glob(pattern))
    if not files:
        raise AssertionError("missing output: " + pattern)
    with open(files[-1], "r", encoding="utf-8") as handle:
        return json.load(handle), files[-1]


def csv_rows(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        lines = [line for line in handle.read().splitlines() if line.strip()]
    return lines[1:]


def main():
    patch_runtime()
    sys.path.insert(0, STUBS)
    sys.path.insert(0, APP)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    sample_dir = os.path.join(OUT, "samples")
    log_dir = os.path.join(OUT, "logs")
    os.makedirs(sample_dir)
    os.makedirs(log_dir)

    from PIL import Image
    sim_jpeg = os.path.join(OUT, "synthetic_800x480.jpg")
    Image.new("RGB", (800, 480), (24, 64, 96)).save(sim_jpeg, quality=90)
    os.environ["K230_SIM"] = "1"
    os.environ["K230_SIM_FRAME_MS"] = "30"
    os.environ["K230_SIM_JPEG"] = sim_jpeg

    print("== simulation: preview_lcd.py (1.3 s, LCD stub) ==")
    run_script("preview_lcd.py", [
        "--preview-seconds", "1.3",
        "--sample-dir", sample_dir,
        "--log-dir", log_dir,
    ])
    preview, preview_path = load_only(os.path.join(log_dir, "preview_*_summary.json"))
    assert preview["simulated"] is True, preview
    assert preview["frames"] >= 10, preview
    assert preview["elapsed_s"] >= 1.2, preview
    assert preview["completed"] is True, preview
    assert preview["fps_avg"] > 0, preview
    preview_csv = sorted(glob.glob(os.path.join(log_dir, "preview_*.csv")))[-1]
    assert len(csv_rows(preview_csv)) >= 1, "preview CSV has no 1 Hz row"
    print("preview frames=%d elapsed=%.2fs fps_avg=%.1f csv_rows=%d" % (
        preview["frames"], preview["elapsed_s"], preview["fps_avg"],
        len(csv_rows(preview_csv))))

    print("== simulation: capture_samples.py (3 samples) ==")
    run_script("capture_samples.py", [
        "--count", "3",
        "--interval", "0.2",
        "--warmup-seconds", "0.05",
        "--quality", "90",
        "--sample-dir", sample_dir,
        "--log-dir", log_dir,
    ])
    capture, capture_path = load_only(os.path.join(log_dir, "capture_*_summary.json"))
    assert capture["simulated"] is True, capture
    assert capture["captured_count"] == 3, capture
    assert capture["completed"] is True, capture
    assert capture["frames"] >= 3, capture

    jpegs = sorted(glob.glob(os.path.join(sample_dir, "*.jpg")))
    assert len(jpegs) == 3, jpegs
    assert len(csv_rows(os.path.join(sample_dir, "manifest.csv"))) == 3
    with open(os.path.join(sample_dir, "manifest.jsonl"), "r", encoding="utf-8") as handle:
        assert len([line for line in handle if line.strip()]) == 3
    print("capture files=%d manifest_rows=3 fps_avg=%.1f" % (
        len(jpegs), capture["fps_avg"]))

    print("== host verifier on simulated samples ==")
    report_path = os.path.join(OUT, "verify_report.json")
    proc = subprocess.run(
        [sys.executable, VERIFY, "--dir", sample_dir, "--expect", "3",
         "--report", report_path],
        check=False, capture_output=True, text=True,
    )
    print(proc.stdout.strip())
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        raise AssertionError("verify_samples.py failed with %d" % proc.returncode)
    with open(report_path, "r", encoding="utf-8") as handle:
        report = json.load(handle)
    assert report["passed"] is True, report

    result = {
        "passed": True,
        "preview_summary": preview_path,
        "capture_summary": capture_path,
        "verify_report": report_path,
        "preview_fps_avg": preview["fps_avg"],
        "capture_fps_avg": capture["fps_avg"],
        "samples": len(jpegs),
        "note": "stubbed media, synthetic JPEGs; not board evidence",
    }
    print("SIM_RESULT " + json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())