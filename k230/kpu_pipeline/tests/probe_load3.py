import sys
sys.path.append("/sdcard")
sys.path.append("/sdcard/kpu_pipeline")
sys.path.append("/sdcard/trigger")
import os
import gc
import time
from media.sensor import *
from media.media import *

LOG = "/sdcard/kpu_pipeline/steady/probe_load3.log"


def log(msg):
    try:
        os.mkdir("/sdcard/kpu_pipeline/steady")
    except OSError:
        pass
    with open(LOG, "a") as f:
        f.write(msg + "\n")
        f.flush()


try:
    open(LOG, "w").close()
    s = Sensor(id=2)
    s.reset()
    s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
    s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
    s.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
    s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_1)
    s.auto_exposure(True)
    MediaManager.init()
    log("SENSOR_CONFIGURED_NOT_RUNNING free=%d" % gc.mem_free())

    from libs.YOLO import YOLO11
    log("IMPORT_YOLO free=%d" % gc.mem_free())

    y = YOLO11(task_type="detect", mode="image",
               kmodel_path="/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel",
               labels=["scratch", "dent", "crack", "stain"],
               rgb888p_size=[400, 300], model_input_size=[320, 320],
               display_size=[400, 300], conf_thresh=0.25, nms_thresh=0.45,
               max_boxes_num=50, debug_mode=0)
    log("CONSTRUCTED free=%d" % gc.mem_free())

    y.config_preprocess()
    log("PREPROCESS_CONFIGURED free=%d" % gc.mem_free())
    import nncase_runtime as nn
    nn.shrink_memory_pool()
    gc.collect()
    log("SHRUNK free=%d" % gc.mem_free())

    s.run()
    time.sleep_ms(800)
    gc.collect()
    log("SENSOR_RUNNING free=%d" % gc.mem_free())

    b = s.snapshot(chn=CAM_CHN_ID_1)
    log("SNAPSHOT %s %s" % (b.width(), b.height()))

    roi = b.copy()
    rgb = roi.to_rgb888()
    hwc = rgb.to_numpy_ref()
    h, w, c = hwc.shape
    chw = hwc.reshape((h * w, c)).transpose().copy().reshape((c, h, w))
    log("CHW %s" % str(chw.shape))

    t = y.preprocess(chw)
    log("PREPROCESSED")
    r = y.inference(t)
    log("INFERRED %s %s" % (str(r[0].shape), r[0].dtype))
    d = y.postprocess(r)
    log("POSTPROCESSED %d" % (len(d[0]) if d else 0))
    log("DONE free=%d" % gc.mem_free())
except Exception as e:
    log("ERROR %r" % e)