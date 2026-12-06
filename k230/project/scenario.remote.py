# K230 场景快速验证器（修正版）
#
# 用于验证 4 类 YOLO11 kmodel：
#   scratch / dent / crack / stain
#
# 关键修正：
#   1. 只接受 .kmodel，不接受 .pt
#   2. 按 YOLO11 的 [1, 4+nc, N] 解码，不用厂商 yolov5_det_postprocess
#   3. 对 400x300 ROI 的底部补边做反变换
#   4. 模型输入按 320x320 处理（你的日志输出 [1,8,2100] 对应 320）
#
# 用法：在 CanMV IDE 里运行本文件，或复制到 /sdcard/project/scenario.py 后运行。

import gc
import os
import time

from media.sensor import *
from media.media import *
from libs.YOLO import YOLO11

# ==================== 按你的板子修改这里 ====================
# 先用板上已有的 v4 4 类 320 模型做冒烟测试；
# 你的模型拷到 /sdcard/models/yolo11n_640_best.kmodel 后，把下面这行换掉。
KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v4_320_uint8.kmodel"
# KMODEL = "/sdcard/models/yolo11n_640_best.kmodel"
LABELS = ["scratch", "dent", "crack", "stain"]
NC = 4
ROI_W, ROI_H = 400, 300
MODEL_W, MODEL_H = 320, 320
CONF = 0.25
NMS = 0.45
MAX_BOXES = 50
# ==========================================================

# 400x300 -> 400x380（底部补 80）-> 320x320
PAD_BOTTOM = 80
SCALE_X = float(MODEL_W) / float(ROI_W)
SCALE_Y = float(MODEL_H) / float(ROI_H + PAD_BOTTOM)


def chw_from_image(img):
    hwc = img.to_numpy_ref()
    h, w, c = hwc.shape
    return hwc.reshape((h * w, c)).transpose().copy().reshape((c, h, w))


def iou(a, b):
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


def decode_yolo11(p, conf=CONF, nms=NMS, max_boxes=MAX_BOXES):
    """p: [4+nc, N]；返回 boxes/ids/scores，坐标已映射到 400x300 ROI。"""
    while hasattr(p, "shape") and len(p.shape) > 2:
        p = p[0]
    n = len(p[0])
    nch = len(p)
    print("DECODE nch=%d anchors=%d" % (nch, n))

    cands = []
    for i in range(n):
        best = -1.0
        cid = -1
        for c in range(NC):
            s = float(p[4 + c][i])
            if s > best:
                best = s
                cid = c
        if best < conf:
            continue

        cx = float(p[0][i]) / SCALE_X
        cy = float(p[1][i]) / SCALE_Y
        bw = float(p[2][i]) / SCALE_X
        bh = float(p[3][i]) / SCALE_Y

        x = cx - bw * 0.5
        y = cy - bh * 0.5
        # 裁剪到 ROI
        if x < 0:
            bw += x
            x = 0
        if y < 0:
            bh += y
            y = 0
        if x + bw > ROI_W:
            bw = ROI_W - x
        if y + bh > ROI_H:
            bh = ROI_H - y
        if bw <= 1 or bh <= 1:
            continue
        cands.append([best, cid, x, y, bw, bh])

    cands.sort(key=lambda t: -t[0])
    keep = []
    for c in cands:
        ok = True
        for k in keep:
            if iou(c[2:6], k[2:6]) > nms:
                ok = False
                break
        if ok:
            keep.append(c)
            if len(keep) >= max_boxes:
                break

    print("DECODE candidates=%d kept=%d" % (len(cands), len(keep)))
    boxes = []
    ids = []
    scores = []
    for c in keep:
        boxes.append([round(c[2], 2), round(c[3], 2), round(c[4], 2), round(c[5], 2)])
        ids.append(c[1])
        scores.append(round(c[0], 4))
    return boxes, ids, scores


def main():
    print("=== SCENARIO START ===")
    print("MODEL:", KMODEL)
    print("LABELS:", LABELS)
    print("ROI:", ROI_W, ROI_H, "INPUT:", MODEL_W, MODEL_H)

    if KMODEL.endswith(".pt"):
        print("ERROR: K230 不能加载 .pt，请使用 .kmodel")
        return
    try:
        size = os.stat(KMODEL)[6]
        print("MODEL_SIZE:", size)
    except Exception as e:
        print("ERROR: model not found:", repr(e))
        return

    sensor = None
    try:
        sensor = Sensor(id=2)
        sensor.reset()
        sensor.set_framesize(width=ROI_W, height=ROI_H, chn=CAM_CHN_ID_1)
        sensor.set_pixformat(Sensor.RGB888, chn=CAM_CHN_ID_1)
        MediaManager.init()
        sensor.run()
        time.sleep(1)
        img = sensor.snapshot(chn=CAM_CHN_ID_1)
        print("SNAPSHOT:", img.width(), img.height())
        rgb = img.copy().to_rgb888()
        chw = chw_from_image(rgb)
        print("CHW:", chw.shape, chw.dtype)

        # 先停相机，再加载模型，降低峰值内存
        sensor.stop()
        MediaManager.deinit()
        sensor = None
        del img
        del rgb
        gc.collect()
        print("MEM_FREE before load:", gc.mem_free())

        t0 = time.ticks_ms()
        yolo = YOLO11(
            task_type="detect",
            mode="image",
            kmodel_path=KMODEL,
            labels=LABELS,
            rgb888p_size=[ROI_W, ROI_H],
            model_input_size=[MODEL_W, MODEL_H],
            display_size=[ROI_W, ROI_H],
            conf_thresh=CONF,
            nms_thresh=NMS,
            max_boxes_num=MAX_BOXES,
            debug_mode=0,
        )
        yolo.config_preprocess()
        print("LOAD_MS:", time.ticks_diff(time.ticks_ms(), t0))

        tensors = yolo.preprocess(chw)
        results = yolo.inference(tensors)
        print("OUTPUT_SHAPE:", results[0].shape, results[0].dtype)

        boxes, ids, scores = decode_yolo11(results[0])
        print("DETECTIONS:", len(boxes))
        for i in range(len(boxes)):
            print(
                "DET label=%s score=%.4f box=[%.2f,%.2f,%.2f,%.2f]"
                % (LABELS[ids[i]], scores[i], boxes[i][0], boxes[i][1], boxes[i][2], boxes[i][3])
            )
        print("=== SCENARIO DONE ===")
    except Exception as e:
        print("SCENARIO_ERROR:", repr(e))
    finally:
        try:
            if sensor is not None:
                sensor.stop()
        except Exception:
            pass
        try:
            MediaManager.deinit()
        except Exception:
            pass


main()