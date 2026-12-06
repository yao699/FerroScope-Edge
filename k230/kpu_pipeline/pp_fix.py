"""Make the board's letterbox match the training-time one.

The vendor `config_preprocess` pads the 400x300 ROI to 400x380 and then resizes
to 320x320, which squashes the picture vertically.  Ultralytics instead keeps
the aspect ratio and pads symmetrically, and that difference is not cosmetic:
on the reference ROI the float model scores scratch 0.74 with a correct
letterbox but only stain 0.24 with the vendor geometry.

Padding to 400x400 first and then resizing uniformly reproduces the training
geometry exactly (verified on PC: 0.7451 vs 0.7445), so this patch swaps only
that step and leaves the rest of the vendor class alone.

Import this before building the pipeline:
    import pp_fix
"""
from libs import YOLO as _vendor
from libs.YOLO import YOLO11

nn = _vendor.nn  # re-exported nncase runtime module

PAD = 50  # (400 - 300) / 2


def config_preprocess(self, input_image_size=None):
    self.ai2d.pad([0, 0, 0, 0, PAD, PAD, 0, 0], 0, [114, 114, 114])
    self.ai2d.resize(nn.interp_method.tf_bilinear, nn.interp_mode.half_pixel)
    self.ai2d.build([1, 3, 300, 400], [1, 3, 320, 320])
    self._active_input_size = [400, 300]
    print("PPFIX pad", PAD)


YOLO11.config_preprocess = config_preprocess
