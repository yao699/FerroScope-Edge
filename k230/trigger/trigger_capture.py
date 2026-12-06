"""T36 board-side entry point: one camera capture per accepted trigger.

Run on CanMV (real board):
    python trigger_capture.py --pin 52 --edge falling --debounce-ms 10 \
        --release-ms 20 --max-triggers 1 --timeout-s 30

The script maps the pin through FPIOA, polls it at 1 ms, runs the debounce /
one-shot state machine, snapshots one frame per accepted occlusion, and writes
both JSONL and CSV logs.  It does not claim a hardware pass: the trigger input
and sensor are verified separately by t37.
"""

import os
import sys
import time
import json

# On the board both directories are deployed under /sdcard.  On the host this
# allows a syntax check / probe from the repository tree as well.
try:
    _HERE = os.path.dirname(__file__)
except Exception:
    _HERE = "/sdcard/trigger"
for _candidate in ("/sdcard/camera_lcd", os.path.join(_HERE, "..", "camera_lcd")):
    if _candidate not in sys.path:
        sys.path.append(_candidate)

import cli_utils
import fps_stats
import app_common as ac
import trigger_logic
import board_pin

DEFAULTS = {
    "pin": 52,
    "edge": "falling",
    "debounce_ms": 10,
    "release_ms": 20,
    "camera_id": 2,
    "width": 800,
    "height": 480,
    "quality": 90,
    "max_triggers": 0,
    "timeout_s": 0.0,
    "poll_ms": 1,
    "out_dir": "/sdcard/trigger/captures",
    "log_dir": "/sdcard/trigger/logs",
    "manual_exposure_us": None,
    "manual_gain_db": None,
    "probe": False,
}


def _camera_opts(opts):
    return {
        "camera_id": opts["camera_id"],
        "width": opts["width"],
        "height": opts["height"],
        "hmirror": False,
        "vflip": False,
        "manual_exposure_us": opts["manual_exposure_us"],
        "manual_gain_db": opts["manual_gain_db"],
    }


def _append_csv(path, record):
    need_header = False
    try:
        os.stat(path)
    except OSError:
        need_header = True
    with open(path, "a") as handle:
        if need_header:
            handle.write(trigger_logic.csv_header() + "\n")
        handle.write(trigger_logic.csv_row(record) + "\n")


def _capture_one(sensor, event, opts, csv_path):
    """Capture one frame and return the T36 record.  Never raises for a save error."""
    path = ac.join_path(
        opts["out_dir"],
        "trigger_%04d_%s.jpg" % (event.trigger_id, fps_stats.timestamp_slug()),
    )
    # F-03: this wall-clock text must be sampled after the event was accepted
    # and before snapshot(), not after the JPEG has been written.
    capture_timestamp = fps_stats.timestamp_text()
    capture_latency_ms = trigger_logic.ticks_diff(
        time.ticks_ms(), event.edge_ms
    )
    capture_ok = False
    capture_bytes = 0
    error = ""
    try:
        image = sensor.snapshot()
        try:
            image.save(path, quality=opts["quality"])
        except TypeError:
            image.save(path)
        capture_bytes = ac.stat_size(path)
        capture_ok = capture_bytes > 0
    except Exception as exc:
        error = repr(exc)

    latency_ms = trigger_logic.ticks_diff(time.ticks_ms(), event.edge_ms)
    record = trigger_logic.event_record(
        event,
        latency_ms,
        capture_ok,
        capture_path=path,
        capture_bytes=capture_bytes,
        timestamp_text=capture_timestamp,
        pin=opts["pin"],
        edge=opts["edge"],
        debounce_ms=opts["debounce_ms"],
        release_ms=opts["release_ms"],
    )
    # Latency to the start of the snapshot, versus full capture service time.
    record["capture_latency_ms"] = round(float(capture_latency_ms), 3)
    record["capture_service_ms"] = trigger_logic.ticks_diff(
        time.ticks_ms(), event.timestamp_ms
    )
    record["exposure_us"] = ac.read_exposure(sensor)
    record["gain_db"] = ac.read_gain(sensor)
    if error:
        record["error"] = error
    if capture_ok:
        try:
            record["sha256"] = ac.sha256_file(path)
        except Exception:
            record["sha256"] = None
    _append_csv(csv_path, record)
    return record


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    opts = cli_utils.parse_opts(argv, DEFAULTS)
    trigger_logic.validate_config(
        opts["pin"], opts["edge"], opts["debounce_ms"], opts["release_ms"]
    )

    out_dir = opts["out_dir"]
    log_dir = opts["log_dir"]
    ac.ensure_dir(out_dir)
    ac.ensure_dir(log_dir)

    pin_obj = None
    sensor = None
    media_started = False
    rc = 0
    jsonl_path = ac.join_path(log_dir, "trigger_log.jsonl")
    csv_path = ac.join_path(log_dir, "trigger_log.csv")
    summary_path = ac.join_path(log_dir, "trigger_summary.json")

    try:
        pin_obj, pin_info = board_pin.setup_input_pin(opts["pin"], opts["edge"])
        ac.emit("T36_PIN", pin_info)
        if opts["probe"]:
            ac.emit("T36_PROBE_DONE", {"pin": opts["pin"], "edge": opts["edge"]})
            return 0

        sensor = ac.open_sensor(_camera_opts(opts))
        ac.start_media(sensor)
        media_started = True

        trigger = trigger_logic.DebouncedTrigger(
            pin=opts["pin"],
            edge=opts["edge"],
            debounce_ms=opts["debounce_ms"],
            release_ms=opts["release_ms"],
        )
        timeout_ms = int(float(opts["timeout_s"]) * 1000)
        session = trigger_logic.TriggerSession(trigger, timeout_ms=timeout_ms)
        stats = trigger_logic.TriggerStats()
        max_triggers = int(opts["max_triggers"])
        poll_ms = int(opts["poll_ms"])

        ac.emit(
            "T36_START",
            {
                "task": "T36",
                "pin": opts["pin"],
                "edge": opts["edge"],
                "debounce_ms": opts["debounce_ms"],
                "release_ms": opts["release_ms"],
                "max_triggers": max_triggers,
                "timeout_ms": timeout_ms,
                "camera_id": opts["camera_id"],
                "width": opts["width"],
                "height": opts["height"],
                "out_dir": out_dir,
                "log_dir": log_dir,
            },
        )

        while True:
            event = session.poll(pin_obj.value(), time.ticks_ms())
            if event is not None:
                record = _capture_one(sensor, event, opts, csv_path)
                stats.record(record["latency_ms"], record["capture_ok"])
                ac.append_jsonl(jsonl_path, record)
                ac.emit("T36_TRIGGER", record)
                if max_triggers > 0 and trigger.triggered_count >= max_triggers:
                    break
            if session.timed_out:
                ac.emit(
                    "T36_TIMEOUT",
                    {
                        "task": "T36",
                        "pin": opts["pin"],
                        "timeout_ms": timeout_ms,
                        "triggers": trigger.triggered_count,
                    },
                )
                rc = 2
                break
            time.sleep_ms(poll_ms)

        summary = stats.summary()
        summary.update(
            {
                "task": "T36",
                "pin": opts["pin"],
                "edge": opts["edge"],
                "debounce_ms": opts["debounce_ms"],
                "release_ms": opts["release_ms"],
                "max_triggers": max_triggers,
                "timeout_ms": timeout_ms,
                "trigger_count": trigger.triggered_count,
                "timed_out": session.timed_out,
                "completed": trigger_logic.run_completed(
                    rc,
                    session.timed_out,
                    max_triggers,
                    trigger.triggered_count,
                    stats.captures_failed,
                ),
            }
        )
        ac.write_json(summary_path, summary)
        ac.emit("T36_RESULT", summary)
        return rc
    except KeyboardInterrupt:
        ac.emit("T36_ABORT", {"reason": "KeyboardInterrupt", "pin": opts["pin"]})
        return 130
    except Exception as exc:
        ac.emit("T36_ERROR", {"error": repr(exc), "pin": opts["pin"]})
        return 1
    finally:
        ac.stop_all(sensor, None, False, media_started)


if __name__ == "__main__":
    sys.exit(main())