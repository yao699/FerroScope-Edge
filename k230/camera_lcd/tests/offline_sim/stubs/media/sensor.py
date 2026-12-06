"""Offline fake of media.sensor for the T04 simulation."""

import os
import time

CAM_CHN_ID_0 = 0


class FakeImage:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.last_text = ""

    def draw_string_advanced(self, x, y, size, text, color=(255, 0, 0)):
        self.last_text = text

    def draw_string(self, x, y, text, color=(255, 0, 0), scale=1):
        self.last_text = text

    def save(self, path, roi=None, quality=50):
        source = os.environ.get("K230_SIM_JPEG")
        if not source or not os.path.isfile(source):
            raise OSError("K230_SIM_JPEG is not set to a readable JPEG")
        with open(source, "rb") as src:
            data = src.read()
        with open(path, "wb") as dst:
            dst.write(data)


class Sensor:
    RGB565 = 1
    YUV420SP = 2
    RGB888 = 3

    def __init__(self, id=0):
        self.id = id
        self._width = 800
        self._height = 480
        self._exposure = 5000
        self._gain = 0
        self.auto = True
        self.running = False
        self.frames = 0

    def reset(self):
        self.frames = 0

    def set_framesize(self, width=800, height=480, chn=CAM_CHN_ID_0):
        self._width = width
        self._height = height

    def set_pixformat(self, pixformat):
        self.pixformat = pixformat

    def set_hmirror(self, enable):
        self.hmirror = enable

    def set_vflip(self, enable):
        self.vflip = enable

    def auto_exposure(self, enable):
        self.auto = enable

    def exposure(self, microseconds=None):
        if microseconds is not None:
            self._exposure = microseconds
        return self._exposure

    def again(self, gain=None):
        if gain is not None:
            self._gain = gain
        return self._gain

    def get_exposure_time_range(self):
        return (10000, 100)

    def width(self):
        return self._width

    def height(self):
        return self._height

    def run(self):
        self.running = True

    def stop(self):
        self.running = False

    def snapshot(self, chn=CAM_CHN_ID_0, timeout=1000, dump_frame=False):
        if not self.running:
            raise RuntimeError("sensor.run() was not called")
        frame_ms = float(os.environ.get("K230_SIM_FRAME_MS", "30"))
        time.sleep(frame_ms / 1000.0)
        self.frames += 1
        return FakeImage(self._width, self._height)