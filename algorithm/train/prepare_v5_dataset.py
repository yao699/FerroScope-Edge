"""Build v5 dataset: v3 dataset + 10 new K230 scratch frames.

The new frames are from a freshly scratched object.  Their initial boxes are
the v4 crack detections converted to class 0 (scratch), because the user
confirmed these marks are scratches.  This is a data-repair bootstrap, not a
replacement for human review; the manifest records the source.
"""
from pathlib import Path
from PIL import Image
import json
import shutil


SRC = Path("dataset/raw/k230_ov5647/v1_20261202_new_scratch")
BASE = Path("algorithm/artifacts/full_v5_dataset")
V3 = Path("algorithm/artifacts/full_v3_dataset")


def main():
    if BASE.exists():
        shutil.rmtree(BASE)
    shutil.copytree(V3, BASE)

    images = sorted((SRC / "images").glob("*.jpg"))
    total = 0
    for img in images:
        width, height = Image.open(img).size
        payload = json.loads(
            (SRC / "json" / f"{img.stem}.json").read_text(encoding="utf-8")
        )
        lines = []
        for det in payload.get("detections", []):
            if det.get("score", 0) < 0.25:
                continue
            x, y, bw, bh = det["x"], det["y"], det["w"], det["h"]
            x1, y1 = max(0.0, x), max(0.0, y)
            x2, y2 = min(width, x + bw), min(height, y + bh)
            if x2 <= x1 or y2 <= y1:
                continue
            cx = (x1 + x2) / 2 / width
            cy = (y1 + y2) / 2 / height
            nw = (x2 - x1) / width
            nh = (y2 - y1) / height
            lines.append(f"0 {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")

        label = SRC / "labels" / f"{img.stem}.txt"
        label.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        shutil.copy2(img, BASE / "images/train" / img.name)
        shutil.copy2(label, BASE / "labels/train" / label.name)
        total += len(lines)

    data_yaml = (BASE / "data.yaml").read_text(encoding="utf-8")
    data_yaml = data_yaml.replace(
        "algorithm/artifacts/full_v3_dataset",
        "algorithm/artifacts/full_v5_dataset",
    )
    (BASE / "data.yaml").write_text(data_yaml, encoding="utf-8")

    print("images_added", len(images))
    print("boxes_added", total)
    print("train_images", len(list((BASE / "images/train").glob("*.jpg"))))
    print("train_labels", len(list((BASE / "labels/train").glob("*.txt"))))


if __name__ == "__main__":
    main()