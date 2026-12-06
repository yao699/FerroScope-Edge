"""Three-class demo over v4 with the training-consistent letterbox.

Same source patching as demo_v4.py, plus pp_fix, which replaces the vendor
preprocess (pad to 400x380 then squash) with pad-to-400x400 and an
aspect-preserving resize.  On PC that geometry recovers scratch 0.745 where the
vendor geometry only produced stain 0.239.

Run with:  exec(open('/sdcard/demo_ppfix.py').read())
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode  # noqa: F401  (installs the correct YOLO11 postprocess)
import pp_fix  # noqa: F401  (installs the training-consistent letterbox)

SRC = "/sdcard/kpu_pipeline/t13_v9b_3class.py"
OLD_KM = '/sdcard/kpu_pipeline/models/t08_full_v9b_3class_320_uint8.kmodel'
NEW_KM = '/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel'

src = open(SRC).read()
if OLD_KM not in src:
    raise SystemExit("KMODEL line not found")
src = src.replace(OLD_KM, NEW_KM)
src = src.replace(
    'LABELS = ["scratch", "dent", "stain"]',
    'LABELS = ["scratch", "dent", "crack", "stain"]',
)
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
g["run"]([])
