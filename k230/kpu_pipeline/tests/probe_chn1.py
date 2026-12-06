# T13 probe: sensor channel 0 RGB565 800x480 + channel 1 RGB888 400x300.
from media.sensor import *
from media.media import *
import time

s = Sensor(id=2)
s.reset()
s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
s.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
try:
    s.set_framesize(width=400, height=300, chn=CAM_CHN_ID_1)
    s.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)
    print("CHN1_CONFIG_OK")
except Exception as e:
    print("CHN1_CONFIG_ERR", e)
MediaManager.init()
s.run()
time.sleep_ms(500)
a = s.snapshot(chn=CAM_CHN_ID_0)
print("CHN0", a.width(), a.height(), a.format())
try:
    b = s.snapshot(chn=CAM_CHN_ID_1)
    print("CHN1", b.width(), b.height(), b.format())
except Exception as e:
    print("CHN1_SNAP_ERR", e)
s.stop()
MediaManager.deinit()
print("CHN1_PROBE_DONE")