"""Feed a JPEG from disk to the pipeline, in the same CHW layout production uses.

pb.py is a probe helper: replacing the pipeline's chw_from_image lets a fixed
image exercise the real kmodel path without the camera, so board and PC can be
compared on identical pixels.
"""
import image

REF = "/sdcard/kpu_pipeline/runs/t13_20250101_103410_9251089_roi.jpg"


def chw(img):
    im = image.Image(REF).to_rgb888()
    a = im.to_numpy_ref()
    h, w, c = a.shape
    print("PB_CHW", w, h, c)
    return a.reshape((h * w, c)).transpose().copy().reshape((c, h, w))


def hwc(img):
    im = image.Image(REF).to_rgb888()
    a = im.to_numpy_ref()
    print("PB_HWC", a.shape)
    return a