"""Report raw output row maxima for whatever kmodel path is in /sdcard/km.txt.

Decoded boxes alone cannot distinguish a wrong class row from a wrong tensor,
and the row count here is authoritative: the model's own 4+nc decides it.  The
path indirection exists because uploading a new script costs a slow serial
transfer, while writing a short text file is one line.
"""
import sys

sys.path.insert(0, "/sdcard")

import pb  # noqa: E402
from libs.YOLO import YOLO11  # noqa: E402

KM = open("/sdcard/km.txt").read().strip()


def report(self, results):
    raw = results[0]
    a = raw[0]
    n = a.shape[0]
    c = a.shape[1]
    print("PROWS shape", raw.shape)
    out = []
    for r in range(n):
        row = a[r]
        mx = -1e9
        for i in range(c):
            v = row[i]
            if v > mx:
                mx = v
        out.append(round(float(mx), 4))
    print("PROWS max", out)
    return ([], [], [])


YOLO11.postprocess = report

g = {"KMODEL": KM, "chw_from_image": pb.chw}
exec(open("/sdcard/kpu_pipeline/t13_v9b_3class.py").read(), g)
g["run"]([])