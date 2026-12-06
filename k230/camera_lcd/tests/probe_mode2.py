"""T39 mode probe using Sensor(width=..., height=..., buffer_num=...) at construction.

Run: import probe_mode2; probe_mode2.main([])
"""
import sys
import time

sys.path.append("/sdcard/camera_lcd")

from media.media import MediaManager
from media.sensor import CAM_CHN_ID_0, Sensor

WIDTH = 1280
HEIGHT = 720


def main(argv):
    print("PROBE2_START", WIDTH, HEIGHT)
    sensor = Sensor(id=2, width=WIDTH, height=HEIGHT, fps=30, buffer_num=1)
    sensor.reset()
    print("PROBE2_RESET", sensor.width(), sensor.height())
    sensor.set_framesize(width=WIDTH, height=HEIGHT, chn=CAM_CHN_ID_0)
    print("PROBE2_FRAMESIZE", sensor.width(), sensor.height())
    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    print("PROBE2_BEFORE_RUN")
    sensor.run()
    print("PROBE2_AFTER_RUN")
    time.sleep(2)
    image = sensor.snapshot()
    print("PROBE2_GOT", image.width(), image.height())
    image_copy = image.copy()
    print("PROBE2_COPIED")
    sensor.stop()
    MediaManager.deinit()
    image_copy.save("/sdcard/probe_mode2.jpg", quality=90)
    print("PROBE2_SAVED")
    print("PROBE2_DONE")


if __name__ == "__main__":
    main(sys.argv[1:])