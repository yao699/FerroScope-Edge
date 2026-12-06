# T13 probe: crop ROI with ulab slicing and convert HWC->CHW.
from media.sensor import *
from media.media import *
import time
import ulab.numpy as np

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565)
MediaManager.init()
s.run()
time.sleep_ms(300)
img = s.snapshot()
rgb = img.to_rgb888()
hwc = rgb.to_numpy_ref()
print("HWC", hwc.shape, hwc.dtype)
roi = hwc[90:390, 200:600, :]
print("ROI", roi.shape)
h, w, c = roi.shape
chw = roi.reshape((h * w, c)).transpose().copy().reshape((c, h, w))
print("CHW", chw.shape, chw.dtype)
print("PIX", chw[0, 0, 0], chw[1, 0, 0], chw[2, 0, 0])
s.stop()
MediaManager.deinit()
print("NUMPY_ROI_OK")