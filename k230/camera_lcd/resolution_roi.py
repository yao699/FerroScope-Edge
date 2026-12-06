"""T39: capture-resolution / ROI baseline on a real K230 + OV5647.

Run on the board (CanMV MicroPython), e.g. from the REPL:

    import resolution_roi
    resolution_roi.main([])

or with options:

    resolution_roi.main(["--modes", "800x480,1280x720,1920x1080",
                         "--frames", "30",
                         "--out-dir", "/sdcard/resolution_roi"])

For each mode the script:
  * opens the sensor, captures one still JPEG (for FOV/px-per-mm work),
  * measures snapshot and save latency plus JPEG size,
  * captures N frames back-to-back and reports FPS / frame-time percentiles,
  * records gc.mem_free() before/after,
  * catches unsupported modes and marks them supported=false instead of
    inventing numbers.

On CanMV v1.8-85, 1280x720 / 1920x1080 RGB565 snapshots reset the board when
`.copy()`/`.compress()` allocates a second full-size frame.  Use
`--pixformat gray` for those modes; grayscale still gives valid FOV/px-per-mm
and timing data, while 800x480 stays RGB565.

It does NOT claim a physical scale.  FOV and px/mm require a known target
(ruler/checkerboard) and are computed by host/analyze_resolution_roi.py from
the measured pixel span and target size.
"""

import gc
import os

import app_common as ac
import cli_utils
import fps_stats
import resolution_logic as rl


DEFAULTS = {
    "camera_id": 2,
    "modes": "800x480,1280x720,1920x1080",
    "frames": 30,
    "warmup_ms": 1500,
    "quality": 90,
    "pixformat": "rgb565",
    "out_dir": "/sdcard/resolution_roi",
    "manual_exposure_us": None,
    "manual_gain_db": None,
    "roi_width": 400,
    "roi_height": 300,
    "model_inputs": "320,416,512",
    "hmirror": False,
    "vflip": False,
}

CSV_FIELDS = (
    "mode", "pixformat", "supported", "image_width", "image_height", "pixels",
    "image_file", "image_bytes", "image_sha256", "snapshot_ms", "save_ms",
    "fps_30", "frame_ms_p50", "frame_ms_p95", "frames", "exposure_us",
    "gain_db", "mem_free_before", "mem_free_after", "error",
)


def _image_size(img):
    width = getattr(img, "width", None)
    if callable(width):
        width = width()
    height = getattr(img, "height", None)
    if callable(height):
        height = height()
    return width, height


def _mem_free():
    try:
        gc.collect()
        return gc.mem_free()
    except Exception:
        return None


def _csv_value(value):
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", " ")
    if "," in text or '"' in text:
        text = '"' + text.replace('"', '""') + '"'
    return text


def _write_csv(path, rows):
    with open(path, "w") as handle:
        handle.write(",".join(CSV_FIELDS) + "\n")
        for row in rows:
            handle.write(",".join(_csv_value(row.get(key)) for key in CSV_FIELDS) + "\n")


def _sensor_opts(opts, width, height):
    return {
        "camera_id": opts["camera_id"],
        "width": width,
        "height": height,
        "manual_exposure_us": opts["manual_exposure_us"],
        "manual_gain_db": opts["manual_gain_db"],
        "hmirror": bool(opts["hmirror"]),
        "vflip": bool(opts["vflip"]),
        "to_ide": False,
    }


def _measure_mode(mode, opts, frames):
    """Return one record; never raise for an unsupported mode."""
    width, height = mode
    record = {
        "mode": "%dx%d" % (width, height),
        "pixformat": opts["pixformat"],
        "image_width": width,
        "image_height": height,
        "pixels": width * height,
        "supported": False,
        "frames": int(frames),
        "simulated": ac.is_sim(),
    }
    sensor = None
    media_started = False
    try:
        sensor_opts = _sensor_opts(opts, width, height)
        sensor = ac.open_sensor(sensor_opts)
        if opts["pixformat"] == "gray":
            sensor.set_pixformat(ac.Sensor.GRAYSCALE)
        ac.start_media(sensor)
        media_started = True
        fps_stats.sleep_ms(int(opts["warmup_ms"]))
        record["exposure_range_us"] = ac.read_exposure_range(sensor)

        before = _mem_free()
        record["mem_free_before"] = before

        t0 = fps_stats.ticks_ms()
        still = sensor.snapshot()
        t1 = fps_stats.ticks_ms()
        record["snapshot_ms"] = fps_stats.ticks_diff(t1, t0)
        image_width, image_height = _image_size(still)
        if image_width:
            record["image_width"] = image_width
            record["image_height"] = image_height
            record["pixels"] = image_width * image_height

        # Keep the pixels after sensor.stop(); the live snapshot buffer is not
        # safe to save once the pipeline is torn down (it reads back black).
        still_copy = still.copy()
        name = "mode_%dx%d.jpg" % (width, height)
        path = ac.join_path(opts["out_dir"], name)
        record["image_file"] = name

        frame_times = []
        first_at = fps_stats.ticks_ms()
        for _ in range(int(frames)):
            frame_t0 = fps_stats.ticks_ms()
            sensor.snapshot()
            frame_t1 = fps_stats.ticks_ms()
            frame_times.append(fps_stats.ticks_diff(frame_t1, frame_t0))
        last_at = fps_stats.ticks_ms()
        elapsed = fps_stats.ticks_diff(last_at, first_at)
        record["fps_30"] = round((len(frame_times) - 1) * 1000.0 / elapsed, 3) if elapsed > 0 else None
        record["frame_ms_p50"] = fps_stats.percentile(frame_times, 50)
        record["frame_ms_p95"] = fps_stats.percentile(frame_times, 95)
        record["elapsed_ms"] = elapsed
        record["exposure_us"] = ac.read_exposure(sensor)
        record["gain_db"] = ac.read_gain(sensor)
        record["mem_free_after"] = _mem_free()

        # Saving a JPEG while the sensor is streaming resets the board's USB
        # CDC on the tested CanMV v1.8-85 image.  Stop the pipeline first; the
        # snapshot buffer remains valid long enough to save after stop.
        ac.stop_all(sensor, None, False, media_started)
        sensor = None
        media_started = False

        t2 = fps_stats.ticks_ms()
        try:
            still_copy.save(path, quality=int(opts["quality"]))
        except TypeError:
            still_copy.save(path)
        t3 = fps_stats.ticks_ms()
        record["save_ms"] = fps_stats.ticks_diff(t3, t2)
        record["image_bytes"] = ac.stat_size(path)
        record["image_sha256"] = ac.sha256_file(path)
        record["supported"] = True
        record["measured"] = True
    except Exception as exc:
        record["supported"] = False
        record["measured"] = False
        record["error"] = "%s: %s" % (type(exc).__name__, exc)
        print("T39_MODE_ERROR %s" % record["error"])
    finally:
        ac.stop_all(sensor, None, False, media_started)
        fps_stats.sleep_ms(200)
    return record


def main(argv=None):
    argv = list(argv or [])
    opts = cli_utils.parse_opts(argv, DEFAULTS)
    modes = rl.parse_mode_list(opts["modes"])
    model_inputs = rl.parse_int_list(opts["model_inputs"])
    frames = int(opts["frames"])
    if frames < 2:
        raise ValueError("--frames must be >= 2")
    ac.ensure_dir(opts["out_dir"])

    stamp = fps_stats.timestamp_slug()
    rows = []
    ac.emit("T39_START", {
        "task": "T39",
        "board": ac.board_metadata(_sensor_opts(opts, 800, 480)),
        "modes": ["%dx%d" % m for m in modes],
        "frames": frames,
        "pixformat": opts["pixformat"],
        "roi_width": int(opts["roi_width"]),
        "roi_height": int(opts["roi_height"]),
        "model_inputs": model_inputs,
        "manual_exposure_us": opts["manual_exposure_us"],
        "manual_gain_db": opts["manual_gain_db"],
        "out_dir": opts["out_dir"],
        "simulated": ac.is_sim(),
    })

    for mode in modes:
        record = _measure_mode(mode, opts, frames)
        rows.append(record)
        ac.emit("T39_MODE", record)
        ac.append_jsonl(ac.join_path(opts["out_dir"], "metrics.jsonl"), record)

    _write_csv(ac.join_path(opts["out_dir"], "metrics.csv"), rows)
    summary = {
        "task": "T39",
        "stamp": stamp,
        "board": ac.board_metadata(_sensor_opts(opts, 800, 480)),
        "modes_requested": ["%dx%d" % m for m in modes],
        "frames_per_mode": frames,
        "roi_width": int(opts["roi_width"]),
        "roi_height": int(opts["roi_height"]),
        "model_inputs": model_inputs,
        "rows": rows,
        "supported_modes": [r["mode"] for r in rows if r.get("supported")],
        "unsupported_modes": [r["mode"] for r in rows if not r.get("supported")],
        "simulated": ac.is_sim(),
        "note": "physical FOV/px/mm need a known target; see host/analyze_resolution_roi.py",
    }
    ac.write_json(ac.join_path(opts["out_dir"], "summary_%s.json" % stamp), summary)
    ac.write_json(ac.join_path(opts["out_dir"], "summary.json"), summary)
    ac.emit("T39_RESULT", summary)
    print("DONE")
    return 0


if __name__ == "__main__":
    main()