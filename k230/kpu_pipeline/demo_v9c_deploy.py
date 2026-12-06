"""Run v9c deploy (uint8 0-255 input, div255 baked into the graph) on 640x480.

The first v9c kmodel was calibrated in [0,1] while the board feeds raw uint8
0-255, so the KPU input saturated and the detections were both weak and in the
wrong place.  This runner expects the redesigned kmodel:
    /sdcard/kpu_pipeline/models/t08_full_v9c_deploy_u8.kmodel
(different path from the old v9c file; the old one is left untouched).

Run with:  exec(open('/sdcard/demo_v9c_deploy.py').read())
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode
import pp_fix512  # noqa: F401  (80-row letterbox, 640x480 -> 512x512)

SRC = "/sdcard/t13_640.py"
src = open(SRC).read()

src = src.replace(
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v6_320_uint8.kmodel"',
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9c_deploy_u8.kmodel"',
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
print("DEMO_V9C_DEPLOY kmodel", g["KMODEL"].split("/")[-1])
g["run"](["--conf", "0.25"])