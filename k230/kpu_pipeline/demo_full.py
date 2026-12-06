"""Run the four-class v4 detector on a full 640x480 frame.

Two things were wrong with the crop demo: the board fed a 400x300 centre crop
while every training frame was 640x480 (so the model saw ~1.6x zoom), and the
vendor postprocess decoded the wrong tensor layout.  This launcher patches the
on-board full-frame pipeline text for scale, model and decoder, and keeps the
crack filter so the output is presentable as three classes.

Run with:  exec(open('/sdcard/demo_full.py').read())
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode
import pp_fix640  # noqa: F401  (80-row letterbox for 640x480 -> 320x320)

SRC = "/sdcard/t13_640.py"
src = open(SRC).read()

src = src.replace(
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v6_320_uint8.kmodel"',
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel"',
)
src = src.replace("width=320, height=240, chn=CAM_CHN_ID_1", "width=640, height=480, chn=CAM_CHN_ID_1")
src = src.replace("rgb888p_size=[320, 240]", "rgb888p_size=[640, 480]")

det_decode.set_params(conf=0.25, nms=0.45, roi=[640, 480], model_input=[320, 320], pad_x=0, pad_y=80)

g = {}
exec(src, g)

DEMO = ["scratch", "dent", "stain"]
_orig = g["normalize_det"]


def normalize_det(det):
    out = []
    dropped = 0
    for it in _orig(det):
        cid = int(it.get("class_id", -1))
        if cid == 2:
            dropped += 1
            continue
        if cid == 3:
            cid = 2
        if not 0 <= cid < 3:
            continue
        it["class_id"] = cid
        it["label"] = DEMO[cid]
        out.append(it)
    print("DEMO crack_suppressed", dropped, "kept", len(out))
    return out


g["normalize_det"] = normalize_det
print("DEMO_FULL kmodel", g["KMODEL"].split("/")[-1])
g["run"]([])
