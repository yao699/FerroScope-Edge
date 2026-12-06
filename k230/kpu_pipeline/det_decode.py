# Pure-Python YOLO11/YOLOv8 detect decoder for the K230 board.
#
# Why this exists: libs.YOLO.YOLO11.postprocess() calls
# aidemo.yolov5_det_postprocess, which decodes the YOLOv5 layout
# [1, 5+nc, N] (x, y, w, h, objectness, classes...).  Our export is the
# YOLOv8/YOLO11 layout [1, 4+nc, N] with no objectness row, so the vendor
# decoder reads class 0 as objectness and shifts every class by one.
#
# Importing this module patches YOLO11.postprocess with a decoder that
# matches our layout and maps anchors back through the board letterbox
# (pad added to the bottom/right by libs.Utils.letterbox_pad_param).
import aidemo  # noqa: F401  (kept so the module matches vendor import order)
from libs.YOLO import YOLO11

_CONF = 0.5
_NMS = 0.45
_MAX = 50
_ROI = [400, 300]
_INPUT = [320, 320]
_PAD_X = 0
_PAD_Y = 0


def set_params(conf=None, nms=None, max_boxes=None, roi=None, model_input=None,
               pad_x=None, pad_y=None):
    global _CONF, _NMS, _MAX, _ROI, _INPUT, _PAD_X, _PAD_Y
    if conf is not None:
        _CONF = conf
    if nms is not None:
        _NMS = nms
    if max_boxes is not None:
        _MAX = max_boxes
    if roi is not None:
        _ROI = roi
    if model_input is not None:
        _INPUT = model_input
    if pad_x is not None:
        _PAD_X = pad_x
    if pad_y is not None:
        _PAD_Y = pad_y


def _iou(a, b):
    ax2 = a[0] + a[2]
    ay2 = a[1] + a[3]
    bx2 = b[0] + b[2]
    by2 = b[1] + b[3]
    ix = min(ax2, bx2) - max(a[0], b[0])
    iy = min(ay2, by2) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    inter = ix * iy
    union = a[2] * a[3] + b[2] * b[3] - inter
    return 0.0 if union <= 0 else inter / union


def decode(p, nc, conf, nms, max_boxes, roi, model_input, pad_x=0, pad_y=0):
    """Decode a [4+nc, N] prediction matrix into (boxes, ids, scores).

    The board letterboxes the source frame before the KPU (pp_fix* adds rows at
    the top and bottom), so model-space coordinates must first be divided by
    the letterbox scale and then have the padding subtracted.  Ignoring this
    shifts every box toward the top edge and inflates its height.
    """
    while hasattr(p, "shape") and len(p.shape) > 2:
        p = p[0]
    n = len(p[0])
    nch = len(p)
    src_w = float(roi[0]) + 2.0 * pad_x
    src_h = float(roi[1]) + 2.0 * pad_y
    scale_x = float(model_input[0]) / src_w
    scale_y = float(model_input[1]) / src_h
    cands = []
    for i in range(n):
        best = -1.0
        cid = -1
        row = 4
        for c in range(nc):
            s = float(p[row + c][i])
            if s > best:
                best = s
                cid = c
        if best < conf:
            continue
        cx = float(p[0][i]) / scale_x - pad_x
        cy = float(p[1][i]) / scale_y - pad_y
        bw = float(p[2][i]) / scale_x
        bh = float(p[3][i]) / scale_y
        cands.append([best, cid, cx - bw * 0.5, cy - bh * 0.5, bw, bh])
    cands.sort(key=lambda t: -t[0])
    keep = []
    for c in cands:
        ok = True
        for k in keep:
            if _iou(c[2:6], k[2:6]) > nms:
                ok = False
                break
        if ok:
            keep.append(c)
            if len(keep) >= max_boxes:
                break
    boxes = []
    ids = []
    scores = []
    for c in keep:
        boxes.append([c[2], c[3], c[4], c[5]])
        ids.append(c[1])
        scores.append(c[0])
    print("DETDEC nch", nch, "anchors", n, "cands", len(cands), "keep", len(keep))
    return (boxes, ids, scores)


def postprocess(self, results):
    nc = len(self.labels)
    return decode(results[0], nc, _CONF, _NMS, _MAX, _ROI, _INPUT, _PAD_X, _PAD_Y)


YOLO11.postprocess = postprocess