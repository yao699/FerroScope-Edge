"""T38 manual batch capture on K230 (real OV5647 only).

Run on the board via:
    python -m mpremote connect COM16 exec "exec(open('/sdcard/capture_manual.py').read())"

It saves COUNT real JPEGs under /sdcard/t38_raw and prints one JSON-like line
per image for the host ingester.  It does not synthesize images.
"""

import os
import time

from media.sensor import *
from media.media import *

OUT_DIR = "/sdcard/t38_raw"
COUNT = 20
INTERVAL_MS = 1000
WIDTH = 800
HEIGHT = 480
QUALITY = 90


def ticks_ms():
    try:
        return time.ticks_ms()
    except AttributeError:
        return int(time.time() * 1000)


def main():
    try:
        os.mkdir(OUT_DIR)
    except OSError:
        pass

    sensor = Sensor(id=2)
    sensor.reset()
    sensor.set_framesize(width=WIDTH, height=HEIGHT)
    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    started = ticks_ms()
    try:
        sensor.run()
        time.sleep(2)
        for index in range(1, COUNT + 1):
            img = sensor.snapshot()
            name = "t38_%02d.jpg" % index
            path = OUT_DIR + "/" + name
            try:
                img.save(path, quality=QUALITY)
            except TypeError:
                img.save(path)
            size = os.stat(path)[6]
            try:
                exposure = sensor.exposure()
            except Exception:
                exposure = None
            try:
                gain = sensor.again()
            except Exception:
                gain = None
            print("T38_CAPTURE index=%d file=%s bytes=%d exposure_us=%s gain_db=%s board_ticks_ms=%d"
                  % (index, name, size, exposure, gain, ticks_ms() - started))
            time.sleep(INTERVAL_MS / 1000.0)
        print("T38_CAPTURE_DONE count=%d dir=%s" % (COUNT, OUT_DIR))
    finally:
        try:
            sensor.stop()
        except Exception:
            pass
        try:
            MediaManager.deinit()
        except Exception:
            pass


main()