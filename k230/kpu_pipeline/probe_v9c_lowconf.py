"""One-off: run demo_v9c with the decoder threshold lowered to 0.01.

Purpose is diagnostic only: if the board's top score is far below the PC float
score (0.712) the uint8 quantization is lossy, not the decoder.
"""
import sys

sys.path.insert(0, "/sdcard")

src = open("/sdcard/demo_v9c.py").read()
src = src.replace("conf=0.25", "conf=0.01")
exec(src)