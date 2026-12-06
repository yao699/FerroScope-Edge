"""T39 mode probe: try a high-resolution mode with reduced framebuffer/FPS.

Run on the board:
    import probe_mode; probe_mode.main(["--width","1280","--height","720",
                                        "--fps","15","--buffers","1"])

The script never saves while the sensor is streaming; it snapshots, copies,
stops, then saves the copy. If the board resets, the host must record the
ClearCommError and reset; that is a real failure, not a Python result.
"""
import sys
import time

sys.path.append("/sdcard/camera_lcd")

from media.media import MediaManager
from media.sensor import CAM_CHN_ID_0, Sensor


DEFAULTS = {
    "width": 1280,
    "height": 720,
    "fps": 15,
    "buffers": 1,
    "warmup": 2.0,
}


def parse(argv, defaults):
    opts = dict(defaults)
    i = 0
    while i < len(argv):
        key = argv[i]
        if not key.startswith("--"):
            raise ValueError("bad option: %s" % key)
        name = key[2:].replace("-", "_")
        if name not in opts:
            raise ValueError("unknown option: %s" % key)
        if i + 1 >= len(argv):
            raise ValueError("missing value: %s" % key)
        value = argv[i + 1]
        if isinstance(opts[name], bool):
            opts[name] = value.lower() in ("1", "true", "yes", "on")
        elif isinstance(opts[name], int):
            opts[name] = int(value)
        elif isinstance(opts[name], float):
            opts[name] = float(value)
        else:
            opts[name] = value
        i += 2
    return opts


def main(argv):
    opts = parse(argv, DEFAULTS)
    print("PROBE_START", opts)

    sensor = Sensor(id=2, buffer_num=opts["buffers"])
    sensor.reset()

    print("PROBE_BUFFERS", opts["buffers"])

    sensor.set_framesize(width=opts["width"], height=opts["height"], chn=CAM_CHN_ID_0)
    try:
        sensor.set_framerate(opts["fps"])
        print("PROBE_FPS", opts["fps"])
    except Exception as exc:
        print("PROBE_FPS_ERR", repr(exc))

    sensor.set_pixformat(Sensor.RGB565)
    MediaManager.init()
    print("PROBE_BEFORE_RUN")
    sensor.run()
    print("PROBE_AFTER_RUN")

    time.sleep(opts["warmup"])
    print("PROBE_BEFORE_SNAP")
    image = sensor.snapshot()
    print("PROBE_GOT", image.width(), image.height())

    image_copy = image.copy()
    print("PROBE_COPIED")
    sensor.stop()
    MediaManager.deinit()
    print("PROBE_STOPPED")

    image_copy.save("/sdcard/probe_mode.jpg", quality=90)
    print("PROBE_SAVED")
    print("PROBE_DONE")


if __name__ == "__main__":
    main(sys.argv[1:])