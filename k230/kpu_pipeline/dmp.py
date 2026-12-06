"""Dump the raw kmodel output tensor to /sdcard/det_out.bin for offline study.

Decoding on the board works with a 2100-anchor matrix, yet the boxes it
produces sit on an implausible 4x4 lattice while the PC decodes the same
kmodel design cleanly.  Guessing at layouts costs a board round trip per
attempt, so this writes the tensor out once and lets the PC try every
layout at leisure.
"""
import aidemo  # noqa: F401
from libs.YOLO import YOLO11


def pp(self, results):
    a = results[0]
    try:
        open("/sdcard/det_out.bin", "wb").write(a.tobytes())
        print("DUMPED", a.shape, a.dtype, len(a.tobytes()))
    except Exception as exc:  # noqa: BLE001
        print("DUMPERR", exc)
    return ([], [], [])


YOLO11.postprocess = pp