"""Capture one 800x480 JPEG while streaming; save may reset USB but file persists."""
import sys
import time

sys.path.append("/sdcard/camera_lcd")
import app_common as ac
from media.media import MediaManager

print("CAP_1_OPEN")
sensor = ac.open_sensor({
    "camera_id": 2,
    "width": 800,
    "height": 480,
    "manual_exposure_us": None,
    "manual_gain_db": None,
    "hmirror": False,
    "vflip": False,
    "to_ide": False,
})
print("CAP_2_MEDIA")
MediaManager.init()
print("CAP_3_RUN")
sensor.run()
print("CAP_4_SLEEP")
time.sleep(2)
print("CAP_5_SNAP")
img = sensor.snapshot()
print("CAP_6_GOT", img.width(), img.height())
print("CAP_6B_COPY")
copy = img.copy()
print("CAP_7_STOP")
sensor.stop()
MediaManager.deinit()
print("CAP_8_SAVE_COPY")
copy.save("/sdcard/t39_capture.jpg", quality=90)
print("CAP_9_SAVED")
print("CAP_DONE")