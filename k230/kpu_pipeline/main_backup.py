import time
import traceback
from media.sensor import *
from media.media import *

try:
    s = Sensor(id=0)
    s.reset()
    s.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
    s.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    s.run()
    time.sleep(1)
    img = s.snapshot()
    with open("/sdcard/camera_probe.txt", "w") as f:
        f.write("T04_CAMERA_PROBE_OK\n")
        f.write("width=%s height=%s\n" % (img.width(), img.height()))
    s.stop()
    MediaManager.deinit()
except Exception as e:
    with open("/sdcard/camera_probe.txt", "w") as f:
        f.write("T04_CAMERA_PROBE_ERR %r\n" % (e,))
        f.write(traceback.format_exc())