#!/usr/bin/env python3
"""T50 PC host mock result UI - skeleton only.

MOCK ONLY: the records loaded here are hand-written synthetic rows
(``pc_host/samples/mock_results.jsonl``). This program does not talk to a
serial port, MQTT broker, camera or inference engine, and nothing it shows is
a real defect detection.

Entry points
-----------
    python pc_host/app/mock_ui.py                 # GUI (needs a display)
    python pc_host/app/mock_ui.py --headless      # parse + print, no window
    python pc_host/app/mock_ui.py --smoke-ui      # build window, load, auto-close
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import mock_data  # noqa: E402  (local module next to this file)

try:  # tkinter ships with CPython on Windows; keep headless import safe.
    import tkinter as tk
    from tkinter import messagebox, ttk

    TK_AVAILABLE = True
except ImportError:  # pragma: no cover - only on stripped Python builds
    tk = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    TK_AVAILABLE = False

TITLE = "PC Host Mock UI - T50 (MOCK ONLY)"
PREVIEW_W, PREVIEW_H = 560, 420
SOURCE_W, SOURCE_H = 640, 480
COLUMNS = (
    "image",
    "class",
    "confidence",
    "bbox",
    "trigger_id",
    "capture_latency_ms",
    "trigger_timestamp",
)
HEADINGS = {
    "image": "image",
    "class": "class",
    "confidence": "confidence",
    "bbox": "bbox",
    "trigger_id": "trigger_id",
    "capture_latency_ms": "capture_latency_ms",
    "trigger_timestamp": "trigger_timestamp",
}
WIDTHS = {
    "image": 235,
    "class": 70,
    "confidence": 78,
    "bbox": 150,
    "trigger_id": 82,
    "capture_latency_ms": 118,
    "trigger_timestamp": 205,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mock PC host result UI skeleton (MOCK ONLY synthetic data)."
    )
    parser.add_argument("--data", type=Path, default=None, help="JSONL mock dataset path")
    parser.add_argument(
        "--class-filter",
        "--class",
        dest="class_filter",
        default="ALL",
        choices=("ALL",) + mock_data.CLASSES,
        help="initial class filter (default: ALL)",
    )
    parser.add_argument(
        "--min-confidence", type=float, default=0.0, help="initial min confidence (0..1)"
    )
    parser.add_argument("--headless", action="store_true", help="print parsed stats, no window")
    parser.add_argument("--limit", type=int, default=10, help="rows printed by --headless")
    parser.add_argument(
        "--smoke-ui",
        action="store_true",
        help="build the window, load data, then close after --smoke-ms",
    )
    parser.add_argument("--smoke-ms", type=int, default=1200, help="auto-close delay for --smoke-ui")
    return parser


def run_headless(args: argparse.Namespace) -> int:
    data_path = args.data or mock_data.DEFAULT_DATA_PATH
    print("MOCK ONLY - synthetic rows, not real detections")
    print(f"data: {data_path}")
    try:
        rows = mock_data.load_mock_results(data_path)
        visible = mock_data.filter_results(rows, args.class_filter, args.min_confidence)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1

    stats = mock_data.compute_stats(visible)
    print(
        f"records={len(rows)} class_filter={args.class_filter} "
        f"min_confidence={args.min_confidence:.2f} shown={len(visible)}"
    )
    print("status: " + mock_data.format_stats(stats))
    print(f"rows (first {max(0, args.limit)} of {len(visible)}):")
    for row in visible[: max(0, args.limit)]:
        print(
            f"  {row['image']} class={row['class']} "
            f"conf={mock_data.format_confidence(row['confidence'])} "
            f"bbox={mock_data.format_bbox(row['bbox'])} "
            f"trigger_id={row['trigger_id']} latency_ms={row['capture_latency_ms']}"
        )
    print("OK: headless mock parse finished (no real protocol, no hardware)")
    return 0


class MockUI:
    """Minimal read-only dashboard over the mock dataset."""

    def __init__(self, root, args: argparse.Namespace) -> None:
        self.root = root
        self.args = args
        self.rows: list[dict] = []
        self.visible: list[dict] = []
        self.by_iid: dict[str, dict] = {}
        self.status_var = tk.StringVar(value="MOCK ONLY - 尚未加载数据")
        self.class_var = tk.StringVar(value=args.class_filter)
        self.conf_var = tk.DoubleVar(value=max(0.0, min(1.0, args.min_confidence)))

        root.title(TITLE)
        root.geometry("1200x660")
        root.minsize(980, 580)
        self._build_widgets()
        root.bind("<Escape>", lambda _event: root.destroy())
        self.load()

    # ---- layout ---------------------------------------------------------
    def _build_widgets(self) -> None:
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(side="top", fill="x")

        banner = ttk.Label(top, text="MOCK ONLY", foreground="#b00020")
        banner.pack(side="left")
        ttk.Label(top, text="  合成数据，非真实检测  ").pack(side="left")

        ttk.Label(top, text="类别").pack(side="left", padx=(12, 4))
        self.class_box = ttk.Combobox(
            top,
            textvariable=self.class_var,
            values=("ALL",) + mock_data.CLASSES,
            width=10,
            state="readonly",
        )
        self.class_box.pack(side="left")
        self.class_box.bind("<<ComboboxSelected>>", lambda _event: self.apply_filters())

        ttk.Label(top, text="最小置信度").pack(side="left", padx=(16, 4))
        self.conf_scale = ttk.Scale(
            top, from_=0.0, to=1.0, variable=self.conf_var, length=170, command=self._on_conf_change
        )
        self.conf_scale.pack(side="left")
        self.conf_label = ttk.Label(top, text=f"{self.conf_var.get():.2f}", width=5)
        self.conf_label.pack(side="left")

        ttk.Button(top, text="加载 mock 数据", command=self.load).pack(side="right", padx=(8, 0))
        ttk.Button(top, text="清空", command=self.clear).pack(side="right")

        main = ttk.Frame(self.root, padding=(10, 0))
        main.pack(side="top", fill="both", expand=True)

        left = ttk.LabelFrame(main, text="图像预览（占位，无真实图片）", padding=(6, 4))
        left.pack(side="left", fill="y", padx=(0, 10))
        self.preview = tk.Canvas(
            left, width=PREVIEW_W, height=PREVIEW_H, bg="#1e1e1e", highlightthickness=0
        )
        self.preview.pack(fill="both", expand=True)

        right = ttk.LabelFrame(main, text="检测结果（MOCK ONLY）", padding=(6, 4))
        right.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(right, columns=COLUMNS, show="headings", selectmode="browse")
        for name in COLUMNS:
            self.tree.heading(name, text=HEADINGS[name])
            self.tree.column(name, width=WIDTHS[name], anchor="w", stretch=(name == "image"))
        scroll = ttk.Scrollbar(right, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.on_select())

        bottom = ttk.Frame(self.root, padding=(10, 6))
        bottom.pack(side="bottom", fill="x")
        ttk.Label(bottom, textvariable=self.status_var, anchor="w").pack(fill="x")

    # ---- data actions ---------------------------------------------------
    def load(self) -> bool:
        try:
            self.rows = mock_data.load_mock_results(self.args.data)
        except (OSError, ValueError) as exc:
            self.rows = []
            self.visible = []
            self._refresh_tree()
            self._clear_preview()
            self.status_var.set(f"加载失败：{exc}")
            messagebox.showerror(TITLE, f"无法加载 mock 数据：\n{exc}")
            return False
        self.apply_filters()
        return True

    def clear(self) -> None:
        self.rows = []
        self.visible = []
        self._refresh_tree()
        self._clear_preview()
        self.status_var.set("已清空 | MOCK ONLY | 总数 0 | 显示 0 | 当前文件 -")

    def _on_conf_change(self, _value: str) -> None:
        self.conf_label.configure(text=f"{self.conf_var.get():.2f}")
        self.apply_filters()

    def apply_filters(self) -> None:
        label = (self.class_var.get() or "ALL").strip()
        threshold = max(0.0, min(1.0, float(self.conf_var.get())))
        try:
            self.visible = mock_data.filter_results(self.rows, label, threshold)
        except ValueError as exc:
            self.visible = []
            self.status_var.set(f"过滤参数无效：{exc}")
            self._refresh_tree()
            return
        self._refresh_tree()
        self._update_status(None)

    # ---- rendering ------------------------------------------------------
    def _refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.by_iid = {}
        for index, row in enumerate(self.visible):
            iid = str(index)
            self.by_iid[iid] = row
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    row["image"],
                    row["class"],
                    mock_data.format_confidence(row["confidence"]),
                    mock_data.format_bbox(row["bbox"]),
                    row["trigger_id"],
                    row["capture_latency_ms"],
                    row["trigger_timestamp"],
                ),
            )

    def _update_status(self, selected: dict | None) -> None:
        stats = mock_data.compute_stats(self.visible)
        per_class = "  ".join(f"{name}={count}" for name, count in stats["per_class"].items())
        current = selected["image"] if selected else "-"
        self.status_var.set(
            f"MOCK ONLY | 总数 {len(self.rows)} | 显示 {len(self.visible)} | "
            f"{per_class} | 缺陷 {stats['defects']} | "
            f"延迟均值 {stats['latency_avg_ms']} ms | 当前文件 {current}"
        )

    def on_select(self) -> None:
        selection = self.tree.selection()
        if not selection:
            self._clear_preview()
            self._update_status(None)
            return
        row = self.by_iid.get(selection[0])
        if row is None:
            return
        self._draw_preview(row)
        self._update_status(row)

    def _clear_preview(self) -> None:
        self.preview.delete("all")
        self.preview.create_text(
            PREVIEW_W / 2,
            PREVIEW_H / 2,
            text="NO IMAGE",
            fill="#9aa0a6",
            font=("Segoe UI", 26, "bold"),
        )
        self.preview.create_text(
            PREVIEW_W / 2,
            PREVIEW_H / 2 + 34,
            text="mock UI 仅占位，不加载真实图片",
            fill="#6b7075",
            font=("Segoe UI", 11),
        )

    def _draw_preview(self, row: dict) -> None:
        self.preview.delete("all")
        margin = 16
        scale = min((PREVIEW_W - 2 * margin) / SOURCE_W, (PREVIEW_H - 2 * margin) / SOURCE_H)
        ox = (PREVIEW_W - SOURCE_W * scale) / 2
        oy = (PREVIEW_H - SOURCE_H * scale) / 2
        self.preview.create_rectangle(
            ox, oy, ox + SOURCE_W * scale, oy + SOURCE_H * scale,
            outline="#3c4043", dash=(4, 4),
        )
        self.preview.create_text(
            PREVIEW_W / 2, 18, text="MOCK IMAGE PLACEHOLDER (640x480)", fill="#e8710a",
            font=("Segoe UI", 10, "bold"),
        )
        self.preview.create_text(
            PREVIEW_W / 2, PREVIEW_H / 2 - 12, text="NO IMAGE", fill="#9aa0a6",
            font=("Segoe UI", 22, "bold"),
        )
        self.preview.create_text(
            PREVIEW_W / 2, PREVIEW_H / 2 + 20, text=row["image"], fill="#8ab4f8",
            font=("Segoe UI", 10),
        )
        bbox = row.get("bbox") or []
        if len(bbox) == 4:
            x1, y1, x2, y2 = bbox
            self.preview.create_rectangle(
                ox + x1 * scale, oy + y1 * scale, ox + x2 * scale, oy + y2 * scale,
                outline="#00d26a", width=2,
            )
            self.preview.create_text(
                ox + x1 * scale + 4,
                oy + y1 * scale - 10,
                text=f"{row['class']} {mock_data.format_confidence(row['confidence'])}",
                fill="#00d26a", anchor="w", font=("Segoe UI", 9, "bold"),
            )
        else:
            self.preview.create_text(
                PREVIEW_W / 2, PREVIEW_H - 22,
                text="class=good（无缺陷）· MOCK ONLY", fill="#00d26a",
                font=("Segoe UI", 10, "bold"),
            )


def run_smoke(args: argparse.Namespace) -> int:
    if not TK_AVAILABLE:
        print("ERROR: tkinter is not available in this Python build")
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"ERROR: cannot open Tk window (no display?): {exc}")
        return 2
    ui = MockUI(root, args)
    root.after(max(0, args.smoke_ms), root.destroy)
    root.mainloop()
    print(
        f"UI smoke OK: window built, rows={len(ui.rows)} visible={len(ui.visible)}, "
        f"closed after {args.smoke_ms} ms"
    )
    return 0


def run_gui(args: argparse.Namespace) -> int:
    if not TK_AVAILABLE:
        print("ERROR: tkinter is not available; use --headless")
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"ERROR: cannot open Tk window (no display?): {exc}")
        return 2
    MockUI(root, args)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.headless:
        return run_headless(args)
    if args.smoke_ui:
        return run_smoke(args)
    return run_gui(args)


if __name__ == "__main__":
    raise SystemExit(main())