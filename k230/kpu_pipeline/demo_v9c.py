"""Run v9c (three classes, 512 input) on a full 640x480 frame.

Why 512: at 320 the 640x480 frame is halved, which leaves a 2-3 px scratch at
1-1.5 px.  On the same captured frame the 320 model called the sample "stain
0.76" while the 512 model calls it "scratch 0.71", so the input size is what
matters here, not the decoder.

Prerequisites on the board:
    /sdcard/kpu_pipeline/models/t08_full_v9c_3class_512_uint8.kmodel
    /sdcard/det_decode.py  /sdcard/pp_fix512.py

Run with:  exec(open('/sdcard/demo_v9c.py').read())
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode
import pp_fix512  # noqa: F401  (80-row letterbox, 640x480 -> 512x512)

SRC = "/sdcard/t13_640.py"
src = open(SRC).read()

src = src.replace(
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v6_320_uint8.kmodel"',
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9c_3class_512_uint8.kmodel"',
)
# v9c has three classes; the four-class label list would make the decoder read
# a non-existent eighth row out of the [1, 7, 5376] output.
src = src.replace(
    'LABELS = ["scratch", "dent", "crack", "stain"]',
    'LABELS = ["scratch", "dent", "stain"]',
)
src = src.replace("width=320, height=240, chn=CAM_CHN_ID_1", "width=640, height=480, chn=CAM_CHN_ID_1")
src = src.replace("rgb888p_size=[320, 240]", "rgb888p_size=[640, 480]")

det_decode.set_params(conf=0.15, nms=0.45, roi=[640, 480], model_input=[512, 512],
                      pad_x=0, pad_y=80)

g = {}
exec(src, g)
print("DEMO_V9C kmodel", g["KMODEL"].split("/")[-1])
g["run"](["--conf", "0.15"])