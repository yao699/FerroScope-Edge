"""Train v8 3-class (scratch/dent/stain) from the v4 4-class checkpoint.

Crack is merged into scratch in the dataset, so the new head has only
scratch/dent/stain and can never output crack.
"""
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "algorithm/artifacts/full_v8_3class_dataset/data.yaml"
INIT = ROOT / "algorithm/train/runs/t08_full_v4_e120/weights/best.pt"
PROJECT = ROOT / "algorithm/train/runs"


def main() -> int:
    model = YOLO(str(INIT))
    model.train(
        data=str(DATA),
        epochs=60,
        imgsz=320,
        batch=16,
        patience=20,
        seed=20261202,
        device=0,
        workers=2,
        project=str(PROJECT),
        name="t08_full_v8_3class_e60",
        exist_ok=True,
        verbose=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())