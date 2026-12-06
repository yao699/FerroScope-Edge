"""K230 JSON + ROI replay for the project mainline.

This is the PC-side viewer for what the K230 actually wrote: one JSON per
capture plus the `_roi.jpg` next to it.  It shows the K230 detections (red)
and, with ``--v9d``, the PC float v9d detections on the same ROI (green).

It is deliberately offline: it does not need P4/C5/MQTT.  The live MQTT path
stays in ``mqtt_monitor.py``; this tool is for replay and demo evidence.

Examples:
    python -m pc_host.app.k230_replay --headless
    python -m pc_host.app.k230_replay --v9d --headless
    python -m pc_host.app.k230_replay --v9d
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_SOURCE = REPO_ROOT / "pc_host/samples/k230_v4_scratch"
DEFAULT_V9D = REPO_ROOT / "algorithm/train/runs/t08_full_v9d_3class_512/weights/best.pt"


@dataclass
class Pair:
    json_path: Path
    image_path: Path
    raw: dict
    k230_dets: list[dict]
    v9d_dets: list[dict] | None = None


def find_pairs(source: Path) -> list[Pair]:
    if not source.is_dir():
        raise FileNotFoundError(source)
    pairs: list[Pair] = []
    for jp in sorted(source.glob("*.json")):
        if jp.stem.endswith("_v1"):
            continue
        try:
            raw = json.loads(jp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(raw, dict) or "detections" not in raw:
            continue
        image = source / f"{jp.stem}_roi.jpg"
        if not image.exists():
            # Some exports use the JSON name without _roi.
            candidates = list(source.glob(f"{jp.stem}*.jpg"))
            if not candidates:
                continue
            image = candidates[0]
        dets = []
        for d in raw.get("detections") or []:
            if not isinstance(d, dict):
                continue
            if "x" in d and "y" in d and "w" in d and "h" in d:
                x, y, w, h = float(d["x"]), float(d["y"]), float(d["w"]), float(d["h"])
                bbox = [x, y, x + w, y + h]
            elif "bbox" in d and len(d["bbox"]) == 4:
                bbox = [float(v) for v in d["bbox"]]
            else:
                continue
            dets.append({"label": str(d.get("label", d.get("class_id", "?"))), "score": float(d.get("score", 0)), "bbox": bbox})
        pairs.append(Pair(json_path=jp, image_path=image, raw=raw, k230_dets=dets))
    return pairs


def run_v9d(pairs: list[Pair], model_path: Path, imgsz: int, conf: float) -> None:
    from ultralytics import YOLO
    from pc_host.app.v9d_demo import run_one

    model = YOLO(str(model_path))
    for pair in pairs:
        frame = run_one(model, pair.image_path, imgsz, conf)
        pair.v9d_dets = [
            {"label": d["label"], "score": d["score"], "bbox": d["bbox_xyxy"]}
            for d in frame.detections
        ]


def summary_line(pair: Pair) -> str:
    k = ",".join(f"{d['label']}:{d['score']:.3f}" for d in pair.k230_dets) or "-"
    v = ",".join(f"{d['label']}:{d['score']:.3f}" for d in (pair.v9d_dets or [])) or "-"
    return f"{pair.image_path.name} | K230={k} | v9dPC={v}"


def headless(pairs: list[Pair]) -> int:
    kcount = Counter()
    vcount = Counter()
    for pair in pairs:
        kcount.update(d["label"] for d in pair.k230_dets)
        if pair.v9d_dets is not None:
            vcount.update(d["label"] for d in pair.v9d_dets)
        print("REPLAY", summary_line(pair))
    print("REPLAY_SUMMARY", json.dumps({"pairs": len(pairs), "k230": dict(kcount), "v9d": dict(vcount) if vcount else None}, ensure_ascii=False))
    return 0


def ui(pairs: list[Pair], smoke: bool) -> int:
    import tkinter as tk
    from PIL import Image, ImageDraw, ImageTk

    root = tk.Tk()
    root.title("K230 JSON replay — red=K230, green=v9d PC")
    state = {"i": 0}
    canvas_w, canvas_h = 920, 640
    canvas = tk.Canvas(root, width=canvas_w, height=canvas_h, bg="#111")
    canvas.grid(row=0, column=0, rowspan=6, padx=6, pady=6)
    info = tk.StringVar()
    table = tk.Text(root, width=58, height=20, font=("Consolas", 9))
    table.grid(row=0, column=1, padx=6, pady=(6, 0))
    tk.Label(root, textvariable=info, justify="left", anchor="w").grid(row=1, column=1, sticky="ew", padx=6)

    def render():
        pair = pairs[state["i"]]
        img = Image.open(pair.image_path).convert("RGB")
        draw = ImageDraw.Draw(img)
        for d in pair.k230_dets:
            draw.rectangle(d["bbox"], outline="#ff4040", width=3)
            draw.text((d["bbox"][0] + 3, max(0, d["bbox"][1] - 12)), f"K {d['label']} {d['score']:.2f}", fill="#ff4040")
        for d in pair.v9d_dets or []:
            draw.rectangle(d["bbox"], outline="#00ff66", width=3)
            draw.text((d["bbox"][0] + 3, max(0, d["bbox"][1] - 12)), f"PC {d['label']} {d['score']:.2f}", fill="#00ff66")
        scale = min(canvas_w / img.width, canvas_h / img.height)
        img = img.resize((int(img.width * scale), int(img.height * scale)))
        state["tk"] = ImageTk.PhotoImage(img)
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=state["tk"])
        info.set(f"{state['i'] + 1}/{len(pairs)} {pair.image_path.name}\n"
                 f"K230: {len(pair.k230_dets)} boxes | v9d PC: {len(pair.v9d_dets or [])} boxes\n"
                 f"model: {pair.raw.get('kmodel', '-')}")
        table.delete("1.0", "end")
        for d in pair.k230_dets:
            table.insert("end", f"K230  {d['label']:<8} {d['score']:.4f} {d['bbox']}\n")
        for d in pair.v9d_dets or []:
            table.insert("end", f"v9dPC {d['label']:<8} {d['score']:.4f} {d['bbox']}\n")

    def step(delta: int):
        state["i"] = (state["i"] + delta) % len(pairs)
        render()

    tk.Button(root, text="◀", command=lambda: step(-1)).grid(row=2, column=1, sticky="ew", padx=6)
    tk.Button(root, text="▶", command=lambda: step(1)).grid(row=3, column=1, sticky="ew", padx=6)
    tk.Button(root, text="Quit", command=root.destroy).grid(row=4, column=1, sticky="ew", padx=6)
    render()
    if smoke:
        root.after(1200, root.destroy)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay K230 JSON+ROI images on PC")
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--v9d", action="store_true", help="also run PC v9d on each ROI")
    parser.add_argument("--model", default=str(DEFAULT_V9D))
    parser.add_argument("--imgsz", type=int, default=512)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--smoke-ui", action="store_true")
    args = parser.parse_args(argv)

    pairs = find_pairs(Path(args.source))
    if not pairs:
        print("ERROR: no K230 JSON+ROI pairs", file=sys.stderr)
        return 2
    if args.v9d:
        model_path = Path(args.model)
        if not model_path.exists():
            print(f"ERROR: model not found: {model_path}", file=sys.stderr)
            return 2
        run_v9d(pairs, model_path, args.imgsz, args.conf)
    if args.headless:
        return headless(pairs)
    return ui(pairs, args.smoke_ui)


if __name__ == "__main__":
    raise SystemExit(main())