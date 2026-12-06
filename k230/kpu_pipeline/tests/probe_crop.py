# T13 probe: discover image.crop signature.
from media.sensor import *
from media.media import *
import time

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565)
MediaManager.init()
s.run()
time.sleep_ms(300)
img = s.snapshot()
print("IMG", img.width(), img.height())
for label, args in (
    ("tuple4", ((200, 90, 400, 300),)),
    ("tuple2", ((200, 90), (400, 300))),
    ("kw", ()),
):
    try:
        if label == "kw":
            c = img.crop(x=200, y=90, w=400, h=300)
        else:
            c = img.crop(*args)
        print("OK", label, c.width(), c.height())
    except Exception as e:
        print("ERR", label, e)
s.stop()
MediaManager.deinit()
print("CROP_PROBE_DONE")