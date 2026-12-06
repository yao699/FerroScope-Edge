import json
import hashlib
from PIL import Image, ImageStat


def check_run(path, image, expect_status="ok"):
    d = json.load(open(path))
    im = Image.open(image)
    raw = open(image, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    assert d["task"] == "T13"
    assert d["status"] == expect_status, d["status"]
    assert d["trigger_id"] == 1
    assert d["roi"] == [400, 300]
    assert im.format == "JPEG" and im.size == (400, 300) and im.mode == "RGB"
    assert sha == d["image_sha256"]
    assert d["output"]["shape"] == [1, 8, 2100]
    assert d["output"]["input_shape"] == [3, 300, 400]
    for field in ("trigger_to_capture", "snapshot", "convert", "save", "chw",
                  "load", "preprocess", "inference", "postprocess", "total"):
        assert field in d["timings_ms"], field
    if d["run_id"].endswith("247576"):
        assert "stop" in d["timings_ms"] and "deinit" in d["timings_ms"]
    for det in d["detections"]:
        assert 0 <= det["x"] < 400 and 0 <= det["y"] < 300
        assert det["w"] > 0 and det["h"] > 0
        assert det["label"] in ("scratch", "dent", "crack", "stain")
        assert 0.0 < det["score"] <= 1.0
    stat = ImageStat.Stat(im)
    return d, im.size, len(raw), sha, [round(v, 2) for v in stat.mean], len(d["detections"])


rows = []
for i in (1, 2, 3, 4):
    rows.append((i,) + check_run(f"k230/kpu_pipeline/t13_run{i}.json",
                                  f"k230/kpu_pipeline/t13_run{i}_roi.jpg"))
t = json.load(open("k230/kpu_pipeline/t13_gpio_timeout.json"))
assert t["status"] == "timeout" and t["trigger_source"] == "gpio"
assert t["hardware_trigger"] is False and t["trigger_id"] is None
assert t["timings_ms"]["wait_trigger"] >= 950
print("T13_ASSERT_OK")
for r in rows:
    print("RUN", r[0], "jpg", r[3], "sha", r[4][:16], "mean", r[5], "dets", r[6],
          "total", r[1]["timings_ms"]["total"], "infer", r[1]["timings_ms"]["inference"])
print("GPIO_TIMEOUT", t["error"])