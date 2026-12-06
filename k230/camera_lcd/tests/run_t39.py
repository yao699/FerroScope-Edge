"""T39 board runner: avoid importing a possibly-stale module."""
import sys

sys.path.append("/sdcard/camera_lcd")

g = {
    "__name__": "t39mod",
    "__file__": "/sdcard/camera_lcd/resolution_roi.py",
}
exec(open("/sdcard/camera_lcd/resolution_roi.py").read(), g)
print("T39_RUNNER_HASMAIN", "main" in g)
g["main"]([
    "--modes", "800x480",
    "--frames", "30",
    "--pixformat", "rgb565",
    "--warmup_ms", "1000",
    "--out-dir", "/sdcard/resolution_roi/800p",
])
