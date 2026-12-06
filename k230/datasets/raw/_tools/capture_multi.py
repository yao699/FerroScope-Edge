# K230 dataset capture: one class per run, 10 images, 640x480 RGB565.
# Run in CanMV IDE. Change CLASS_NAME / SESSION / COUNT before each run.
# Output: /sdcard/datasets/<SESSION>/<CLASS_NAME>/<CLASS_NAME>_NNN.jpg
import os
import time
from media.sensor import Sensor, CAM_CHN_ID_0
from media.media import MediaManager
from media.display import Display

CLASS_NAME = "stain"          # scratch / dent / stain / good
SESSION = "v2_20261203"
COUNT = 10
INTERVAL_MS = 1500

OUT_DIR = "/sdcard/datasets/%s/%s" % (SESSION, CLASS_NAME)


def ensure_dir(path):
    parts = path.split("/")
    cur = ""
    for p in parts:
        if not p:
            continue
        cur += "/" + p
        try:
            os.mkdir(cur)
        except OSError:
            pass


def main():
    ensure_dir(OUT_DIR)
    Display.init(Display.VIRT, width=640, height=480, fps=15,
                 to_ide=True, quality=60)
    for i in range(1, COUNT + 1):
        sensor = None
        img = None
        try:
            sensor = Sensor(id=2)
            sensor.reset()
            sensor.set_framesize(width=640, height=480, chn=CAM_CHN_ID_0)
            sensor.set_pixformat(Sensor.RGB565, chn=CAM_CHN_ID_0)
            MediaManager.init()
            sensor.run()
            time.sleep_ms(800)
            img = sensor.snapshot()
            img = img.copy()
            Display.show_image(img)
            time.sleep_ms(300)
            sensor.stop()
            MediaManager.deinit()
            sensor = None
            path = "%s/%s_%03d.jpg" % (OUT_DIR, CLASS_NAME, i)
            img.save(path, quality=90)
            print("CAPTURE_OK", path, os.stat(path)[6])
        except Exception as e:
            print("CAPTURE_ERR", i, repr(e))
            try:
                if sensor is not None:
                    sensor.stop()
            except Exception:
                pass
            try:
                MediaManager.deinit()
            except Exception:
                pass
        time.sleep_ms(INTERVAL_MS)
    Display.deinit()
    print("CAPTURE_DONE", OUT_DIR, COUNT)


main()
