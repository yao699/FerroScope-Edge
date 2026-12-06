"""PC-side v9d demo: real images -> float YOLO -> boxes/table/stats.

This is the accuracy half of the A plan.  It does not touch the K230 or the
quantized kmodel; it runs the float ``best.pt`` on the PC and records exactly
what was detected.  Use it for the PC accuracy demo and for comparing against
the board's v4 link-only output.

Examples:
    python -m pc_host.app.v9d_demo --headless --limit 10
    python -m pc_host.app.v9d_demo --source path\\to\\images --conf 0.25

The UI is intentionally small: image with boxes, detection table, per-class
counts, previous/next.  ``--headless`` is the reproducible/CI path.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_MODEL = REPO_ROOT / "algorithm/train/runs/t08_full_v9d_3class_512/weights/best.pt"
DEFAULT_SOURCE = REPO_ROOT / "algorithm/artifacts/full_v9d_3class_dataset/images/test"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass
class FrameResult:
    path: Path
    detections: list[dict]
    inference_ms: float

    @property
    def counts(self) -> Counter:
        return Counter(d["label"] for d in self.detections)


def list_images(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    if not source.is_dir():
        raise FileNotFoundError(source)
    return sorted(p for p in source.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)


def run_one(model, path: Path, imgsz: int, conf: float) -> FrameResult:
    import time

    t0 = time.perf_counter()
    result = model.predict(str(path), imgsz=imgsz, conf=conf, verbose=False, device="cpu")[0]
    elapsed = (time.perf_counter() - t0) * 1000.0
    detections: list[dict] = []
    names = result.names
    if result.boxes is not None:
        for box in result.boxes:
            cls_id = int(box.cls.item())
            xyxy = [float(v) for v in box.xyxy[0].tolist()]
            detections.append(
                {
                    "label": names.get(cls_id, str(cls_id)),
                    "class_id": cls_id,
                    "score": round(float(box.conf.item()), 5),
                    "bbox_xyxy": [round(v, 1) for v in xyxy],
                }
            )
    detections.sort(key=lambda d: d["score"], reverse=True)
    return FrameResult(path=path, detections=detections, inference_ms=round(elapsed, 1))


def record(frame: FrameResult) -> dict:
    return {
        "image": str(frame.path),
        "inference_ms": frame.inference_ms,
        "detections": frame.detections,
        "counts": dict(frame.counts),
    }


def print_frame(frame: FrameResult, idx: int, total: int) -> None:
    labels = ",".join(d["label"] for d in frame.detections) or "-"
    scores = ",".join(f"{d['score']:.3f}" for d in frame.detections[:4]) or "-"
    print(f"[{idx}/{total}] {frame.path.name} | {len(frame.detections)} boxes | {labels} | {scores} | {frame.inference_ms:.0f} ms")


def headless(model, images: list[Path], args) -> int:
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    totals = Counter()
    per_image = []
    out_file = out_path.open("w", encoding="utf-8")
    for i, path in enumerate(images, 1):
        frame = run_one(model, path, args.imgsz, args.conf)
        totals.update(frame.counts)
        rec = record(frame)
        rec["received_at"] = datetime.now().astimezone().isoformat(timespec="milliseconds")
        per_image.append(rec)
        out_file.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print_frame(frame, i, len(images))
    out_file.close()
    print("V9D_SUMMARY", json.dumps({"images": len(images), "class_counts": dict(totals), "out": str(out_path)}, ensure_ascii=False))
    return 0


def ui(model, images: list[Path], args) -> int:
    import tkinter as tk
    from PIL import Image, ImageDraw, ImageTk

    root = tk.Tk()
    root.title("K230 v9d PC review — float model (not board)")
    state = {"index": 0, "frames": []}

    canvas_w, canvas_h = 900, 620
    canvas = tk.Canvas(root, width=canvas_w, height=canvas_h, bg="#111")
    canvas.grid(row=0, column=0, rowspan=8, padx=6, pady=6)
    info = tk.StringVar()
    table = tk.Text(root, width=52, height=18, font=("Consolas", 9))
    table.grid(row=0, column=1, padx=6, pady=(6, 0))
    tk.Label(root, textvariable=info, justify="left", anchor="w").grid(row=1, column=1, sticky="ew", padx=6)
    stats_var = tk.StringVar()
    tk.Label(root, textvariable=stats_var, justify="left", anchor="w", font=("Consolas", 9)).grid(row=2, column=1, sticky="ew", padx=6)

    def render():
        idx = state["index"]
        frame = state["frames"][idx]
        img = Image.open(frame.path).convert("RGB")
        draw = ImageDraw.Draw(img)
        for d in frame.detections:
            x1, y1, x2, y2 = d["bbox_xyxy"]
            draw.rectangle([x1, y1, x2, y2], outline="#00ff66", width=3)
            draw.text((x1 + 3, max(0, y1 - 12)), f"{d['label']} {d['score']:.2f}", fill="#00ff66")
        scale = min(canvas_w / img.width, canvas_h / img.height)
        img = img.resize((int(img.width * scale), int(img.height * scale)))
        state["tkimg"] = ImageTk.PhotoImage(img)
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=state["tkimg"])
        info.set(f"{idx + 1}/{len(state['frames'])}  {frame.path.name}\n{frame.inference_ms:.1f} ms  boxes={len(frame.detections)}")
        table.delete("1.0", "end")
        for d in frame.detections:
            table.insert("end", f"{d['label']:<8} {d['score']:.4f}  {d['bbox_xyxy']}\n")
        stats_var.set("session counts: " + json.dumps(dict(state["session_counts"]), ensure_ascii=False))

    def next_frame(delta: int):
        state["index"] = (state["index"] + delta) % len(state["frames"])
        render()

    def process_one():
        frame = run_one(model, images[state["index"]], args.imgsz, args.conf)
        state["frames"][state["index"]] = frame
        state["session_counts"].update(frame.counts)
        render()

    for path in images:
        state["frames"].append(FrameResult(path=path, detections=[], inference_ms=0.0))
    state["session_counts"] = Counter()
    process_one()

    tk.Button(root, text="◀", command=lambda: next_frame(-1)).grid(row=3, column=1, sticky="ew", padx=6)
    tk.Button(root, text="▶", command=lambda: next_frame(1)).grid(row=4, column=1, sticky="ew", padx=6)
    tk.Button(root, text="Run current (v9d float)", command=process_one).grid(row=5, column=1, sticky="ew", padx=6)
    tk.Button(root, text="Quit", command=root.destroy).grid(row=6, column=1, sticky="ew", padx=6)
    render()
    if args.smoke_ui:
        root.after(1200, root.destroy)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="v9d PC float demo (3 classes: scratch/dent/stain)")
    parser.add_argument("--model", default=str(DEFAULT_MODEL))
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--imgsz", type=int, default=512)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--limit", type=int, default=0, help="0 = all")
    parser.add_argument("--out", default="pc_host/storage/v9d_demo.jsonl")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--smoke-ui", action="store_true")
    args = parser.parse_args(argv)

    model_path = Path(args.model)
    if not model_path.exists():
        print(f"ERROR: model not found: {model_path}", file=sys.stderr)
        return 2
    images = list_images(Path(args.source))
    if args.limit > 0:
        images = images[: args.limit]
    if not images:
        print("ERROR: no images", file=sys.stderr)
        return 2

    from ultralytics import YOLO

    model = YOLO(str(model_path))
    if args.headless:
        return headless(model, images, args)
    return ui(model, images, args)


if __name__ == "__main__":
    raise SystemExit(main())