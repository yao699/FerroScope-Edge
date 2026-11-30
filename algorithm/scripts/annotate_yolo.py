#!/usr/bin/env python3
"""Interactive YOLO annotation tool for the K230 defect dataset.

The tool is deliberately small and dependency-light (OpenCV only).  It does
four things:

1. opens images from ``--images`` in a window;
2. lets the annotator draw axis-aligned boxes with the mouse;
3. writes Ultralytics YOLO labels (``class_id cx cy w h``, normalised);
4. can audit an existing label directory with ``--check`` without a GUI.

It never invents boxes.  If a scratch image has no box when the annotator
presses ``n``, the resulting empty label is an explicit "confirmed negative"
and the tool prints a warning.  For scratch images, press ``k`` to skip until
a box is drawn; skipped images remain unlabelled.

Usage (Windows, from repository root)::

    algorithm\\.venv\\Scripts\\python.exe algorithm/scripts/annotate_yolo.py ^
      --images dataset/raw/k230_ov5647/batch_20261129_30_manual/images ^
      --labels dataset/raw/k230_ov5647/batch_20261129_30_manual/labels ^
      --filter scratch

Keys while annotating:

    mouse drag   draw a box for the current class
    0..3         select class (scratch/dent/crack/stain)
    u            undo last box
    c            clear all boxes
    s            save and stay on this image
    n            save and go to next image
    k            skip this image without saving
    q / Esc      quit (unsaved changes are discarded)

The label audit (``--check``) exits 0 only when every image has a valid label
file; missing or malformed labels exit 1.  Use ``--summary`` for counts only.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import cv2
import numpy as np

CLASS_NAMES: tuple[str, ...] = ("scratch", "dent", "crack", "stain")
IMAGE_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".bmp"})

# BGR colours, one per class (red, orange, yellow, magenta).
CLASS_COLORS = (
    (0, 0, 255),
    (0, 165, 255),
    (0, 255, 255),
    (255, 0, 255),
)


@dataclass(frozen=True)
class Label:
    """One YOLO box in normalised coordinates."""

    class_id: int
    cx: float
    cy: float
    w: float
    h: float


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def xyxy_to_yolo(
    x1: float, y1: float, x2: float, y2: float, width: int, height: int,
    precision: int = 6,
) -> tuple[float, float, float, float]:
    """Convert pixel ``x1,y1,x2,y2`` to normalised ``cx,cy,w,h``.

    Boxes crossing an image border are clipped to the image.  Degenerate boxes
    (zero/negative area) raise ``ValueError`` rather than silently disappearing.
    """

    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    left = _clip(min(x1, x2), 0.0, float(width))
    right = _clip(max(x1, x2), 0.0, float(width))
    top = _clip(min(y1, y2), 0.0, float(height))
    bottom = _clip(max(y1, y2), 0.0, float(height))
    if right - left < 1.0 or bottom - top < 1.0:
        raise ValueError("box is degenerate after clipping (needs >=1 px per side)")
    cx = (left + right) / 2.0 / width
    cy = (top + bottom) / 2.0 / height
    w = (right - left) / width
    h = (bottom - top) / height
    values = (round(cx, precision), round(cy, precision), round(w, precision), round(h, precision))
    if not (0.0 < values[2] <= 1.0 and 0.0 < values[3] <= 1.0):
        raise ValueError("normalised width/height must be in (0, 1]")
    if not (0.0 <= values[0] <= 1.0 and 0.0 <= values[1] <= 1.0):
        raise ValueError("normalised centre must be in [0, 1]")
    return values


def yolo_to_xyxy(label: Label, width: int, height: int) -> tuple[int, int, int, int]:
    """Convert a normalised label back to clipped integer pixel corners."""

    if width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive")
    if not (0.0 <= label.cx <= 1.0 and 0.0 <= label.cy <= 1.0):
        raise ValueError("label centre must be in [0, 1]")
    if not (0.0 < label.w <= 1.0 and 0.0 < label.h <= 1.0):
        raise ValueError("label width/height must be in (0, 1]")
    x1 = int(round((label.cx - label.w / 2.0) * width))
    y1 = int(round((label.cy - label.h / 2.0) * height))
    x2 = int(round((label.cx + label.w / 2.0) * width))
    y2 = int(round((label.cy + label.h / 2.0) * height))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("box smaller than one pixel")
    return (
        max(0, min(width - 1, x1)),
        max(0, min(height - 1, y1)),
        max(0, min(width, x2)),
        max(0, min(height, y2)),
    )


def parse_label_line(line: str, class_count: int, width: int, height: int) -> Label:
    """Parse and validate one YOLO line (5 whitespace-separated fields)."""

    fields = line.split()
    if len(fields) != 5:
        raise ValueError(f"expected 5 fields, got {len(fields)}")
    try:
        class_id = int(fields[0])
        cx, cy, w, h = (float(value) for value in fields[1:])
    except ValueError as exc:
        raise ValueError(f"non-numeric field: {exc}") from exc
    if not 0 <= class_id < class_count:
        raise ValueError(f"class_id {class_id} outside 0..{class_count - 1}")
    for name, value in (("cx", cx), ("cy", cy), ("w", w), ("h", h)):
        if not np.isfinite(value):
            raise ValueError(f"{name} is not finite")
    if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0):
        raise ValueError("cx/cy outside [0, 1]")
    if not (0.0 < w <= 1.0 and 0.0 < h <= 1.0):
        raise ValueError("w/h outside (0, 1]")
    # A normalised box must have a positive pixel area at this resolution.
    if w * width < 1.0 or h * height < 1.0:
        raise ValueError("box smaller than one pixel")
    # Labels must describe a box inside the image; a centre near the border with
    # a large width would otherwise be silently clipped by yolo_to_xyxy().
    x1 = (cx - w / 2.0) * width
    y1 = (cy - h / 2.0) * height
    x2 = (cx + w / 2.0) * width
    y2 = (cy + h / 2.0) * height
    if x1 < -1.0 or y1 < -1.0 or x2 > width + 1.0 or y2 > height + 1.0:
        raise ValueError("box extends outside the image")
    return Label(class_id, cx, cy, w, h)


def load_labels(path: Path, class_count: int = len(CLASS_NAMES), width: int = 1, height: int = 1) -> list[Label]:
    """Load a YOLO label file; an empty file is a valid negative."""

    if not path.exists():
        raise FileNotFoundError(path)
    labels: list[Label] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            labels.append(parse_label_line(line, class_count, width, height))
        except ValueError as exc:
            raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return labels


def save_labels(path: Path, labels: Iterable[Label], width: int, height: int) -> None:
    """Write labels atomically (via a temporary file) with 6 decimals."""

    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for label in labels:
        # Re-validate through the pixel conversion so a corrupt label cannot be
        # written by this tool.
        yolo_to_xyxy(label, width, height)
        if not 0 <= label.class_id < len(CLASS_NAMES):
            raise ValueError(f"class_id {label.class_id} outside 0..{len(CLASS_NAMES) - 1}")
        lines.append(
            f"{label.class_id} {label.cx:.6f} {label.cy:.6f} {label.w:.6f} {label.h:.6f}"
        )
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    tmp.replace(path)


def label_path_for(images_dir: Path, labels_dir: Path, image_path: Path) -> Path:
    """Map an image to its sibling label path under ``labels_dir``."""

    relative = image_path.relative_to(images_dir)
    return (labels_dir / relative).with_suffix(".txt")


def iter_images(
    images_dir: Path,
    labels_dir: Path | None = None,
    class_filter: str | None = None,
    only_unlabeled: bool = False,
    recursive: bool = True,
) -> Iterator[tuple[Path, Path]]:
    """Yield ``(image, label)`` pairs in deterministic path order."""

    globber = images_dir.rglob if recursive else images_dir.glob
    images = sorted(
        path for path in globber("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )
    for image in images:
        if class_filter and class_filter not in image.stem:
            continue
        target = label_path_for(images_dir, labels_dir, image) if labels_dir else image.with_suffix(".txt")
        if only_unlabeled and target.exists():
            continue
        yield image, target


def _read_image(path: Path) -> np.ndarray:
    """Read an image with Unicode-safe Windows paths.

    ``cv2.imread`` uses the ANSI code page on Windows and fails on paths that
    contain non-ASCII characters (for example a Chinese user profile).
    """

    buffer = np.fromfile(str(path), dtype=np.uint8)
    if buffer.size == 0:
        raise ValueError(f"cannot read image: {path}")
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"cannot read image: {path}")
    return image


def _image_size(path: Path) -> tuple[int, int]:
    image = _read_image(path)
    height, width = image.shape[:2]
    return width, height


def summary(images_dir: Path, labels_dir: Path, class_names: Sequence[str] = CLASS_NAMES) -> dict:
    """Count images, labelled images and boxes per class; never opens a window."""

    result = {
        "images": 0,
        "labeled": 0,
        "unlabeled": 0,
        "empty_labels": 0,
        "boxes_by_class": {name: 0 for name in class_names},
        "invalid": [],
    }
    for image, label in iter_images(images_dir, labels_dir):
        result["images"] += 1
        if not label.exists():
            result["unlabeled"] += 1
            continue
        width, height = _image_size(image)
        try:
            labels = load_labels(label, len(class_names), width, height)
        except (ValueError, FileNotFoundError) as exc:
            result["invalid"].append({"label": str(label), "error": str(exc)})
            continue
        result["labeled"] += 1
        if not labels:
            result["empty_labels"] += 1
        for item in labels:
            name = class_names[item.class_id]
            result["boxes_by_class"][name] = result["boxes_by_class"].get(name, 0) + 1
    return result


class Annotator:
    """One-image OpenCV window with mouse box drawing."""

    def __init__(self, image_path: Path, label_path: Path) -> None:
        self.image_path = image_path
        self.label_path = label_path
        self.image = _read_image(image_path)
        if self.image is None:
            raise ValueError(f"cannot read image: {image_path}")
        self.height, self.width = self.image.shape[:2]
        self.labels: list[Label] = []
        if label_path.exists():
            self.labels = load_labels(label_path, len(CLASS_NAMES), self.width, self.height)
        self.current_class = 0
        self.drag_start: tuple[int, int] | None = None
        self.window = f"annotate: {image_path.name} ({self.width}x{self.height})"

    def _on_mouse(self, event: int, x: int, y: int, flags: int, param: object) -> None:
        if event == cv2.EVENT_LBUTTONDOWN:
            self.drag_start = (x, y)
        elif event == cv2.EVENT_LBUTTONUP and self.drag_start is not None:
            start_x, start_y = self.drag_start
            self.drag_start = None
            try:
                cx, cy, w, h = xyxy_to_yolo(start_x, start_y, x, y, self.width, self.height)
                self.labels.append(Label(self.current_class, cx, cy, w, h))
            except ValueError as exc:
                print(f"  ignored box: {exc}", file=sys.stderr)

    def _draw(self) -> np.ndarray:
        canvas = self.image.copy()
        for label in self.labels:
            x1, y1, x2, y2 = yolo_to_xyxy(label, self.width, self.height)
            colour = CLASS_COLORS[label.class_id % len(CLASS_COLORS)]
            cv2.rectangle(canvas, (x1, y1), (x2, y2), colour, 2)
            caption = f"{CLASS_NAMES[label.class_id]} {label.cx:.3f},{label.cy:.3f}"
            cv2.putText(canvas, caption, (x1, max(14, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.45, colour, 1, cv2.LINE_AA)
        if self.drag_start is not None:
            # Live rectangle preview is not available until the next mouse
            # event; drawing text is enough to show the drag is armed.
            cv2.putText(canvas, "drag armed", (8, 20), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, (0, 255, 0), 1, cv2.LINE_AA)
        header = (
            f"{self.image_path.name}  boxes={len(self.labels)}  "
            f"class={self.current_class}:{CLASS_NAMES[self.current_class]}  "
            f"label={'saved' if self.label_path.exists() else 'MISSING'}"
        )
        cv2.putText(canvas, header, (8, self.height - 28), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (255, 255, 255), 1, cv2.LINE_AA)
        help_text = "drag=box  0-3=class  u=undo c=clear s=save n=next k=skip q=quit"
        cv2.putText(canvas, help_text, (8, self.height - 8), cv2.FONT_HERSHEY_SIMPLEX,
                    0.40, (255, 255, 255), 1, cv2.LINE_AA)
        return canvas

    def run(self) -> str:
        cv2.namedWindow(self.window, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(self.window, self._on_mouse)
        try:
            while True:
                cv2.imshow(self.window, self._draw())
                key = cv2.waitKey(20) & 0xFF
                if key in (ord("q"), 27):
                    return "quit"
                if key == ord("s"):
                    save_labels(self.label_path, self.labels, self.width, self.height)
                    print(f"saved {self.label_path} ({len(self.labels)} boxes)")
                    continue
                if key == ord("n"):
                    if not self.labels:
                        print("  WARNING: saving an empty label = confirmed negative; "
                              "press k to skip a positive image instead", file=sys.stderr)
                    save_labels(self.label_path, self.labels, self.width, self.height)
                    print(f"saved {self.label_path} ({len(self.labels)} boxes)")
                    return "next"
                if key == ord("k"):
                    return "skip"
                if key == ord("u") and self.labels:
                    self.labels.pop()
                elif key == ord("c"):
                    self.labels.clear()
                elif ord("0") <= key <= ord("3"):
                    self.current_class = key - ord("0")
        finally:
            cv2.destroyWindow(self.window)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, required=True, help="image directory")
    parser.add_argument("--labels", type=Path, required=True, help="output label directory")
    parser.add_argument("--filter", default=None, help="only images whose stem contains this text")
    parser.add_argument("--only-unlabeled", action="store_true", help="skip images with an existing label")
    parser.add_argument("--start", type=int, default=0, help="0-based index into the filtered image list")
    parser.add_argument("--check", action="store_true", help="audit labels; no GUI; exit 1 on missing/invalid")
    parser.add_argument("--summary", action="store_true", help="print counts only; no GUI")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    images_dir: Path = args.images
    labels_dir: Path = args.labels
    if not images_dir.is_dir():
        print(f"error: image directory not found: {images_dir}", file=sys.stderr)
        return 2
    labels_dir.mkdir(parents=True, exist_ok=True)

    if args.check or args.summary:
        result = summary(images_dir, labels_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if args.check and (result["unlabeled"] or result["invalid"]):
            print(
                f"CHECK FAILED: {result['unlabeled']} unlabelled, "
                f"{len(result['invalid'])} invalid",
                file=sys.stderr,
            )
            return 1
        return 0

    pairs = list(iter_images(images_dir, labels_dir, args.filter, args.only_unlabeled))
    if not pairs:
        print("no matching images", file=sys.stderr)
        return 1
    if args.start:
        pairs = pairs[args.start:]
    for index, (image, label) in enumerate(pairs, start=args.start):
        print(f"[{index + 1}] {image} -> {label}")
        try:
            action = Annotator(image, label).run()
        except Exception as exc:  # noqa: BLE001 - shown to the annotator, then continue
            print(f"error on {image}: {exc}", file=sys.stderr)
            continue
        if action == "quit":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())