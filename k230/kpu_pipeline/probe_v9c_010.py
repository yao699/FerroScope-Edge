"""Run demo_v9c with the decoder threshold lowered to 0.10 (diagnostic)."""
import sys

sys.path.insert(0, "/sdcard")

src = open("/sdcard/demo_v9c.py").read()
src = src.replace("conf=0.15", "conf=0.10").replace('"--conf", "0.15"', '"--conf", "0.10"')
exec(src)