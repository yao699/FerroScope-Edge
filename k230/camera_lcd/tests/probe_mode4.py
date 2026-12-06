"""T39 high-res probe using grayscale to cut memory; copy-before-stop is required."""
import sys
import time

sys.path.append("/sdcard/camera_lcd")

from media.media import MediaManager
from media.sensor import CAM_CHN_ID_0, Sensor

WIDTH = 1920
HEIGHT = 1080


def main(argv):
    print("PROBE4_START", WIDTH, HEIGHT)
    sensor = Sensor(id=2, buffer_num=1)
    sensor.reset()
    sensor.set_framesize(width=WIDTH, height=HEIGHT, chn=CAM_CHN_ID_0)
    sensor.set_pixformat(Sensor.GRAYSCALE)
    print("PROBE4_PIX", sensor.get_pixformat())
    MediaManager.init()
    sensor.run()
    print("PROBE4_AFTER_RUN")
    time.sleep(2)
    image = sensor.snapshot()
    print("PROBE4_GOT", image.width(), image.height())
    image_copy = image.copy()
    print("PROBE4_COPIED")
    sensor.stop()
    try:
        MediaManager.deinit()
    except Exception:
        pass
    image_copy.save("/sdcard/probe_mode4.jpg", quality=90)
    print("PROBE4_SAVED")
    print("PROBE4_DONE")


if __name__ == "__main__":
    main(sys.argv[1:])