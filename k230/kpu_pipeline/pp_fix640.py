"""Training-consistent letterbox for a full 640x480 frame.

The detector is trained on 640x480 frames, so the demo has to run on the full
frame too: feeding a 400x300 centre crop makes the model see roughly 1.6x
zoomed content, and on the reference frame the float model then calls a scratch
sample "stain 0.78" with a box covering half the image.

480 -> 640 means 80 rows of padding top and bottom, then a uniform resize to
320x320, which is what Ultralytics does at training time.
"""
from libs import YOLO as _vendor
from libs.YOLO import YOLO11

nn = _vendor.nn

PAD = 80  # (640 - 480) / 2


def config_preprocess(self, input_image_size=None):
    self.ai2d.pad([0, 0, 0, 0, PAD, PAD, 0, 0], 0, [114, 114, 114])
    self.ai2d.resize(nn.interp_method.tf_bilinear, nn.interp_mode.half_pixel)
    self.ai2d.build([1, 3, 480, 640], [1, 3, 320, 320])
    self._active_input_size = [640, 480]
    print("PPFIX640 pad", PAD)


YOLO11.config_preprocess = config_preprocess