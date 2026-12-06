"""T39 mode probe: compress during streaming, write bytes after stop."""
import sys
import time

sys.path.append("/sdcard/camera_lcd")

from media.media import MediaManager
from media.sensor import CAM_CHN_ID_0, Sensor

WIDTH = 1280
HEIGHT = 720


def main(argv):
    print("PROBE3_START", WIDTH, HEIGHT)
    sensor = Sensor(id=2, buffer_num=1)
    sensor.reset()
    sensor.set_framesize(width=WIDTH, height=HEIGHT, chn=CAM_CHN_ID_0)
    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    sensor.run()
    print("PROBE3_AFTER_RUN")
    time.sleep(2)
    image = sensor.snapshot()
    print("PROBE3_GOT", image.width(), image.height())
    print("PROBE3_COMPRESS")
    data = image.compress(90)
    print("PROBE3_COMPRESSED", type(data), len(data) if data else 0)
    sensor.stop()
    try:
        MediaManager.deinit()
    except Exception:
        pass
    if data:
        with open("/sdcard/probe_mode3.jpg", "wb") as handle:
            handle.write(data)
        print("PROBE3_SAVED", len(data))
    print("PROBE3_DONE")


if __name__ == "__main__":
    main(sys.argv[1:])