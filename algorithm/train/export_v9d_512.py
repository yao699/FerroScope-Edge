from pathlib import Path
from ultralytics import YOLO
ROOT=Path(r"E:\Industrial monitoring")
src=ROOT/"algorithm/train/runs/t08_full_v9d_3class_512/weights/best.pt"
m=YOLO(str(src))
out=m.export(format="onnx", imgsz=512, opset=12, simplify=False, dynamic=False, device=0)
print("EXPORT", out)
p=Path(out); dst=ROOT/"algorithm/train/exports/t08_full_v9d_3class_512.onnx"; dst.write_bytes(p.read_bytes())
print("COPIED", dst, dst.stat().st_size)
