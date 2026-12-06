"""Generate the four-class demo pipeline from the three-class one.

The previous launcher overrode KMODEL before exec'ing the pipeline, but the
pipeline re-assigns KMODEL at module level, so the override was silently lost
and the "v4 demo" actually ran the v9b model with stain filtered out as crack.
This generator bakes the change into the source instead of patching globals.
"""
from pathlib import Path

SRC = Path("k230/kpu_pipeline/t13_v9b_3class.py")
DST = Path("k230/kpu_pipeline/t13_v4_demo4.py")

text = SRC.read_text(encoding="utf-8")

old_const = (
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9b_3class_320_uint8.kmodel"\n'
    'LABELS = ["scratch", "dent", "stain"]'
)
new_const = (
    'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel"\n'
    'LABELS = ["scratch", "dent", "crack", "stain"]\n'
    'DEMO_LABELS = ["scratch", "dent", "stain"]'
)
assert old_const in text, "constants block not found"
text = text.replace(old_const, new_const)

old_norm = '''def normalize_det(det):
    out = []
    if not det:
        return out
    boxes, ids, scores = det[0], det[1], det[2]
    for i in range(len(boxes)):
        x, y, w, h = boxes[i]
        cid = int(ids[i])
        out.append({
            "class_id": cid,
            "label": LABELS[cid] if 0 <= cid < len(LABELS) else str(cid),
            "score": round(float(scores[i]), 5),
            "x": round(float(x), 2), "y": round(float(y), 2),
            "w": round(float(w), 2), "h": round(float(h), 2),
        })
    return out'''

new_norm = '''def normalize_det(det):
    """Drop crack (class 2) and renumber stain 3 -> 2 for a three-class view.

    The crack weights are still inside the model; this filter only hides them.
    """
    out = []
    if not det:
        return out
    boxes, ids, scores = det[0], det[1], det[2]
    dropped = 0
    for i in range(len(boxes)):
        x, y, w, h = boxes[i]
        cid = int(ids[i])
        if cid == 2:
            dropped += 1
            continue
        if cid == 3:
            cid = 2
        if not 0 <= cid < len(DEMO_LABELS):
            continue
        out.append({
            "class_id": cid,
            "label": DEMO_LABELS[cid],
            "score": round(float(scores[i]), 5),
            "x": round(float(x), 2), "y": round(float(y), 2),
            "w": round(float(w), 2), "h": round(float(h), 2),
        })
    print("DEMO crack_suppressed", dropped, "kept", len(out))
    return out'''

assert old_norm in text, "normalize_det block not found"
text = text.replace(old_norm, new_norm)

header = '''"""Four-class v4 model presented as three classes (crack filtered out)."""
'''
text = header + text.split('"""', 2)[-1].lstrip("\n") if text.startswith('"""') else header + text

DST.write_text(text, encoding="utf-8")
print("WROTE", DST, len(text))