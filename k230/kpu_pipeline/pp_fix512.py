"""Training-consistent letterbox for a 640x480 frame into a 512x512 model input.

Ultralytics letterboxes 640x480 to 512x384 and pads 64 rows top and bottom.
Padding the frame to 640x640 first (80 rows each side) and then resizing the
whole canvas by 0.8 is the same affine transform, and it lets AI2D do the pad
and the resize in one pass on the KPU.
"""
from libs import YOLO as _vendor
from libs.YOLO import YOLO11

nn = _vendor.nn

PAD = 80  # (640 - 480) / 2


def config_preprocess(self, input_image_size=None):
    self.ai2d.pad([0, 0, 0, 0, PAD, PAD, 0, 0], 0, [114, 114, 114])
    self.ai2d.resize(nn.interp_method.tf_bilinear, nn.interp_mode.half_pixel)
    self.ai2d.build([1, 3, 480, 640], [1, 3, 512, 512])
    self._active_input_size = [640, 480]
    print("PPFIX512 pad", PAD)


YOLO11.config_preprocess = config_preprocess