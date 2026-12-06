"""Compare what AI2D actually produces against the PC's letterbox.

Every board-vs-PC disagreement so far could come from the model, from the
letterbox, or from the bytes I think the board is feeding.  This isolates the
middle term: run AI2D alone on the reference ROI, then print a coarse grid of
channel means so the PC can render the same picture and compare numbers instead
of trusting either side's assumptions.
"""
import sys

sys.path.insert(0, "/sdcard")

import image  # noqa: E402
import nncase_runtime as nn  # noqa: E402
from libs.AI2D import Ai2d  # noqa: E402

REF = "/sdcard/kpu_pipeline/runs/t13_20250101_103410_9251089_roi.jpg"
PAD = 50

im = image.Image(REF).to_rgb888()
arr = im.to_numpy_ref()
h, w, c = arr.shape
print("A2D src", w, h, c)
chw = arr.reshape((h * w, c)).transpose().copy().reshape((c, h, w))

ai2d = Ai2d(debug_mode=0)
ai2d.pad([0, 0, 0, 0, PAD, PAD, 0, 0], 0, [114, 114, 114])
ai2d.resize(nn.interp_method.tf_bilinear, nn.interp_mode.half_pixel)
ai2d.build([1, 3, h, w], [1, 3, 320, 320])
out = ai2d.run(chw).to_numpy()
print("A2D out", out.shape, out.dtype)
out = out[0]

# Coarse 4x4 grid of means per channel keeps the output short over serial.
for ch in range(3):
    vals = []
    for gy in range(4):
        for gx in range(4):
            acc = 0
            cnt = 0
            for y in range(gy * 80, gy * 80 + 80, 8):
                row = out[ch][y]
                for x in range(gx * 80, gx * 80 + 80, 8):
                    acc += row[x]
                    cnt += 1
            vals.append(acc // cnt)
    print("A2D grid ch", ch, vals)