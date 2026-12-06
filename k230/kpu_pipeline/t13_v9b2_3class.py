# T13 K230 camera -> ROI -> YOLO11 uint8 -> NMS pipeline.
# Trigger modes: software_bench (one synthetic pulse, no hardware claim) or gpio.
import sys
sys.path.append("/sdcard")
sys.path.append("/sdcard/kpu_pipeline")
sys.path.append("/sdcard/camera_lcd")
import os
import gc
import json
import time
import ubinascii
import ulab.numpy as np
from media.sensor import *
from media.media import *
from libs.YOLO import YOLO11
import trigger_logic
import board_pin
import fps_stats
import aidemo

try:
    import protocol_v1
    import serial_upload
except ImportError:
    # Older board deployments may not have the T16 files yet; T13 itself
    # must still run.  Deploy protocol_v1.py/serial_upload.py for v1 output.
    protocol_v1 = None
    serial_upload = None

KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9b_3class_320_uint8.kmodel"
LABELS = ["scratch", "dent", "stain"]
OUT_DIR = "/sdcard/kpu_pipeline/runs"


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


def normalize_det(det):
    out = []
    if not det:
        return out
    boxes, ids, scores = det[0], det[1], det[2]
    for i in range(len(boxes)):
        x, y, w, h = boxes[i]
        cid = int(ids[i])
        out.append({
            "class_id": cid,
            "label": LABELS[cid] if 0 <= cid < len(LABELS) else str(cid),
            "score": round(float(scores[i]), 5),
            "x": round(float(x), 2), "y": round(float(y), 2),
            "w": round(float(w), 2), "h": round(float(h), 2),
        })
    return out


def wait_event(source, session, trigger, pin, timeout_s, pulse_ms):
    start = time.ticks_ms()
    timeout_ms = int(timeout_s * 1000) if timeout_s > 0 else 3000
    active_since = None
    while True:
        now = time.ticks_ms()
        if source == "software_bench":
            # Single active pulse then release; exercises the same debounce path.
            elapsed = time.ticks_diff(now, start)
            level = 0 if elapsed < pulse_ms else 1
            if elapsed > pulse_ms * 2 + 100:
                level = 1
        else:
            level = pin.value()
        ev = session.poll(level, now)
        if ev is not None:
            return ev, time.ticks_diff(now, start)
        if session.timed_out:
            return None, time.ticks_diff(now, start)
        if time.ticks_diff(now, start) > timeout_ms:
            return None, time.ticks_diff(now, start)
        time.sleep_ms(1)


def main(argv):
    source = arg(argv, "trigger", "software_bench")
    pin_num = int(arg(argv, "pin", "52"))
    edge = arg(argv, "edge", "falling")
    debounce_ms = int(arg(argv, "debounce-ms", "10"))
    release_ms = int(arg(argv, "release-ms", "20"))
    timeout_s = float(arg(argv, "timeout-s", "5"))
    pulse_ms = int(arg(argv, "pulse-ms", "50"))
    conf = float(arg(argv, "conf", "0.50"))
    nms = float(arg(argv, "nms", "0.45"))
    max_boxes = int(arg(argv, "max-boxes", "50"))
    out_dir = arg(argv, "out-dir", OUT_DIR)
    if source not in ("software_bench", "gpio"):
        raise ValueError("trigger must be software_bench or gpio")
    if source == "gpio":
        trigger_logic.validate_config(pin=pin_num, edge=edge,
                                      debounce_ms=debounce_ms,
                                      release_ms=release_ms)
    ensure_dir(out_dir)
    run_id = fps_stats.timestamp_slug() + "_" + str(time.ticks_ms())
    result_path = out_dir + "/t13_" + run_id + ".json"
    payload = {
        "task": "T13", "run_id": run_id, "board": "01Studio CanMV-K230-LP4-V3.0",
        "trigger_source": source, "trigger_id": None,
        "pin": pin_num, "edge": edge, "debounce_ms": debounce_ms,
        "release_ms": release_ms, "kmodel": KMODEL, "labels": LABELS,
        "roi": [640, 480], "model_input": [320, 320], "conf": conf, "nms": nms,
        "hardware_trigger": False, "status": "init", "error": None,
        "detections": [], "timings_ms": {}, "output": {},
        "captures": 0, "note": "PC-visible JSON; image saved separately",
    }
    sensor = None
    yolo = None
    try:
        pin = None
        pin_info = None
        if source == "gpio":
            pin, pin_info = board_pin.setup_input_pin(pin_num, edge)
            payload["pin_info"] = pin_info
        sensor = Sensor(id=2)
        sensor.reset()
        sensor.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
        sensor.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
        sensor.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
        sensor.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)
        MediaManager.init()
        sensor.run()
        time.sleep_ms(1000)
        gc.collect()
        payload["free_before"] = gc.mem_free()

        trig = trigger_logic.DebouncedTrigger(pin=pin_num, edge=edge,
                                              debounce_ms=debounce_ms,
                                              release_ms=release_ms)
        session = trigger_logic.TriggerSession(trig, timeout_ms=int(timeout_s * 1000))
        event, wait_ms = wait_event(source, session, trig, pin, timeout_s, pulse_ms)
        payload["timings_ms"]["wait_trigger"] = wait_ms
        if event is None:
            payload["status"] = "timeout"
            payload["error"] = "no trigger event within %.3f s" % timeout_s
            return payload, 2, result_path

        payload["trigger_id"] = event.trigger_id
        payload["trigger_timestamp"] = fps_stats.timestamp_text()
        payload["trigger_ticks_ms"] = event.timestamp_ms
        payload["edge_ticks_ms"] = event.edge_ms
        payload["hardware_trigger"] = (source == "gpio")
        payload["status"] = "triggered"

        t_cap0 = time.ticks_ms()
        b = sensor.snapshot(chn=CAM_CHN_ID_1)
        t_snap_done = time.ticks_ms()
        t_snap = time.ticks_diff(t_snap_done, t_cap0)
        # capture_latency_ms is trigger -> snapshot() completion, not the end
        # of conversion/save/stop.  Take this timestamp before touching the
        # image so the protocol field is independent of post-processing.
        payload["timings_ms"]["trigger_to_capture"] = time.ticks_diff(
            t_snap_done, event.edge_ms)
        payload["capture_latency_ms"] = payload["timings_ms"]["trigger_to_capture"]
        roi565 = b.copy()
        rgb = roi565.to_rgb888()
        t_conv = time.ticks_diff(time.ticks_ms(), t_cap0)
        t_stop0 = time.ticks_ms()
        sensor.stop()
        t_stop = time.ticks_diff(time.ticks_ms(), t_stop0)
        t_deinit0 = time.ticks_ms()
        MediaManager.deinit()
        t_deinit = time.ticks_diff(time.ticks_ms(), t_deinit0)
        sensor = None
        payload["timings_ms"]["snapshot"] = t_snap
        payload["timings_ms"]["convert"] = t_conv
        payload["timings_ms"]["stop"] = t_stop
        payload["timings_ms"]["deinit"] = t_deinit

        t_save0 = time.ticks_ms()
        img_path = out_dir + "/t13_" + run_id + "_roi.jpg"
        roi565.save(img_path, quality=90)
        payload["timings_ms"]["save"] = time.ticks_diff(time.ticks_ms(), t_save0)
        payload["image_path"] = img_path
        payload["image_bytes"] = os.stat(img_path)[6]
        payload["image_sha256"] = ubinascii.hexlify(
            __import__("hashlib").sha256(open(img_path, "rb").read()).digest()
        ).decode()
        payload["free_after_capture"] = gc.mem_free()

        # Load after the camera is stopped to avoid camera buffers + model peak.
        t_load0 = time.ticks_ms()
        yolo = YOLO11(task_type="detect", mode="image", kmodel_path=KMODEL,
                      labels=LABELS, rgb888p_size=[400, 300],
                      model_input_size=[320, 320], display_size=[640, 480],
                      conf_thresh=conf, nms_thresh=nms,
                      max_boxes_num=max_boxes, debug_mode=0)
        yolo.config_preprocess()
        payload["timings_ms"]["load"] = time.ticks_diff(time.ticks_ms(), t_load0)
        payload["free_after_load"] = gc.mem_free()

        t_pre0 = time.ticks_ms()
        chw = chw_from_image(rgb)
        payload["timings_ms"]["chw"] = time.ticks_diff(time.ticks_ms(), t_pre0)
        del rgb
        del roi565
        del b
        gc.collect()
        payload["output"]["input_shape"] = list(chw.shape)
        payload["output"]["input_dtype"] = chw.dtype

        t_pre0 = time.ticks_ms()
        tensors = yolo.preprocess(chw)
        payload["timings_ms"]["preprocess"] = time.ticks_diff(time.ticks_ms(), t_pre0)
        t_inf0 = time.ticks_ms()
        results = yolo.inference(tensors)
        payload["timings_ms"]["inference"] = time.ticks_diff(time.ticks_ms(), t_inf0)
        t_post0 = time.ticks_ms()
        # libs.YOLO.YOLO11.postprocess() calls aidemo.yolov5_det_postprocess,
        # which expects the YOLOv5 layout [1, 5+nc, N] (objectness row).
        # Our export is YOLOv8/YOLO11 layout [1, 4+nc, N] with no objectness,
        # so calling the YOLOv5 decoder shifts every class by one row and
        # reads a class score as objectness.  Decode explicitly with the
        # matching aidemo entry point instead of touching the vendor lib.
        det = aidemo.yolov8_det_postprocess(
            results[0][0],
            [400, 300],     # roi size the boxes are mapped back to
            [320, 320],     # model input size
            [400, 300],     # display/target size
            len(LABELS),
            conf,
            nms,
            max_boxes,
        )
        payload["timings_ms"]["postprocess"] = time.ticks_diff(time.ticks_ms(), t_post0)
        payload["output"]["shape"] = list(results[0].shape)
        payload["output"]["dtype"] = results[0].dtype
        payload["detections"] = normalize_det(det)
        payload["captures"] = 1
        payload["status"] = "ok"
        payload["timings_ms"]["total"] = time.ticks_diff(time.ticks_ms(), event.edge_ms)
        payload["free_end"] = gc.mem_free()
        return payload, 0, result_path
    except Exception as e:
        payload["status"] = "error"
        payload["error"] = repr(e)
        payload["free_error"] = gc.mem_free()
        return payload, 1, result_path
    finally:
        try:
            if sensor is not None:
                sensor.stop()
        except Exception:
            pass
        try:
            if yolo is not None:
                yolo.deinit()
        except Exception:
            pass
        try:
            MediaManager.deinit()
        except Exception:
            pass


def run(argv):
    payload, rc, path = main(argv)
    with open(path, "w") as f:
        json.dump(payload, f)

    if protocol_v1 is None or serial_upload is None:
        print("T16_SKIP missing protocol_v1.py/serial_upload.py on board")
        print("T13_RESULT", payload.get("status"), "rc", rc)
        print("T13_JSON", path)
        print("T13_ERROR", payload.get("error"))
        print("T13_DONE")
        return rc

    v1 = protocol_v1.build_v1(
        payload,
        device_id=arg(argv, "device-id", "k230-lp4-01"),
        clock_synced=flag(argv, "clock-synced"),
        firmware=arg(argv, "firmware", "CanMV v1.8-85-g80daa49"),
    )
    v1_path = path[:-5] + "_v1.json" if path.endswith(".json") else path + "_v1.json"
    with open(v1_path, "w") as f:
        json.dump(v1, f)
    print("T16_V1", v1_path)
    print("T16_MESSAGE_ID", v1.get("message_id"))
    print("T16_STATUS", v1.get("result", {}).get("status"))

    if flag(argv, "upload"):
        try:
            transport = serial_upload.make_transport(
                arg(argv, "transport", "stdout"),
                uart_id=int(arg(argv, "uart-id", "1")),
                baudrate=int(arg(argv, "baudrate", "115200")),
                tx=arg(argv, "tx", None),
                rx=arg(argv, "rx", None),
            )
            uploader = serial_upload.Uploader(
                transport,
                retries=int(arg(argv, "retries", "3")),
                retry_delay_ms=int(arg(argv, "retry-delay-ms", "100")),
            )
            report = uploader.send(v1)
            print("T16_UPLOAD", json.dumps(report))
        except Exception as exc:
            print("T16_UPLOAD", json.dumps({
                "sent": False, "reason": "transport_error", "error": repr(exc),
            }))

    print("T13_RESULT", payload.get("status"), "rc", rc)
    print("T13_JSON", path)
    print("T13_TIMES", payload.get("timings_ms"))
    print("T13_DET", payload.get("detections"))
    print("T13_ERROR", payload.get("error"))
    print("T13_DONE")
    return rc


if __name__ == "__main__":
    run([])