# T13 probe: one frame -> RGB888 ROI -> YOLO11/uint8 inference, no save.
import sys
sys.path.append("/sdcard")
import time
import gc
import ulab.numpy as np
from media.sensor import *
from media.media import *
from libs.YOLO import YOLO11

LABELS = ["scratch", "dent", "crack", "stain"]
KMODEL = "/sdcard/model_convert/t08_yolo11n_320_uint8.kmodel"

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565)
MediaManager.init()
s.run()
time.sleep_ms(500)
img = s.snapshot()
print("CAPTURED", img.width(), img.height())
rgb = img.to_rgb888()
print("RGB", rgb.width(), rgb.height())
hwc = rgb.to_numpy_ref()
roi = hwc[90:390, 200:600, :]
h, w, c = roi.shape
chw = roi.reshape((h * w, c)).transpose().copy().reshape((c, h, w))
print("CHW", chw.shape, chw.dtype, "FREE", gc.mem_free())
del rgb
del hwc
del roi
gc.collect()
s.stop()
MediaManager.deinit()
print("FREE_AFTER_STOP", gc.mem_free())

t0 = time.ticks_ms()
yolo = YOLO11(task_type="detect", mode="image", kmodel_path=KMODEL, labels=LABELS,
              rgb888p_size=[400, 300], model_input_size=[320, 320],
              display_size=[800, 480], conf_thresh=0.25, nms_thresh=0.45,
              max_boxes_num=50, debug_mode=0)
yolo.config_preprocess()
t_load = time.ticks_diff(time.ticks_ms(), t0)
print("LOAD_MS", t_load, "FREE", gc.mem_free())

t1 = time.ticks_ms()
tensors = yolo.preprocess(chw)
t_pre = time.ticks_diff(time.ticks_ms(), t1)
t2 = time.ticks_ms()
results = yolo.inference(tensors)
t_inf = time.ticks_diff(time.ticks_ms(), t2)
t3 = time.ticks_ms()
det = yolo.postprocess(results)
t_post = time.ticks_diff(time.ticks_ms(), t3)
print("TIMES", t_pre, t_inf, t_post)
print("OUT", results[0].shape, results[0].dtype)
print("DET", det)
yolo.deinit()
print("PIPELINE_PROBE_OK")