"""Run the v9b pipeline on the reference JPEG with a chosen kmodel.

mpremote only accepts short exec payloads, so this launcher lives on the card
and is started with a one-liner. Edit KM before uploading to switch models.
"""
import sys

sys.path.insert(0, "/sdcard")

import det_decode
import pb

KM = "/sdcard/kpu_pipeline/models/v9b_E_deploy.kmodel"

det_decode.set_params(conf=0.05)
g = {"KMODEL": KM, "chw_from_image": pb.chw}
exec(open("/sdcard/kpu_pipeline/t13_v9b_3class.py").read(), g)
g["run"]([])