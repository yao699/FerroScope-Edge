# T13 probe: copy frame, stop sensor only, convert to ROI CHW.
from media.sensor import *
from media.media import *
import time
import gc
import ulab.numpy as np

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565)
MediaManager.init()
s.run()
time.sleep_ms(300)
img = s.snapshot()
still = img.copy()
print("STILL", still.width(), still.height(), "FREE", gc.mem_free())
s.stop()
gc.collect()
print("STOPPED", "FREE", gc.mem_free())
rgb = still.to_rgb888()
print("RGB", rgb.width(), rgb.height(), "FREE", gc.mem_free())
hwc = rgb.to_numpy_ref()
roi = hwc[90:390, 200:600, :]
h, w, c = roi.shape
chw = roi.reshape((h * w, c)).transpose().copy().reshape((c, h, w))
print("CHW", chw.shape, chw.dtype, "FREE", gc.mem_free())
del rgb, hwc, roi, still
gc.collect()
print("DONE", "FREE", gc.mem_free())