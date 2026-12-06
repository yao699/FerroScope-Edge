"""Grab one full 640x480 frame to /sdcard/full_frame.jpg.

The demo pipeline feeds a 400x300 centre crop, but the detector was trained on
full 640x480 frames, so the model sees roughly 1.6x zoomed content.  This grabs
the full frame so the same image can be scored on the PC as a scale control.

Saving while the camera is streaming drops the USB CDC link on this board, so
the frame is copied, the pipeline stopped, and only then written out.
"""
import gc
import time

from media.sensor import Sensor, CAM_CHN_ID_0
from media.media import MediaManager
import image

gc.collect()
sensor = Sensor(id=2)
sensor.reset()
sensor.set_framesize(width=640, height=480, chn=CAM_CHN_ID_0)
sensor.set_pixformat(Sensor.RGB565)
MediaManager.init()
sensor.run()
time.sleep_ms(500)
img = sensor.snapshot()
b = img.copy()
print("GRAB", b.width(), b.height(), gc.mem_free())
sensor.stop()
MediaManager.deinit()
time.sleep_ms(200)
b.save("/sdcard/full_frame.jpg", quality=90)
print("GRAB_SAVED", b.width(), b.height())