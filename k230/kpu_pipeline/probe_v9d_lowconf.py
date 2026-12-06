import sys
sys.path.insert(0, "/sdcard")
import det_decode
import pp_fix512  # noqa
src = open("/sdcard/t13_640.py").read()
src = src.replace('KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v6_320_uint8.kmodel"',
                  'KMODEL = "/sdcard/kpu_pipeline/models/t08_full_v9d_deploy_u8.kmodel"')
src = src.replace('LABELS = ["scratch", "dent", "crack", "stain"]',
                  'LABELS = ["scratch", "dent", "stain"]')
src = src.replace("width=320, height=240, chn=CAM_CHN_ID_1", "width=640, height=480, chn=CAM_CHN_ID_1")
src = src.replace("rgb888p_size=[320, 240]", "rgb888p_size=[640, 480]")
det_decode.set_params(conf=0.01, nms=0.45, roi=[640, 480], model_input=[512, 512], pad_x=0, pad_y=80)
g = {}
exec(src, g)
g["run"](["--conf", "0.01"])