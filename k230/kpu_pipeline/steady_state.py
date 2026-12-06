# T53 K230 steady-state E2E throughput and low-exposure probe.
# Model is loaded once; camera keeps running; trigger only snapshots.
# No sensor.stop()/MediaManager.deinit() in the measurement path.
import sys
sys.path.append("/sdcard")
sys.path.append("/sdcard/kpu_pipeline")
sys.path.append("/sdcard/camera_lcd")
sys.path.append("/sdcard/trigger")
import os
import gc
import json
import time
import ubinascii
import hashlib
import ulab.numpy as np
from media.sensor import *
from media.media import *
from libs.YOLO import YOLO11
import trigger_logic
import fps_stats

KMODEL = "/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel"
LABELS = ["scratch", "dent", "crack", "stain"]
OUT_DIR = "/sdcard/kpu_pipeline/steady"
ROI = (400, 300)


def arg(argv, name, default):
    for i, a in enumerate(argv):
        if a == "--" + name and i + 1 < len(argv):
            return argv[i + 1]
    return default


def flag(argv, name):
    return "--" + name in argv


def ensure_dir(path):
    try:
        os.mkdir(path)
    except OSError:
        pass


def chw_from_image(img):
    hwc = img.to_numpy_ref()
    h, w, c = hwc.shape
    return hwc.reshape((h * w, c)).transpose().copy().reshape((c, h, w))


def pct(values, p):
    if not values:
        return None
    a = sorted(values)
    k = int((len(a) - 1) * p / 100.0 + 0.5)
    return a[k]


def stats(values):
    if not values:
        return {"n": 0}
    s = sum(values)
    mean = float(s) / len(values)
    return {
        "n": len(values),
        "min": min(values),
        "p50": pct(values, 50),
        "p95": pct(values, 95),
        "max": max(values),
        "mean": round(mean, 3),
        "fps_mean": round(1000.0 / mean, 3) if mean > 0 else None,
        "fps_p50": round(1000.0 / pct(values, 50), 3) if pct(values, 50) else None,
    }


def sha_file(path):
    raw = open(path, "rb").read()
    digest = hashlib.sha256(raw).digest()
    try:
        return hashlib.sha256(raw).hexdigest()
    except AttributeError:
        return ubinascii.hexlify(digest).decode()


def open_sensor(exposure_us=None):
    sensor = Sensor(id=2)
    sensor.reset()
    # Keep the 800x480 full-frame channel for T13/T39 baseline, but only chn1
    # is snapshotted in this steady-state test.
    sensor.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
    sensor.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
    sensor.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
    sensor.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_1)
    if exposure_us is not None:
        sensor.auto_exposure(False)
        sensor.exposure(int(exposure_us))
    else:
        sensor.auto_exposure(True)
    MediaManager.init()
    sensor.run()
    time.sleep_ms(800)
    gc.collect()
    return sensor


def load_yolo(conf, nms, max_boxes):
    t0 = time.ticks_ms()
    yolo = YOLO11(task_type="detect", mode="image", kmodel_path=KMODEL,
                  labels=LABELS, rgb888p_size=[ROI[0], ROI[1]],
                  model_input_size=[320, 320], display_size=[ROI[0], ROI[1]],
                  conf_thresh=conf, nms_thresh=nms,
                  max_boxes_num=max_boxes, debug_mode=0)
    yolo.config_preprocess()
    return yolo, time.ticks_diff(time.ticks_ms(), t0)


def capture_once(sensor, yolo, save, out_dir, run_id, edge_ms):
    rec = {
        "task": "T53", "run_id": run_id, "status": "ok",
        "trigger_source": "software_bench", "hardware_trigger": False,
        "save": bool(save), "timings_ms": {}, "detections": 0,
    }
    try:
        t_snap = time.ticks_ms()
        b = sensor.snapshot(chn=CAM_CHN_ID_1)
        rec["timings_ms"]["snapshot"] = time.ticks_diff(time.ticks_ms(), t_snap)
        rec["timings_ms"]["trigger_to_capture"] = time.ticks_diff(t_snap, edge_ms)

        t_copy = time.ticks_ms()
        roi = b.copy()
        rec["timings_ms"]["copy"] = time.ticks_diff(time.ticks_ms(), t_copy)

        t_conv = time.ticks_ms()
        rgb = roi.to_rgb888()
        rec["timings_ms"]["convert"] = time.ticks_diff(time.ticks_ms(), t_conv)

        t_chw = time.ticks_ms()
        chw = chw_from_image(rgb)
        rec["timings_ms"]["chw"] = time.ticks_diff(time.ticks_ms(), t_chw)
        rec["input_shape"] = list(chw.shape)
        del b
        del rgb

        t_pre = time.ticks_ms()
        tensors = yolo.preprocess(chw)
        rec["timings_ms"]["preprocess"] = time.ticks_diff(time.ticks_ms(), t_pre)

        t_inf = time.ticks_ms()
        results = yolo.inference(tensors)
        rec["timings_ms"]["inference"] = time.ticks_diff(time.ticks_ms(), t_inf)

        t_post = time.ticks_ms()
        det = yolo.postprocess(results)
        rec["timings_ms"]["postprocess"] = time.ticks_diff(time.ticks_ms(), t_post)
        rec["detections"] = len(det[0]) if det else 0
        rec["output_shape"] = list(results[0].shape)
        rec["output_dtype"] = results[0].dtype
        del tensors
        del results
        del det

        # The RGB565 copy is the only image kept for evidence.  It is valid
        # while the camera keeps running, so save it before the next snapshot.
        if save:
            t_save = time.ticks_ms()
            path = out_dir + "/t53_" + run_id + ".jpg"
            roi.save(path, quality=90)
            rec["timings_ms"]["save"] = time.ticks_diff(time.ticks_ms(), t_save)
            rec["image_path"] = path
            rec["image_bytes"] = os.stat(path)[6]
            rec["image_sha256"] = sha_file(path)
        else:
            rec["timings_ms"]["save"] = 0
        del roi
        del chw
        gc.collect()
        rec["free_end"] = gc.mem_free()
        rec["timings_ms"]["total"] = time.ticks_diff(time.ticks_ms(), edge_ms)
        rec["total_no_save"] = rec["timings_ms"]["total"] - rec["timings_ms"]["save"]
    except Exception as e:
        rec["status"] = "error"
        rec["error"] = repr(e)
        rec["free_error"] = gc.mem_free()
        rec["timings_ms"]["total"] = time.ticks_diff(time.ticks_ms(), edge_ms)
        rec["total_no_save"] = None
    return rec


class PulseSource(object):
    """Software pulse that exercises the same DebouncedTrigger path."""

    def __init__(self, pin=52, edge="falling", debounce_ms=10, release_ms=20,
                 pulse_ms=30, max_wait_ms=5000):
        self.trigger = trigger_logic.DebouncedTrigger(
            pin=pin, edge=edge, debounce_ms=debounce_ms, release_ms=release_ms)
        self.session = trigger_logic.TriggerSession(self.trigger, timeout_ms=0)
        self.pulse_ms = pulse_ms
        self.max_wait_ms = max_wait_ms
        self.pin = pin
        self.edge = edge

    def next(self):
        t0 = time.ticks_ms()
        # active low pulse; trigger fires after debounce_ms of stable low.
        while True:
            now = time.ticks_ms()
            ev = self.session.poll(0, now)
            if ev is not None:
                break
            if time.ticks_diff(now, t0) > self.max_wait_ms:
                raise RuntimeError("software pulse did not trigger")
            time.sleep_ms(1)
        # Release high and wait for the re-arm window.  Do not poll an event
        # into the next iteration; release is part of this trigger.
        t1 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t1) < self.trigger.release_ms + 5:
            self.session.poll(1, time.ticks_ms())
            time.sleep_ms(1)
        return ev


def t53_exposure(argv):
    exposures = [int(x) for x in arg(argv, "exposures", "8000,5000,3000,1000").split(",")]
    frames = int(arg(argv, "frames", "3"))
    out_dir = arg(argv, "out-dir", OUT_DIR + "/exposure")
    ensure_dir(out_dir)
    sensor = None
    yolo = None
    result = {"task": "T53", "mode": "low_exposure", "exposures": [],
              "hardware_trigger": False, "status": "init"}
    try:
        yolo, load_ms = load_yolo(0.25, 0.45, 50)
        result["load_ms"] = load_ms
        sensor = open_sensor(exposure_us=exposures[0])
        time.sleep_ms(300)
        result["exposure_range"] = list(sensor.get_exposure_time_range())
        result["free_before"] = gc.mem_free()
        for us in exposures:
            item = {"requested_us": us, "frames": []}
            try:
                sensor.exposure(int(us))
                time.sleep_ms(200)
                item["actual_us"] = sensor.exposure()
                for k in range(frames):
                    b = sensor.snapshot(chn=CAM_CHN_ID_1)
                    roi = b.copy()
                    path = out_dir + "/exp_%d_%02d.jpg" % (us, k)
                    roi.save(path, quality=90)
                    item["frames"].append({
                        "path": path, "bytes": os.stat(path)[6],
                        "sha256": sha_file(path),
                    })
                    del b
                    del roi
                    gc.collect()
            except Exception as e:
                item["error"] = repr(e)
            result["exposures"].append(item)
        result["status"] = "ok"
        result["free_end"] = gc.mem_free()
    except Exception as e:
        result["status"] = "error"
        result["error"] = repr(e)
    finally:
        # Deliberately no sensor.stop(): T53 must not stop the camera.
        try:
            if yolo is not None:
                yolo.deinit()
        except Exception:
            pass
    with open(out_dir + "/t53_exposure.json", "w") as f:
        json.dump(result, f)
    print("T53_EXPOSURE", json.dumps(result))
    print("T53_DONE")
    return 0 if result.get("status") == "ok" else 1


def t53_steady(argv):
    n = int(arg(argv, "runs", "30"))
    duration_s = float(arg(argv, "duration-s", "300"))
    sustained = duration_s > 0
    out_dir = arg(argv, "out-dir", OUT_DIR)
    ensure_dir(out_dir)
    runs_path = out_dir + "/t53_runs.jsonl"
    csv_path = out_dir + "/t53_runs.csv"
    summary_path = out_dir + "/t53_summary.json"
    conf = float(arg(argv, "conf", "0.25"))
    nms = float(arg(argv, "nms", "0.45"))
    max_boxes = int(arg(argv, "max-boxes", "50"))
    release_ms = int(arg(argv, "release-ms", "20"))
    debounce_ms = int(arg(argv, "debounce-ms", "10"))
    exposure_us = arg(argv, "exposure-us", None)
    exposure_us = int(exposure_us) if exposure_us else None

    summary = {
        "task": "T53", "status": "init", "board": "01Studio CanMV-K230-LP4-V3.0",
        "kmodel": KMODEL, "roi": [400, 300], "model_input": [320, 320],
        "trigger_source": "software_bench", "hardware_trigger": False,
        "n_requested": n, "duration_s": duration_s,
        "model_loads": 0, "sensor_stop_calls": 0, "usb_reset": False,
        "batches": {}, "mem_samples": [], "failures": [],
        "exposure_us": exposure_us,
        "note": "software pulse only; hardware photoelectric trigger UNVERIFIED",
    }
    sensor = None
    yolo = None
    rows = []
    try:
        summary["free_before_load"] = gc.mem_free()
        # Load KPU first: camera buffers + KPU init in the opposite order
        # resets the USB CDC link on this board.  This is still one load and
        # the camera stays running afterwards.
        yolo, load_ms = load_yolo(conf, nms, max_boxes)
        summary["model_loads"] = 1
        summary["load_ms"] = load_ms
        summary["free_after_load"] = gc.mem_free()
        sensor = open_sensor(exposure_us=exposure_us)
        summary["free_after_camera"] = gc.mem_free()
        source = PulseSource(debounce_ms=debounce_ms, release_ms=release_ms)
        summary["debounce_ms"] = debounce_ms
        summary["release_ms"] = release_ms

        with open(runs_path, "w") as jf, open(csv_path, "w") as cf:
            cf.write("batch,index,status,snapshot,copy,convert,chw,preprocess,"
                     "inference,postprocess,save,total,total_no_save,free_end,"
                     "detections\n")
            for batch, save in (("save", True), ("nosave", False)):
                for i in range(n):
                    ev = source.next()
                    rec = capture_once(sensor, yolo, save, out_dir,
                                       "%s_%03d" % (batch, i + 1), ev.edge_ms)
                    rec["trigger_id"] = ev.trigger_id
                    rec["batch"] = batch
                    rec["index"] = i + 1
                    rows.append(rec)
                    jf.write(json.dumps(rec) + "\n")
                    jf.flush()
                    tm = rec.get("timings_ms", {})
                    cf.write("%s,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n" % (
                        batch, i + 1, rec.get("status"), tm.get("snapshot", ""),
                        tm.get("copy", ""), tm.get("convert", ""), tm.get("chw", ""),
                        tm.get("preprocess", ""), tm.get("inference", ""),
                        tm.get("postprocess", ""), tm.get("save", ""),
                        tm.get("total", ""), rec.get("total_no_save", ""),
                        rec.get("free_end", ""), rec.get("detections", "")))
                    cf.flush()
                    if rec["status"] != "ok":
                        summary["failures"].append(rec)
                        break
            summary["batches"]["save"] = summarize_rows(rows, "save")
            summary["batches"]["nosave"] = summarize_rows(rows, "nosave")

            if sustained:
                start = time.ticks_ms()
                last_mem = start
                run_no = 0
                while time.ticks_diff(time.ticks_ms(), start) < int(duration_s * 1000):
                    ev = source.next()
                    run_no += 1
                    rec = capture_once(sensor, yolo, False, out_dir, "sustained_%05d" % run_no, ev.edge_ms)
                    if rec["status"] != "ok":
                        rec["trigger_id"] = ev.trigger_id
                        summary["failures"].append(rec)
                        jf.write(json.dumps(rec) + "\n")
                        jf.flush()
                        if len(summary["failures"]) >= 3:
                            break
                    now = time.ticks_ms()
                    if time.ticks_diff(now, last_mem) >= 5000:
                        summary["mem_samples"].append({
                            "t_ms": time.ticks_diff(now, start),
                            "free": gc.mem_free(),
                            "runs": run_no,
                        })
                        last_mem = now
                        print("T53_PROGRESS", time.ticks_diff(now, start), run_no,
                              gc.mem_free())
                summary["sustained"] = {
                    "duration_s": round(time.ticks_diff(time.ticks_ms(), start) / 1000.0, 3),
                    "runs": run_no,
                    "mem_samples": len(summary["mem_samples"]),
                }
        summary["status"] = "ok" if not summary["failures"] else "partial"
    except Exception as e:
        summary["status"] = "error"
        summary["error"] = repr(e)
        summary["free_error"] = gc.mem_free()
    finally:
        # No sensor.stop() by design.  Do not call MediaManager.deinit().
        try:
            if yolo is not None:
                yolo.deinit()
        except Exception:
            pass
    summary["free_end"] = gc.mem_free()
    with open(summary_path, "w") as f:
        json.dump(summary, f)
    print("T53_SUMMARY", json.dumps(summary))
    print("T53_RUNS", runs_path)
    print("T53_DONE")
    return 0 if summary.get("status") in ("ok", "partial") else 1


def summarize_rows(rows, batch):
    sel = [r for r in rows if r.get("batch") == batch and r.get("status") == "ok"]
    totals = [r["timings_ms"]["total"] for r in sel]
    nosave = [r.get("total_no_save") for r in sel if r.get("total_no_save") is not None]
    seg = {}
    for k in ("snapshot", "copy", "convert", "chw", "preprocess",
              "inference", "postprocess", "save"):
        vals = [r.get("timings_ms", {}).get(k) for r in sel
                if r.get("timings_ms", {}).get(k) is not None]
        seg[k] = stats(vals)
    return {
        "runs": len(sel),
        "total": stats(totals),
        "total_no_save": stats(nosave),
        "segments": seg,
    }


def main(argv):
    mode = arg(argv, "mode", "steady")
    if mode == "exposure":
        return t53_exposure(argv)
    return t53_steady(argv)


if __name__ == "__main__":
    main([])