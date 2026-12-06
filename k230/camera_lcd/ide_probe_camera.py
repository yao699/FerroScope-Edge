"""Standalone CanMV IDE camera probe for the onboard OV5647 on CSI2.

Paste/run this file from CanMV IDE over the USB CDC REPL. It has no project
imports, so it works even if only this one file is opened on the host.

Expected success line:
    T04_CAMERA_PROBE {... "ok": true ...}

The LCD is deliberately not touched.
"""

import time

from media.sensor import *
from media.media import *


def _safe_call(obj, name):
    try:
        value = getattr(obj, name, None)
        return value() if callable(value) else value
    except Exception:
        return None


def probe():
    sensor = None
    media_started = False
    result = {
        "task": "T04",
        "probe": "camera_only",
        "board": "01Studio CanMV-K230-LP4-V3.0",
        "expected_sensor": "OV5647 onboard CSI2/I2C4",
        "lcd_used": False,
    }
    try:
        # The board log reports the OV5647 on CSI2. Try the project default
        # first, then CSI2 explicitly if the default id does not bind.
        last_error = None
        for cid in (0, 2):
            try:
                sensor = Sensor(id=cid)
                sensor.reset()
                sensor.set_framesize(width=800, height=480, chn=CAM_CHN_ID_0)
                sensor.set_pixformat(Sensor.RGB565)
                result["sensor_id"] = cid
                break
            except Exception as exc:
                last_error = exc
                sensor = None
        if sensor is None:
            raise last_error if last_error else RuntimeError("no sensor id bound")

        MediaManager.init()
        media_started = True
        sensor.run()
        time.sleep(1)
        img = sensor.snapshot()

        result.update({
            "ok": True,
            "width": _safe_call(sensor, "width"),
            "height": _safe_call(sensor, "height"),
            "image_width": _safe_call(img, "width"),
            "image_height": _safe_call(img, "height"),
            "pixformat": "RGB565",
        })
    except Exception as exc:
        result.update({"ok": False, "error": repr(exc)})
    finally:
        if sensor is not None:
            try:
                sensor.stop()
            except Exception:
                pass
        if media_started:
            try:
                MediaManager.deinit()
            except Exception:
                pass

    print("T04_CAMERA_PROBE", result)


probe()