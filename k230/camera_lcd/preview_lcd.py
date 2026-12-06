"""T04: continuous LCD preview on CanMV-K230 (>= 5 minutes by default).

Run on the board (CanMV MicroPython):
    python /sdcard/camera_lcd/preview_lcd.py
    python /sdcard/camera_lcd/preview_lcd.py --preview-seconds 300

Writes a per-second CSV and a JSON summary under --log-dir (default
/sdcard/camera_lcd/logs).  It does not save JPEGs; use capture_samples.py.

The camera/display API calls follow the official CanMV K230 media examples:
sensor.reset -> set_framesize -> set_pixformat -> Display.init ->
MediaManager.init -> sensor.run -> snapshot/show_image -> stop/deinit.
"""

import sys
import time

import config
import cli_utils
import fps_stats
import app_common as ac


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    opts = cli_utils.parse_opts(argv, config.DEFAULTS)

    requested = float(opts["preview_seconds"])
    if requested <= 0:
        raise ValueError("--preview-seconds must be > 0")

    sample_dir = opts["sample_dir"]
    log_dir = opts["log_dir"]
    ac.ensure_dir(sample_dir)
    ac.ensure_dir(log_dir)

    run_slug = fps_stats.timestamp_slug() + "_%03d" % (fps_stats.ticks_ms() % 1000)
    csv_path = ac.join_path(log_dir, "preview_" + run_slug + ".csv")
    json_path = ac.join_path(log_dir, "preview_" + run_slug + "_summary.json")

    sensor = None
    display = None
    display_started = False
    media_started = False
    stats = fps_stats.FpsStats()

    print("T04_PREVIEW_START %s requested=%.1fs %dx%d" % (
        config.FIRMWARE_TARGET, requested, opts["width"], opts["height"]))
    print("T04_PREVIEW_STORAGE sample_dir=%s log_dir=%s free_mb=%s" % (
        sample_dir, log_dir, ac.free_space_mb(log_dir)))

    try:
        sensor = ac.open_sensor(opts)
        if opts["display"]:
            display = ac.open_display(opts)
            display_started = True
        ac.start_media(sensor)
        media_started = True

        exposure_range = ac.read_exposure_range(sensor)
        t0 = fps_stats.ticks_ms()
        last_log = t0
        last_progress = t0

        with open(csv_path, "w") as log_file:
            log_file.write("elapsed_s,frames,fps_1s,exposure_us,gain_db,frame_ms\n")
            while True:
                now = fps_stats.ticks_ms()
                elapsed = fps_stats.ticks_diff(now, t0) / 1000.0
                if elapsed >= requested and stats.frames > 0:
                    break

                img = sensor.snapshot()
                now = fps_stats.ticks_ms()
                elapsed = fps_stats.ticks_diff(now, t0) / 1000.0
                fps_now = stats.fps_recent(now)

                if opts["display"]:
                    if opts["overlay"]:
                        ac.draw_status(
                            img,
                            "PREVIEW %s/%s  FPS %.1f" % (
                                fps_stats.format_duration(elapsed),
                                fps_stats.format_duration(requested),
                                fps_now,
                            ),
                        )
                    ac.show_frame(img)

                stats.add(now)

                if fps_stats.ticks_diff(now, last_log) >= 1000:
                    last_log = now
                    last_frame_ms = stats.intervals[-1] if stats.intervals else 0
                    log_file.write("%.3f,%d,%.3f,%s,%s,%s\n" % (
                        elapsed,
                        stats.frames,
                        fps_now,
                        ac.read_exposure(sensor),
                        ac.read_gain(sensor),
                        last_frame_ms,
                    ))
                    try:
                        log_file.flush()
                    except Exception:
                        pass

                if fps_stats.ticks_diff(now, last_progress) >= 10000:
                    last_progress = now
                    ac.emit("T04_PREVIEW_PROGRESS", {
                        "elapsed_s": elapsed,
                        "frames": stats.frames,
                        "fps_avg": stats.fps_avg(now),
                    })

        elapsed = stats.elapsed_s()
        summary = ac.board_metadata(opts)
        summary.update(stats.summary())
        summary.update({
            "run": "preview",
            "requested_seconds": requested,
            "completed": elapsed >= requested * 0.95 and stats.frames > 1,
            "display": opts["display"],
            "overlay": opts["overlay"],
            "csv": csv_path,
            "summary_json": json_path,
            "finished_at": fps_stats.timestamp_text(),
            "exposure_us": ac.read_exposure(sensor),
            "exposure_range": exposure_range,
            "gain_db": ac.read_gain(sensor),
            "free_space_mb": ac.free_space_mb(log_dir),
        })
        ac.write_json(json_path, summary)
        ac.emit("T04_PREVIEW_RESULT", summary)
        print("T04_PREVIEW_DONE elapsed=%s frames=%d fps_avg=%.2f" % (
            fps_stats.format_duration(elapsed), stats.frames, summary["fps_avg"]))
        return 0
    finally:
        ac.stop_all(sensor, display, display_started, media_started)


if __name__ == "__main__":
    main()