"""T39 camera bring-up isolation: print markers, no full T39 loop."""
import sys
import time

sys.path.append("/sdcard/camera_lcd")

print("CHK_1_START")
import app_common as ac
from media.media import MediaManager

print("CHK_2_OPEN")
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
print("CHK_3_MEDIA")
MediaManager.init()
print("CHK_4_RUN")
sensor.run()
print("CHK_5_RUNNING")
time.sleep(2)
print("CHK_5B_EXPOSURE_RANGE", sensor.get_exposure_time_range())
print("CHK_5C_GC")
import gc
gc.collect()
print("CHK_5D_MEM", gc.mem_free())
print("CHK_5E_GAIN", type(sensor.again()), repr(sensor.again()))
print("CHK_5F_METHODS", [x for x in dir(sensor) if "gain" in x.lower() or "expo" in x.lower()])
print("CHK_6_SNAPSHOT")
img = sensor.snapshot()
print("CHK_7_GOT", img.width(), img.height())
print("CHK_7B_SAVE")
img.save("/sdcard/check.jpg", quality=90)
import os
print("CHK_7C_SAVED", os.stat("/sdcard/check.jpg")[6])
print("CHK_7A_STOP")
sensor.stop()
MediaManager.deinit()
try:
    sensor.stop()
except Exception as exc:
    print("CHK_STOP_ERR", exc)
try:
    MediaManager.deinit()
except Exception as exc:
    print("CHK_DEINIT_ERR", exc)
print("CHK_DONE")