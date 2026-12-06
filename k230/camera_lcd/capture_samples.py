"""T04: capture a JPEG sample set while keeping the LCD preview alive.

Run on the board:
    python /sdcard/camera_lcd/capture_samples.py
    python /sdcard/camera_lcd/capture_samples.py --count 30 --interval 2

For each sample the script records width/height/bytes/sha256/exposure/gain and
the running FPS in manifest.jsonl; a manifest.csv is written at the end for the
host-side verifier.  The LCD preview runs before, between and after captures.
"""

import sys
import time
import json

import config
import cli_utils
import fps_stats
import app_common as ac

CSV_HEADER = (
    "index,file,width,height,bytes,sha256,exposure_us,gain_db,quality,"
    "timestamp,elapsed_s,fps_avg,save_ms\n"
)


def csv_value(value):
    """Keep the CSV parseable when an optional sensor getter returned None."""
    return "" if value is None else value


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    opts = cli_utils.parse_opts(argv, config.DEFAULTS)

    count = int(opts["count"])
    interval = float(opts["interval"])
    warmup = float(opts["warmup_seconds"])
    quality = int(opts["quality"])
    if count <= 0:
        raise ValueError("--count must be > 0")
    if interval < 0 or warmup < 0:
        raise ValueError("--interval/--warmup-seconds must be >= 0")

    sample_dir = opts["sample_dir"]
    log_dir = opts["log_dir"]
    ac.ensure_dir(sample_dir)
    ac.ensure_dir(log_dir)

    run_slug = fps_stats.timestamp_slug() + "_%03d" % (fps_stats.ticks_ms() % 1000)
    csv_path = ac.join_path(log_dir, "capture_" + run_slug + ".csv")
    summary_path = ac.join_path(log_dir, "capture_" + run_slug + "_summary.json")
    manifest_csv = ac.join_path(sample_dir, "manifest.csv")
    manifest_jsonl = ac.join_path(sample_dir, "manifest.jsonl")

    sensor = None
    display = None
    display_started = False
    media_started = False
    stats = fps_stats.FpsStats()
    captured = 0
    rows = []

    print("T04_CAPTURE_START count=%d interval=%.1fs warmup=%.1fs %dx%d" % (
        count, interval, warmup, opts["width"], opts["height"]))
    print("T04_CAPTURE_STORAGE sample_dir=%s free_mb=%s" % (
        sample_dir, ac.free_space_mb(sample_dir)))

    try:
        sensor = ac.open_sensor(opts)
        if opts["display"]:
            display = ac.open_display(opts)
            display_started = True
        ac.start_media(sensor)
        media_started = True

        exposure_range = ac.read_exposure_range(sensor)
        t0 = fps_stats.ticks_ms()
        warmup_ms = int(warmup * 1000)
        interval_ms = int(interval * 1000)
        next_capture = t0 + warmup_ms
        last_log = t0
        last_progress = t0
        status_text = "WARMUP"

        # Truncate the JSONL manifest for this run; JPEGs are timestamp-named so
        # re-running does not overwrite earlier samples.
        with open(manifest_jsonl, "w") as manifest:
            with open(csv_path, "w") as log_file:
                log_file.write("elapsed_s,frames,fps_1s,exposure_us,gain_db\n")
                while captured < count:
                    now = fps_stats.ticks_ms()
                    elapsed = fps_stats.ticks_diff(now, t0) / 1000.0

                    if now >= next_capture:
                        img = sensor.snapshot()
                        capture_ms = fps_stats.ticks_ms()
                        ts = time.localtime()
                        filename = fps_stats.sample_filename(captured + 1, ts)
                        path = ac.join_path(sample_dir, filename)
                        try:
                            img.save(path, quality=quality)
                        except TypeError:
                            img.save(path)
                        done_ms = fps_stats.ticks_ms()

                        size = ac.stat_size(path)
                        try:
                            digest = ac.sha256_file(path)
                        except Exception:
                            digest = ""
                        meta = {
                            "index": captured + 1,
                            "file": filename,
                            "width": opts["width"],
                            "height": opts["height"],
                            "bytes": size,
                            "sha256": digest,
                            "exposure_us": ac.read_exposure(sensor),
                            "gain_db": ac.read_gain(sensor),
                            "quality": quality,
                            "timestamp": fps_stats.timestamp_text(ts),
                            "elapsed_s": fps_stats.ticks_diff(done_ms, t0) / 1000.0,
                            "fps_avg": stats.fps_avg(done_ms),
                            "save_ms": fps_stats.ticks_diff(done_ms, capture_ms),
                        }
                        manifest.write(json.dumps(meta))
                        manifest.write("\n")
                        try:
                            manifest.flush()
                        except Exception:
                            pass
                        rows.append(meta)
                        captured += 1
                        next_capture += interval_ms
                        stats.add(done_ms)
                        status_text = "CAPTURED %d/%d" % (captured, count)
                        ac.emit("T04_CAPTURE_SAMPLE", {
                            "index": meta["index"],
                            "file": filename,
                            "bytes": size,
                            "sha256": digest,
                            "exposure_us": meta["exposure_us"],
                            "fps_avg": meta["fps_avg"],
                        })
                    else:
                        img = sensor.snapshot()
                        now = fps_stats.ticks_ms()
                        stats.add(now)

                    now = fps_stats.ticks_ms()
                    elapsed = fps_stats.ticks_diff(now, t0) / 1000.0
                    fps_now = stats.fps_recent(now)
                    if opts["display"]:
                        if opts["overlay"]:
                            if captured < count:
                                remain = max(0.0, (next_capture - now) / 1000.0)
                                text = "%s  %d/%d  next %.1fs  FPS %.1f" % (
                                    status_text, captured, count, remain, fps_now)
                            else:
                                text = "DONE %d/%d  FPS %.1f" % (captured, count, fps_now)
                            ac.draw_status(img, text)
                        ac.show_frame(img)

                    if fps_stats.ticks_diff(now, last_log) >= 1000:
                        last_log = now
                        log_file.write("%.3f,%d,%.3f,%s,%s\n" % (
                            elapsed,
                            stats.frames,
                            fps_now,
                            ac.read_exposure(sensor),
                            ac.read_gain(sensor),
                        ))
                        try:
                            log_file.flush()
                        except Exception:
                            pass

                    if fps_stats.ticks_diff(now, last_progress) >= 10000:
                        last_progress = now
                        ac.emit("T04_CAPTURE_PROGRESS", {
                            "elapsed_s": elapsed,
                            "captured": captured,
                            "count": count,
                            "frames": stats.frames,
                            "fps_avg": stats.fps_avg(now),
                        })

        with open(manifest_csv, "w") as handle:
            handle.write(CSV_HEADER)
            for row in rows:
                handle.write("%d,%s,%d,%d,%d,%s,%s,%s,%d,%s,%.3f,%.3f,%d\n" % (
                    row["index"], row["file"], row["width"], row["height"],
                    row["bytes"], row["sha256"], csv_value(row["exposure_us"]),
                    csv_value(row["gain_db"]), row["quality"], row["timestamp"],
                    row["elapsed_s"], row["fps_avg"], row["save_ms"]))

        elapsed = stats.elapsed_s()
        summary = ac.board_metadata(opts)
        summary.update(stats.summary())
        summary.update({
            "run": "capture",
            "requested_count": count,
            "captured_count": captured,
            "interval_s": interval,
            "warmup_s": warmup,
            "quality": quality,
            "completed": captured == count and stats.frames > 1,
            "display": opts["display"],
            "manifest_csv": manifest_csv,
            "manifest_jsonl": manifest_jsonl,
            "csv": csv_path,
            "summary_json": summary_path,
            "finished_at": fps_stats.timestamp_text(),
            "exposure_us": ac.read_exposure(sensor),
            "exposure_range": exposure_range,
            "gain_db": ac.read_gain(sensor),
            "free_space_mb": ac.free_space_mb(sample_dir),
        })
        ac.write_json(summary_path, summary)
        ac.emit("T04_CAPTURE_RESULT", summary)
        print("T04_CAPTURE_DONE captured=%d elapsed=%s fps_avg=%.2f" % (
            captured, fps_stats.format_duration(elapsed), summary["fps_avg"]))

        if opts["display"]:
            done_img = sensor.snapshot()
            ac.draw_status(done_img, "DONE %d/%d" % (captured, count))
            ac.show_frame(done_img)
        return 0
    finally:
        ac.stop_all(sensor, display, display_started, media_started)


if __name__ == "__main__":
    main()