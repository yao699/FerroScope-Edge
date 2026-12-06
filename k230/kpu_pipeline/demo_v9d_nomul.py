"""Run v9d without div255 (board normalizes uint8 0-255 -> 0-1 itself).

The div255 deploy model double-normalized and produced all-zero scores on the
board.  This runner expects:
    /sdcard/kpu_pipeline/models/t08_full_v9d_512_uint8.kmodel
(no Mul in the graph; calibration is [0,1], matching the runtime input scale).
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode
import pp_fix512  # noqa: F401

SRC = "/sdcard/t13_640.py"
src = open(SRC).read()
src = src.replace(
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v6_320_uint8.kmodel"',
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9d_512_uint8.kmodel"',
)
src = src.replace(
    'LABELS = ["scratch", "dent", "crack", "stain"]',
    'LABELS = ["scratch", "dent", "stain"]',
)
src = src.replace("width=320, height=240, chn=CAM_CHN_ID_1", "width=640, height=480, chn=CAM_CHN_ID_1")
src = src.replace("rgb888p_size=[320, 240]", "rgb888p_size=[640, 480]")

det_decode.set_params(conf=0.25, nms=0.45, roi=[640, 480], model_input=[512, 512],
                      pad_x=0, pad_y=80)

g = {}
exec(src, g)
print("DEMO_V9D_NOMUL kmodel", g["KMODEL"].split("/")[-1])
g["run"](["--conf", "0.25"])