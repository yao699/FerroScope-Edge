#!/usr/bin/env python3
"""Dataset validator for the YOLO-format defect-detection dataset.

Checks performed
----------------
* image/label pairing in both directions (missing label, orphan label)
* image readability (PIL verify) and reported size
* label syntax: exactly 5 fields, integer class id, normalized box in [0, 1]
* class id range against ``dataset.yaml`` names (or inferred / --nc)
* exact-duplicate images by SHA-256, including train/val/test leakage
* per-split and per-class statistics, empty-label ("background") counts

Exit codes: 0 = no errors (warnings allowed), 1 = validation errors.

Layouts
-------
``split`` (default): ``<root>/images/<split>/...`` + ``<root>/labels/<split>/...``
``flat``           : ``--images-dir`` + ``--labels-dir`` (single split, no leak check)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Sequence

import yaml

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
TOLERANCE = 1e-6


def _read_names(data: Path | None, names: str | None, nc: int | None) -> tuple[list[str] | None, int | None]:
    if data is not None:
        payload = yaml.safe_load(Path(data).read_text(encoding="utf-8")) or {}
        raw = payload.get("names")
        if raw is not None:
            if isinstance(raw, dict):
                raw = [raw[key] for key in sorted(raw, key=lambda k: int(k))]
            return [str(item) for item in raw], len(raw)
        if payload.get("nc") is not None:
            return None, int(payload["nc"])
    if names:
        parsed = [item.strip() for item in names.split(",")]
        if any(not item for item in parsed):
            raise SystemExit("--names contains an empty class name")
        return parsed, len(parsed)
    return None, nc


def _iter_images(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        path for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(
    root: Path | None = None,
    splits: Sequence[str] = ("train", "val"),
    images_dir: Path | None = None,
    labels_dir: Path | None = None,
    class_names: Sequence[str] | None = None,
    nc: int | None = None,
    max_errors: int = 50,
    hash_check: bool = True,
    json_out: Path | None = None,
) -> dict[str, Any]:
    """Validate a dataset and return a statistics/error report."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def add_error(code: str, message: str, path: Path | str = "") -> None:
        errors.append({"code": code, "message": message, "path": str(path)})

    def add_warning(code: str, message: str, path: Path | str = "") -> None:
        warnings.append({"code": code, "message": message, "path": str(path)})

    if images_dir is not None or labels_dir is not None:
        if images_dir is None or labels_dir is None:
            raise SystemExit("--images-dir and --labels-dir must be used together")
        layout = "flat"
        split_roots = {"all": (Path(images_dir), Path(labels_dir))}
    else:
        if root is None:
            raise SystemExit("either --root or --images-dir/--labels-dir is required")
        layout = "split"
        split_roots = {
            split: (Path(root) / "images" / split, Path(root) / "labels" / split)
            for split in splits
        }

    stats: dict[str, Any] = {
        "layout": layout,
        "root": str(root) if root is not None else str(images_dir),
        "splits": {},
        "totals": Counter(),
        "class_counts": Counter(),
        "image_sizes": {},
    }
    hashes: dict[str, list[tuple[str, str]]] = defaultdict(list)
    inferred_max_class = -1

    for split, (image_root, label_root) in split_roots.items():
        images = _iter_images(image_root)
        if not images and layout == "split":
            add_error("split_missing", f"no images found for split '{split}'", image_root)
            stats["splits"][split] = {"images": 0, "boxes": 0, "empty_labels": 0}
            continue
        split_boxes = 0
        split_empty = 0
        split_class_counts: Counter = Counter()
        seen_labels: set[Path] = set()

        for image_path in images:
            rel = image_path.relative_to(image_root)
            label_path = label_root / rel.with_suffix(".txt")
            seen_labels.add(label_path)
            if not label_path.exists():
                add_error("label_missing", f"missing label file for {rel.as_posix()}", image_path)

            try:
                from PIL import Image

                with Image.open(image_path) as handle:
                    handle.verify()
                with Image.open(image_path) as handle:
                    width, height = handle.size
                stats["image_sizes"][rel.as_posix()] = [width, height]
            except Exception as exc:  # noqa: BLE001 - third-party decoders raise many types
                add_error("image_unreadable", f"{type(exc).__name__}: {exc}", image_path)
                continue

            if hash_check:
                hashes[_sha256(image_path)].append((split, rel.as_posix()))

            if not label_path.exists():
                continue
            try:
                lines = label_path.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError as exc:
                add_error("label_encoding", f"not UTF-8: {exc}", label_path)
                continue

            if not any(line.strip() for line in lines):
                split_empty += 1
            for line_number, line in enumerate(lines, start=1):
                if not line.strip():
                    continue
                parts = line.split()
                where = f"{label_path.name}:{line_number}"
                if len(parts) != 5:
                    add_error("label_fields", f"{where}: expected 5 fields, got {len(parts)}", label_path)
                    continue
                try:
                    class_id = int(parts[0])
                    values = [float(item) for item in parts[1:]]
                except ValueError:
                    add_error("label_number", f"{where}: non-numeric field", label_path)
                    continue
                if str(class_id) != parts[0]:
                    add_error("label_class", f"{where}: class id must be an integer", label_path)
                    continue
                inferred_max_class = max(inferred_max_class, class_id)
                if class_id < 0:
                    add_error("class_negative", f"{where}: negative class id {class_id}", label_path)
                    continue
                if class_id >= (len(class_names) if class_names else (nc if nc is not None else 10**9)):
                    limit = len(class_names) if class_names else (nc if nc is not None else 0)
                    add_error(
                        "class_out_of_range",
                        f"{where}: class id {class_id} outside [0, {limit})",
                        label_path,
                    )
                    continue
                cx, cy, box_w, box_h = values
                if any(value != value or value in (float("inf"), float("-inf")) for value in values):
                    add_error("label_nonfinite", f"{where}: non-finite bbox value", label_path)
                    continue
                if box_w <= 0 or box_h <= 0:
                    add_error("box_degenerate", f"{where}: non-positive width/height", label_path)
                    continue
                if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0):
                    add_error("box_center", f"{where}: center outside [0, 1]", label_path)
                    continue
                if box_w > 1.0 or box_h > 1.0:
                    add_error("box_size", f"{where}: width/height > 1", label_path)
                    continue
                left, right = cx - box_w / 2, cx + box_w / 2
                top, bottom = cy - box_h / 2, cy + box_h / 2
                if left < -TOLERANCE or top < -TOLERANCE or right > 1.0 + TOLERANCE or bottom > 1.0 + TOLERANCE:
                    add_error(
                        "box_outside",
                        f"{where}: bbox extends outside the image "
                        f"(x1={left:.4f}, y1={top:.4f}, x2={right:.4f}, y2={bottom:.4f})",
                        label_path,
                    )
                    continue
                split_boxes += 1
                split_class_counts[class_id] += 1

        label_files = sorted(label_root.rglob("*.txt")) if label_root.is_dir() else []
        for label_path in label_files:
            if label_path not in seen_labels:
                add_error("label_orphan", "label file without a matching image", label_path)

        stats["splits"][split] = {
            "images": len(images),
            "boxes": split_boxes,
            "empty_labels": split_empty,
            "class_counts": dict(sorted(split_class_counts.items())),
        }
        stats["totals"]["images"] += len(images)
        stats["totals"]["boxes"] += split_boxes
        stats["totals"]["empty_labels"] += split_empty
        stats["class_counts"].update(split_class_counts)

    # duplicate / leakage analysis
    duplicate_groups: list[dict[str, Any]] = []
    for digest, occurrences in sorted(hashes.items()):
        if len(occurrences) < 2:
            continue
        splits_seen = {split for split, _ in occurrences}
        duplicate_groups.append({"sha256": digest, "occurrences": [
            {"split": split, "path": rel} for split, rel in occurrences
        ]})
        if len(splits_seen) > 1:
            add_error(
                "split_leakage",
                f"identical image in multiple splits {sorted(splits_seen)}: "
                + ", ".join(f"{split}/{rel}" for split, rel in occurrences),
                occurrences[0][1],
            )
        elif layout == "split":
            add_warning("duplicate_image", "identical image appears twice in the same split",
                        occurrences[0][1])
    stats["duplicate_groups"] = duplicate_groups

    if class_names is None and nc is None and inferred_max_class >= 0:
        add_warning(
            "names_missing",
            f"class names not provided; inferred {inferred_max_class + 1} classes from labels",
        )
        nc = inferred_max_class + 1
    if class_names is not None:
        nc = len(class_names)
        for index, name in enumerate(class_names):
            if stats["class_counts"].get(index, 0) == 0:
                add_warning("class_empty", f"class {index} ('{name}') has no instances")

    stats["class_names"] = list(class_names) if class_names is not None else None
    stats["nc"] = nc
    stats["errors"] = errors
    stats["error_count"] = len(errors)
    stats["warnings"] = warnings
    stats["warning_count"] = len(warnings)
    stats["totals"] = dict(stats["totals"])
    stats["class_counts"] = {str(key): value for key, value in sorted(stats["class_counts"].items())}

    if json_out is not None:
        json_out = Path(json_out)
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return stats


def print_summary(stats: dict[str, Any]) -> None:
    print(f"layout      : {stats['layout']} ({stats['root']})")
    print(f"classes     : {stats['nc']} {stats['class_names'] or '(not provided)'}")
    print(f"{'split':<8}{'images':>8}{'boxes':>8}{'empty':>8}")
    for split, split_stats in stats["splits"].items():
        print(f"{split:<8}{split_stats['images']:>8}{split_stats['boxes']:>8}"
              f"{split_stats['empty_labels']:>8}")
    totals = stats["totals"]
    print(f"{'total':<8}{totals.get('images', 0):>8}{totals.get('boxes', 0):>8}"
          f"{totals.get('empty_labels', 0):>8}")
    print("class counts:", stats["class_counts"])
    print(f"errors      : {stats['error_count']}")
    for item in stats["errors"][:20]:
        print(f"  [E] {item['code']}: {item['message']}")
    if stats["error_count"] > 20:
        print(f"  ... {stats['error_count'] - 20} more errors (see --json)")
    print(f"warnings    : {stats['warning_count']}")
    for item in stats["warnings"][:10]:
        print(f"  [W] {item['code']}: {item['message']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, help="dataset root (split layout)")
    parser.add_argument("--splits", default="train,val", help="comma-separated split names")
    parser.add_argument("--images-dir", type=Path, help="flat layout image directory")
    parser.add_argument("--labels-dir", type=Path, help="flat layout label directory")
    parser.add_argument("--data", type=Path, help="dataset YAML with names/nc")
    parser.add_argument("--names", help="comma-separated class names")
    parser.add_argument("--nc", type=int, help="number of classes")
    parser.add_argument("--no-hash", action="store_true", help="skip duplicate/leakage hashing")
    parser.add_argument("--json", type=Path, dest="json_out", help="write full report JSON here")
    parser.add_argument("--max-errors", type=int, default=50)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    class_names, nc = _read_names(args.data, args.names, args.nc)
    stats = validate(
        root=args.root,
        splits=[item.strip() for item in args.splits.split(",") if item.strip()],
        images_dir=args.images_dir,
        labels_dir=args.labels_dir,
        class_names=class_names,
        nc=nc,
        max_errors=args.max_errors,
        hash_check=not args.no_hash,
        json_out=args.json_out,
    )
    print_summary(stats)
    return 1 if stats["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())