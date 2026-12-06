# Temporary /sdcard/main.py payload: one model+camera+inference probe at boot.
# It avoids an active USB CDC session during camera/KPU startup.
import sys
sys.path.append("/sdcard")
sys.path.append("/sdcard/kpu_pipeline")
sys.path.append("/sdcard/trigger")
import os
import gc
import time
from libs.YOLO import YOLO11
from media.sensor import *
from media.media import *

LOG = "/sdcard/kpu_pipeline/steady/boot_probe.log"
FLAG = "/sdcard/kpu_pipeline/t53_boot.flag"


def log(msg):
    try:
        os.mkdir("/sdcard/kpu_pipeline/steady")
    except OSError:
        pass
    with open(LOG, "a") as f:
        f.write(msg + "\n")
        f.flush()


if os.path.exists(FLAG):
    log("BOOT_SKIP")
    raise SystemExit
with open(FLAG, "w") as f:
    f.write("started\n")

log("BOOT_START free=%d" % gc.mem_free())
try:
    y = YOLO11(task_type="detect", mode="image",
               kmodel_path="/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel",
               labels=["scratch", "dent", "crack", "stain"],
               rgb888p_size=[400, 300], model_input_size=[320, 320],
               display_size=[400, 300], conf_thresh=0.25, nms_thresh=0.45,
               max_boxes_num=50, debug_mode=0)
    y.config_preprocess()
    log("MODEL_READY free=%d" % gc.mem_free())

    s = Sensor(id=2)
    s.reset()
    s.set_framesize(width=400, height=300, chn=CAM_CHN_ID_0)
    s.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_0)
    s.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
    s.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)
    MediaManager.init()
    s.run()
    time.sleep_ms(800)
    log("CAMERA_RUNNING free=%d" % gc.mem_free())

    b = s.snapshot(chn=CAM_CHN_ID_1)
    log("SNAPSHOT %s %s" % (b.width(), b.height()))
    hwc = b.to_numpy_ref()
    log("HWC %s" % str(hwc.shape))
    h, w, c = hwc.shape
    flat = hwc.reshape((h * w, c))
    log("FLAT %s" % str(flat.shape))
    tr = flat.transpose()
    log("TRANSPOSED %s" % str(tr.shape))
    chw = tr.reshape((c, h, w))
    log("CHW %s" % str(chw.shape))
    t = y.preprocess(chw)
    log("PREPROCESSED")
    r = y.inference(t)
    log("INFERRED %s %s" % (str(r[0].shape), r[0].dtype))
    d = y.postprocess(r)
    log("POSTPROCESSED %d" % (len(d[0]) if d else 0))
    log("BOOT_DONE free=%d" % gc.mem_free())
except Exception as e:
    log("BOOT_ERROR %r" % e)