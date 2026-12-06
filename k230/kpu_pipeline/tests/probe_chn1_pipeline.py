# T13 probe: chn1 400x300 -> RGB888 -> CHW -> YOLO11 uint8 -> NMS.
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
s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
s.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
s.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)
MediaManager.init()
s.run()
time.sleep_ms(500)
gc.collect()
print("FREE_PRE", gc.mem_free())
t0 = time.ticks_ms()
b = s.snapshot(chn=CAM_CHN_ID_1)
t_cap = time.ticks_diff(time.ticks_ms(), t0)
roi565 = b.copy()
rgb = roi565.to_rgb888()
t_conv = time.ticks_diff(time.ticks_ms(), t0) - t_cap
s.stop()
MediaManager.deinit()
print("SNAP", b.width(), b.height(), "CAP_MS", t_cap, "CONV_MS", t_conv, "FREE", gc.mem_free())
t1 = time.ticks_ms()
roi565.save("/sdcard/t13_roi.jpg", quality=90)
t_save = time.ticks_diff(time.ticks_ms(), t1)
hwc = rgb.to_numpy_ref()
h, w, c = hwc.shape
chw = hwc.reshape((h * w, c)).transpose().copy().reshape((c, h, w))
print("CHW", chw.shape, chw.dtype, "SAVE_MS", t_save, "FREE", gc.mem_free())
del hwc
del rgb
del roi565
del b
gc.collect()
print("FREE_AFTER_IMG", gc.mem_free())

t2 = time.ticks_ms()
yolo = YOLO11(task_type="detect", mode="image", kmodel_path=KMODEL, labels=LABELS,
              rgb888p_size=[400, 300], model_input_size=[320, 320],
              display_size=[400, 300], conf_thresh=0.25, nms_thresh=0.45,
              max_boxes_num=50, debug_mode=0)
yolo.config_preprocess()
t_load = time.ticks_diff(time.ticks_ms(), t2)
print("LOAD_MS", t_load, "FREE", gc.mem_free())

t3 = time.ticks_ms()
tensors = yolo.preprocess(chw)
t_pre = time.ticks_diff(time.ticks_ms(), t3)
t4 = time.ticks_ms()
results = yolo.inference(tensors)
t_inf = time.ticks_diff(time.ticks_ms(), t4)
t5 = time.ticks_ms()
det = yolo.postprocess(results)
t_post = time.ticks_diff(time.ticks_ms(), t5)
print("TIMES", t_pre, t_inf, t_post)
print("OUT", results[0].shape, results[0].dtype)
print("DET", det)
print("FREE_END", gc.mem_free())
yolo.deinit()
print("CHN1_PIPELINE_OK")