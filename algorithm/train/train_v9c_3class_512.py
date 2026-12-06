"""Train v9c: v9b at 512 px so thin scratches survive the downsample.

At 320 the 640x480 frame is halved, which puts a 2-3 px scratch at 1-1.5 px —
right at the edge of what the network can see, and the v9b float model in fact
scores the current scratch sample as "stain 0.76".  This keeps the same data and
seed and only raises the input resolution, so the comparison isolates scale.

Board cost: KPU inference grows as (512/320)^2 ~ 2.56x, i.e. ~50 ms/frame from
the measured 19 ms, which is still far better than the 30 fps camera.
"""
from __future__ import annotations

from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "algorithm/artifacts/full_v9b_3class_dataset/data.yaml"
INIT = ROOT / "algorithm/train/runs/t08_full_v9b_3class_e40/weights/best.pt"
PROJECT = ROOT / "algorithm/train/runs"
NAME = "t08_full_v9c_3class_512"


def main() -> int:
    model = YOLO(str(INIT))
    model.train(
        data=str(DATA),
        epochs=60,
        imgsz=512,
        batch=8,
        patience=20,
        lr0=0.0005,
        project=str(PROJECT),
        name=NAME,
        exist_ok=True,
        seed=20261203,
        deterministic=True,
        workers=2,
        device=0,
        verbose=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())