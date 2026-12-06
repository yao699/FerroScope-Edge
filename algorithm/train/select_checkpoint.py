"""Select the checkpoint with the best validation mAP@0.5.

Ultralytics' built-in ``best.pt`` is chosen by fitness (mAP50-95 weighted with
mAP50).  The T08 acceptance metric is val mAP@0.5, so this script evaluates the
saved per-epoch checkpoints on val and copies the winner to ``best.pt``.  The
original fitness-based checkpoint is preserved as ``best_fitness.pt``.

The test split is never read here.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", type=str, default="0")
    args = parser.parse_args()

    root = args.root.resolve()
    run_dir = (args.run_dir if args.run_dir.is_absolute() else root / args.run_dir).resolve()
    data = str((args.data or (root / "algorithm/artifacts/t08_dataset/data.yaml")).resolve())
    checkpoints = sorted(
        [p for p in (run_dir / "weights").glob("epoch*.pt")],
        key=lambda p: int(p.stem.replace("epoch", "")),
    )
    if not checkpoints:
        raise SystemExit(f"no epoch*.pt checkpoints in {run_dir / 'weights'}")

    from ultralytics import YOLO

    rows = []
    for ckpt in checkpoints:
        metrics = YOLO(str(ckpt)).val(
            data=data,
            split="val",
            imgsz=args.imgsz,
            batch=args.batch,
            device=args.device,
            workers=0,
            plots=False,
            project=str(run_dir / "eval" / "selection"),
            name=ckpt.stem,
            exist_ok=True,
            verbose=False,
        )
        overall = {k: float(v) for k, v in metrics.results_dict.items()}
        row = {
            "checkpoint": ckpt.name,
            "epoch": int(ckpt.stem.replace("epoch", "")),
            "mAP50": overall.get("metrics/mAP50(B)"),
            "mAP50_95": overall.get("metrics/mAP50-95(B)"),
            "precision": overall.get("metrics/precision(B)"),
            "recall": overall.get("metrics/recall(B)"),
        }
        rows.append(row)
        print(f"{row['epoch']:3d}  mAP50={row['mAP50']:.4f}  mAP50-95={row['mAP50_95']:.4f}")

    winner = max(rows, key=lambda r: (r["mAP50"] or 0.0, r["mAP50_95"] or 0.0))
    best = run_dir / "weights/best.pt"
    fitness_copy = run_dir / "weights/best_fitness.pt"
    if best.exists() and not fitness_copy.exists():
        shutil.copy2(best, fitness_copy)
    selected = run_dir / "weights" / winner["checkpoint"]
    shutil.copy2(selected, best)
    payload = {
        "selection_metric": "val metrics/mAP50(B)",
        "test_split_used": False,
        "winner": winner,
        "rows": rows,
        "best_path": str(best),
        "fitness_best_preserved": str(fitness_copy) if fitness_copy.exists() else None,
    }
    (run_dir / "selection.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"winner": winner, "best": str(best)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())