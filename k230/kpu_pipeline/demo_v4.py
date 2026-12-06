"""Three-class demo over the validated four-class v4 model.

The pipeline re-assigns KMODEL at module level, so overriding a global before
exec is silently lost.  This launcher instead patches the source text before
exec, which also keeps the file small enough for the board's upload channel.

The crack weights stay inside the model; only the reported detections are
filtered.  Do not describe this as a native three-class model.

Run with:  exec(open('/sdcard/demo_v4.py').read())
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode  # noqa: F401  (installs the correct YOLO11 postprocess)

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