"""T04 camera-only probe: reset the onboard sensor, grab one frame, print facts.

This deliberately does NOT touch the LCD, so it can be used when the LCD FFC is
not connected. Run on the board:

    python probe_camera.py
    python probe_camera.py --width 800 --height 480

It prints one `T04_CAMERA_PROBE {...}` JSON line with the best available sensor
identification (the CanMV API does not expose a stable model string on every
firmware), actual frame size, exposure/gain and exposure range.
"""

import app_common as ac
import config
import fps_stats as fs
from cli_utils import parse_opts


def _sensor_ident(sensor):
    """Return (method, value) for the first identification method that works."""
    for name in ("get_ident", "get_id", "get_sensor_id", "get_chip_id"):
        fn = getattr(sensor, name, None)
        if fn is None:
            continue
        try:
            return name, repr(fn())
        except Exception as exc:  # noqa: BLE001 - probe every candidate
            return name, "ERROR: %r" % (exc,)
    return None, None


def _value(obj, name):
    """Read an image/sensor property that may be an int attribute or a method."""
    value = getattr(obj, name, None)
    if value is None:
        return None
    try:
        return value() if callable(value) else value
    except Exception:  # noqa: BLE001 - optional diagnostic only
        return None


def main():
    opts = parse_opts(__import__("sys").argv[1:], config.DEFAULTS)
    sensor = None
    media_started = False
    probe = {"task": "T04", "probe": "camera_only", "simulated": ac.is_sim()}
    try:
        sensor = ac.open_sensor(opts)
        ac.start_media(sensor)
        media_started = True
        fs.sleep_ms(1000)
        img = sensor.snapshot()
        method, ident = _sensor_ident(sensor)
        probe.update({
            "board": config.BOARD,
            "sensor_expected": config.SENSOR_EXPECTED,
            "ident_method": method,
            "ident": ident,
            "width": _value(sensor, "width"),
            "height": _value(sensor, "height"),
            "image_width": _value(img, "width"),
            "image_height": _value(img, "height"),
            "exposure_us": ac.read_exposure(sensor),
            "gain_db": ac.read_gain(sensor),
            "exposure_range_us": ac.read_exposure_range(sensor),
            "pixformat": "RGB565",
            "lcd_used": False,
        })
        ac.emit("T04_CAMERA_PROBE", probe)
    except Exception as exc:  # noqa: BLE001 - report the real failure
        probe["error"] = repr(exc)
        ac.emit("T04_CAMERA_PROBE", probe)
        raise
    finally:
        ac.stop_all(sensor, None, False, media_started)


if __name__ == "__main__":
    main()