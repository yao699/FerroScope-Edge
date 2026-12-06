"""Train the T08 v1 baseline with Ultralytics YOLO11n.

This script intentionally does not evaluate the test split.  Run
``evaluate_export.py`` afterwards for val/test metrics and ONNX export.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def resolve(root: Path, value: str) -> str:
    path = Path(value)
    return str(path if path.is_absolute() else (root / path))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--name", type=str, default=None)
    parser.add_argument("--save-period", type=int, default=None, help="Save a checkpoint every N epochs (1 = every epoch).")
    parser.add_argument("--stop-epoch", type=int, default=None, help="Stop after this many epochs (for checkpoint selection).")
    args = parser.parse_args()

    root = args.root.resolve()
    config_path = args.config or root / "algorithm/train/configs/t08_yolo11n_320.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    model_path = resolve(root, config.pop("model"))
    data_path = resolve(root, config.pop("data"))
    if args.epochs is not None:
        config["epochs"] = args.epochs
    if args.name is not None:
        config["name"] = args.name
    if args.save_period is not None:
        config["save_period"] = args.save_period
    config["project"] = resolve(root, config["project"])
    config["data"] = data_path
    config["model"] = model_path

    import torch
    import ultralytics
    from ultralytics import YOLO

    run_meta = {
        "started_at": utc_now(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "ultralytics": ultralytics.__version__,
        "model": model_path,
        "data": data_path,
        "config": str(config_path),
        "args": config,
        "command": " ".join([sys.executable, *sys.argv]),
    }
    model = YOLO(model_path)
    if args.stop_epoch is not None:
        def _stop_after_epoch(trainer) -> None:
            if int(trainer.epoch) + 1 >= int(args.stop_epoch):
                trainer.stop_training = True

        model.add_callback("on_train_epoch_end", _stop_after_epoch)
        run_meta["stop_epoch"] = int(args.stop_epoch)
    results = model.train(**config)
    save_dir = Path(model.trainer.save_dir).resolve()
    run_meta["finished_at"] = utc_now()
    run_meta["save_dir"] = str(save_dir)
    run_meta["best"] = str(save_dir / "weights/best.pt")
    run_meta["last"] = str(save_dir / "weights/last.pt")
    if results is not None:
        run_meta["train_result_type"] = type(results).__name__
    (save_dir / "run_meta.json").write_text(json.dumps(run_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"save_dir": str(save_dir), "best": run_meta["best"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())