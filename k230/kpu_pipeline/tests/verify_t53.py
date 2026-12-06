#!/usr/bin/env python3
"""Static + evidence checks for T53.

Exit codes:
  0  code invariants pass AND a complete t53_summary.json is present
  2  code invariants pass but board evidence is missing/incomplete (BLOCKED)
  1  code invariant failure
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "k230" / "kpu_pipeline" / "steady_state.py"
EVID = ROOT / "k230" / "docs" / "evidence" / "t53"
SUMMARY = EVID / "t53_summary.json"
RUNS = EVID / "t53_runs.jsonl"


def main():
    text = SRC.read_text(encoding="utf-8")
    code_lines = [
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    ]
    checks = {
        "no_sensor_stop": not any("sensor.stop(" in line for line in code_lines),
        "model_loaded_once": "model_loads" in text and "load_yolo(" in text,
        "capture_once": "def capture_once" in text,
        "pulse_source": "class PulseSource" in text,
        "timing_fields": all(
            k in text
            for k in (
                "trigger_to_capture",
                "snapshot",
                "copy",
                "convert",
                "chw",
                "preprocess",
                "inference",
                "postprocess",
                "save",
                "total",
            )
        ),
        "uses_chn1_roi": "chn=CAM_CHN_ID_1" in text,
    }
    failures = [k for k, ok in checks.items() if not ok]
    if failures:
        print("T53_STATIC_FAIL " + ",".join(failures))
        return 1
    print("T53_STATIC_OK")

    if not SUMMARY.exists():
        print("T53_BLOCKED: no t53_summary.json (camera + KPU resets board)")
        if RUNS.exists():
            print("T53_RUNS_BYTES %d" % RUNS.stat().st_size)
        return 2

    data = json.loads(SUMMARY.read_text(encoding="utf-8"))
    required = ("count", "save_batch", "nosave_batch", "mem_free_samples")
    missing = [k for k in required if k not in data]
    if missing:
        print("T53_EVIDENCE_INCOMPLETE " + ",".join(missing))
        return 2
    if data.get("model_loads") != 1:
        print("T53_EVIDENCE_FAIL model_loads=%r" % data.get("model_loads"))
        return 2
    print("T53_EVIDENCE_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())