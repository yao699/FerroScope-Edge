"""Train board-compatible 4-channel no-crack model from v4 best.pt."""
from pathlib import Path

from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "algorithm/artifacts/full_v8_4class_dataset/data.yaml"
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
        name="t08_full_v8_4class_e60",
        exist_ok=True,
        verbose=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())