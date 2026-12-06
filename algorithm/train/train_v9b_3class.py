"""Train v9b: fine-tune v9 3-class with hard-negative oversampling."""
from __future__ import annotations

from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "algorithm/artifacts/full_v9b_3class_dataset/data.yaml"
INIT = ROOT / "algorithm/train/runs/t08_full_v9_3class_e60/weights/best.pt"
PROJECT = ROOT / "algorithm/train/runs"
NAME = "t08_full_v9b_3class_e40"


def main() -> int:
    model = YOLO(str(INIT))
    model.train(
        data=str(DATA),
        epochs=40,
        imgsz=320,
        batch=16,
        patience=15,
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