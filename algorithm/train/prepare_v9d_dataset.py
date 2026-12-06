from pathlib import Path
import shutil, cv2
from ultralytics import YOLO

ROOT = Path(r"E:\Industrial monitoring")
SRC_DS = ROOT / "algorithm/artifacts/full_v9b_3class_dataset"
DST = ROOT / "algorithm/artifacts/full_v9d_3class_dataset"
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC_DS, DST)

model = YOLO(str(ROOT / "algorithm/train/runs/t08_full_v9c_3class_512/weights/best.pt"))
sources = []
for p in sorted((ROOT / "dataset/raw/_tmp_v9c_lit").glob("t13_*.jpg")):
    sources.append((p, "lit"))
for p in sorted((ROOT / "dataset/raw/_tmp_v9c_deploy").glob("t13_*.jpg")):
    sources.append((p, "low"))

added = []
for p, tag in sources:
    im = cv2.imread(str(p))
    h, w = im.shape[:2]
    r = model.predict(im, imgsz=512, conf=0.25, verbose=False)[0]
    best = None
    for b in r.boxes:
        cid = int(b.cls); cf = float(b.conf)
        if cid == 0 and (best is None or cf > best[0]):
            x1,y1,x2,y2 = [float(v) for v in b.xyxy[0]]
            best = (cf, x1,y1,x2,y2)
    if best is None:
        print("SKIP no scratch", p.name, tag)
        continue
    cf,x1,y1,x2,y2 = best
    x1=max(0,min(w-1,x1)); x2=max(0,min(w-1,x2)); y1=max(0,min(h-1,y1)); y2=max(0,min(h-1,y2))
    cx=((x1+x2)/2)/w; cy=((y1+y2)/2)/h; bw=(x2-x1)/w; bh=(y2-y1)/h
    name = f"scratch_{tag}_{p.stem[-6:]}.jpg"
    shutil.copy(p, DST/"images/train"/name)
    (DST/"labels/train"/(Path(name).stem+".txt")).write_text(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}\n", encoding="utf-8")
    added.append((name, cf, round(cx,3), round(cy,3)))
print("ADDED", len(added), added)
print("train images", len(list((DST/"images/train").glob("*"))), "labels", len(list((DST/"labels/train").glob("*.txt"))))
yaml = (DST/"data.yaml").read_text(encoding="utf-8")
yaml = yaml.replace(str(SRC_DS), str(DST))
(DST/"data.yaml").write_text(yaml, encoding="utf-8")
print((DST/"data.yaml").read_text(encoding="utf-8").splitlines()[:3])
