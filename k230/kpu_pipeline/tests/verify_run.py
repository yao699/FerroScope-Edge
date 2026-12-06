import json
import hashlib
from PIL import Image

for i in (1, 2, 3):
    j = json.load(open(f"k230/kpu_pipeline/t13_run{i}.json"))
    p = f"k230/kpu_pipeline/t13_run{i}_roi.jpg"
    im = Image.open(p)
    raw = open(p, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    print(i, im.format, im.size, im.mode, len(raw), sha == j["image_sha256"],
          j["status"], j["timings_ms"], len(j["detections"]))
t = json.load(open("k230/kpu_pipeline/t13_gpio_timeout.json"))
print("gpio", t["status"], t["error"], t["hardware_trigger"], t["trigger_source"])