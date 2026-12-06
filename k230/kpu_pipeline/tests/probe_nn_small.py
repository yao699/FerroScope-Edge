import sys
sys.path.append("/sdcard")
sys.path.append("/sdcard/kpu_pipeline")
import os
import gc
import time
from media.sensor import *
from media.media import *

LOG = "/sdcard/kpu_pipeline/steady/probe_nn_small.log"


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
    s.set_framesize(width=64, height=64, chn=CAM_CHN_ID_0)
    s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
    s.set_framesize(width=64, height=64, chn=CAM_CHN_ID_1)
    s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_1)
    MediaManager.init()
    s.run()
    time.sleep_ms(500)
    gc.collect()
    log("CAMERA_RUNNING free=%d" % gc.mem_free())

    import nncase_runtime as nn
    log("IMPORT_NN free=%d" % gc.mem_free())

    k = nn.kpu()
    log("KPU_OBJECT free=%d" % gc.mem_free())
    nn.shrink_memory_pool()
    gc.collect()
    log("SHRUNK free=%d" % gc.mem_free())

    k.load_kmodel("/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel")
    log("KMODEL_LOADED free=%d" % gc.mem_free())

    b = s.snapshot(chn=CAM_CHN_ID_1)
    log("SNAPSHOT %s %s" % (b.width(), b.height()))
    log("DONE free=%d" % gc.mem_free())
except Exception as e:
    log("ERROR %r" % e)
