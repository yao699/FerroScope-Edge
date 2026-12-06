# T13 probe: camera image crop/convert API only (no inference).
from media.sensor import *
from media.media import *
import time

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565)
MediaManager.init()
s.run()
time.sleep_ms(500)
img = s.snapshot()
print("IMG", img.width(), img.height())
print("DIR", [n for n in dir(img) if n in ("crop", "copy", "to_rgb888", "to_numpy_ref", "compress", "save")])
crop = img.crop(200, 90, 400, 300)
print("CROP", crop.width(), crop.height())
rgb = crop.to_rgb888()
print("RGB", rgb.width(), rgb.height())
arr = rgb.to_numpy_ref()
print("ARR", arr.shape, arr.dtype)
s.stop()
MediaManager.deinit()
print("PROBE_OK")