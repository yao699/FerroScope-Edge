"""Shared camera/display/storage helpers for the K230 T04 scripts.

Runs on CanMV MicroPython (board) and, with the stub media modules in
tests/offline_sim/stubs, on CPython for offline verification.
"""

import os
import sys
import json
import time
import hashlib

from media.sensor import *
from media.display import *
from media.media import *

import config
import fps_stats


def is_sim():
    try:
        return os.getenv("K230_SIM") == "1"
    except Exception:
        return False


def ensure_dir(path):
    """mkdir -p for MicroPython VFS paths such as /sdcard/camera_lcd/logs."""
    if not path:
        return
    absolute = path.startswith("/")
    current = "/" if absolute else ""
    for part in path.strip("/").split("/"):
        if not part:
            continue
        if current in ("", "/"):
            current = current + part
        else:
            current = current + "/" + part
        try:
            os.stat(current)
        except OSError:
            os.mkdir(current)


def join_path(directory, name):
    if directory.endswith("/"):
        return directory + name
    return directory + "/" + name


def stat_size(path):
    st = os.stat(path)
    try:
        return st.st_size
    except AttributeError:
        return st[6]


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(4096)
            if not chunk:
                break
            digest.update(chunk)
    try:
        return digest.hexdigest()
    except AttributeError:
        # CanMV MicroPython hashlib exposes digest()/digest_size/update but
        # not hexdigest() on some firmware builds.
        try:
            import ubinascii

            return ubinascii.hexlify(digest.digest()).decode()
        except Exception:
            return None


def free_space_mb(path):
    try:
        st = os.statvfs(path)
        return st[4] * st[0] / (1024.0 * 1024.0)
    except Exception:
        return None


def write_json(path, obj):
    with open(path, "w") as handle:
        handle.write(json.dumps(obj))
        handle.write("\n")


def append_jsonl(path, obj):
    with open(path, "a") as handle:
        handle.write(json.dumps(obj))
        handle.write("\n")


def read_exposure(sensor):
    try:
        return sensor.exposure()
    except Exception:
        return None


def read_gain(sensor):
    try:
        return float(sensor.get_gain_db())
    except Exception:
        try:
            # Some CanMV builds return an opaque struct from again(); it is
            # not JSON-serializable and must not leak into result records.
            value = sensor.again()
            return float(value)
        except Exception:
            return None


def read_exposure_range(sensor):
    try:
        value = sensor.get_exposure_time_range()
        return [value[0], value[1]]
    except Exception:
        return None


def open_sensor(opts):
    sensor = Sensor(id=opts["camera_id"])
    sensor.reset()
    sensor.set_framesize(width=opts["width"], height=opts["height"], chn=CAM_CHN_ID_0)
    sensor.set_pixformat(Sensor.RGB565)
    if opts["hmirror"]:
        sensor.set_hmirror(True)
    if opts["vflip"]:
        sensor.set_vflip(True)

    # auto_exposure() must be configured before sensor.run(); dynamic toggling
    # after run() is not supported by the CanMV sensor API.
    manual_us = opts["manual_exposure_us"]
    if manual_us is not None:
        sensor.auto_exposure(False)
        sensor.exposure(int(manual_us))
        if opts["manual_gain_db"] is not None:
            sensor.again(float(opts["manual_gain_db"]))
    else:
        try:
            sensor.auto_exposure(True)
        except Exception:
            pass
    return sensor


def open_display(opts):
    try:
        Display.init(
            Display.ST7701,
            width=opts["width"],
            height=opts["height"],
            to_ide=opts["to_ide"],
        )
    except TypeError:
        # Older firmware without to_ide keyword.
        Display.init(Display.ST7701, width=opts["width"], height=opts["height"])
    return Display


def start_media(sensor):
    MediaManager.init()
    sensor.run()


def draw_status(img, text, color=(255, 255, 0)):
    try:
        img.draw_string_advanced(8, 8, 24, text, color=color)
        return
    except Exception:
        pass
    try:
        img.draw_string(8, 8, text, color=color, scale=2)
    except Exception:
        pass


def show_frame(img):
    Display.show_image(img, 0, 0, layer=Display.LAYER_OSD0)


def stop_all(sensor, display, display_started, media_started):
    if sensor is not None:
        try:
            sensor.stop()
        except Exception as exc:
            print("T04_CLEANUP sensor.stop: %r" % (exc,))
    if display_started:
        try:
            Display.deinit()
        except Exception as exc:
            print("T04_CLEANUP Display.deinit: %r" % (exc,))
    try:
        if hasattr(os, "EXITPOINT_SLEEP"):
            os.exitpoint(os.EXITPOINT_SLEEP)
    except Exception:
        pass
    fps_stats.sleep_ms(100)
    if media_started:
        try:
            MediaManager.deinit()
        except Exception as exc:
            print("T04_CLEANUP MediaManager.deinit: %r" % (exc,))


def board_metadata(opts):
    return {
        "task": "T04",
        "board": config.BOARD,
        "sensor_expected": config.SENSOR_EXPECTED,
        "lcd_expected": config.LCD_EXPECTED,
        "firmware_target": config.FIRMWARE_TARGET,
        "firmware_asset": config.FIRMWARE_ASSET,
        "camera_id": opts["camera_id"],
        "width": opts["width"],
        "height": opts["height"],
        "pixformat": "RGB565",
        "display_mode": "ST7701",
        "to_ide": opts["to_ide"],
        "hmirror": opts["hmirror"],
        "vflip": opts["vflip"],
        "manual_exposure_us": opts["manual_exposure_us"],
        "manual_gain_db": opts["manual_gain_db"],
        "simulated": is_sim(),
    }


def emit(tag, obj):
    """One-line machine-readable serial record, easy to grep from a host log."""
    print("%s %s" % (tag, json.dumps(obj)))
    try:
        sys.stdout.flush()
    except Exception:
        pass