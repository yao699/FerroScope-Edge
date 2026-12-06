import sys
sys.path.append("/sdcard"); sys.path.append("/sdcard/kpu_pipeline"); sys.path.append("/sdcard/camera_lcd")
from libs.YOLO import YOLO11
import aidemo
def _pp(self, results):
    return aidemo.yolov8_det_postprocess(results[0][0],[400,300],[320,320],[400,300],len(self.labels),self.conf_thresh,self.nms_thresh,self.max_boxes_num)
YOLO11.postprocess = _pp
g={'__name__':'t13v9b'}
exec(open('/sdcard/kpu_pipeline/t13_v9b_3class.py').read(), g)
g['run'](['--conf','0.50'])
