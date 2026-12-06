#!/usr/bin/env python3
"""Standalone YOLO label QA for the K230 defect dataset.

This tool is **read-only**: it never creates, edits or deletes a label, image or
manifest.  It answers one question: "can these labels be trusted as the input
of a training run?" and exits non-zero when they cannot.

Checks
------
* every image has a same-stem ``.txt`` label and every label has an image;
* class ids are integers in ``0..len(class_names)-1``;
* boxes are finite, normalised (``cx,cy in [0,1]``, ``w,h in (0,1]``) and do
  not extend outside the image;
* empty label files are reported (and rejected by default; use ``--good-list``
  to explicitly allow confirmed ``good`` negatives);
* exact duplicate boxes and whole-image boxes are errors;
* boxes smaller than 4 px on a side are warnings (the annotation guide asks
  for at least 4 px);
* the actual image can be decoded and its dimensions are reported; optional
  ``--expect-size 640x480`` enforces the batch resolution.

Output is JSON (default stdout) and/or Markdown files.  Exit codes:
``0`` no errors, ``1`` validation errors, ``2`` bad input/paths.

Usage::

    algorithm\\.venv\\Scripts\\python.exe algorithm/scripts/validate_labels.py \
      --images dataset/raw/k230_ov5647/v1_20261130/images \
      --labels dataset/raw/k230_ov5647/v1_20261130/labels \
      --expect-size 640x480 --json report.json --markdown report.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image

from annotate_yolo import CLASS_NAMES, IMAGE_EXTS, parse_label_line

DEFAULT_NAMES: tuple[str, ...] = CLASS_NAMES
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str
    detail: str
    image: str | None = None
    label: str | None = None
    line: int | None = None

    def to_dict(self) -> dict:
        return {key: value for key, value in asdict(self).items() if value is not None}


@dataclass
class Stats:
    images: int = 0
    label_files: int = 0
    labels_present: int = 0
    empty_labels: int = 0
    boxes: int = 0
    errors: int = 0
    warnings: int = 0
    boxes_by_class: dict[str, int] | None = None

    def __post_init__(self) -> None:
        if self.boxes_by_class is None:
            self.boxes_by_class = {}

    def add_box(self, name: str) -> None:
        assert self.boxes_by_class is not None
        self.boxes_by_class[name] = self.boxes_by_class.get(name, 0) + 1


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _iter_images(images_dir: Path, recursive: bool) -> list[Path]:
    globber = images_dir.rglob if recursive else images_dir.glob
    return sorted(
        path for path in globber("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )


def _iter_labels(labels_dir: Path, recursive: bool) -> list[Path]:
    globber = labels_dir.rglob if recursive else labels_dir.glob
    return sorted(
        path for path in globber("*.txt")
        if path.is_file() and path.name.lower() != "classes.txt"
    )


def _label_path(images_dir: Path, labels_dir: Path, image: Path) -> Path:
    return (labels_dir / image.relative_to(images_dir)).with_suffix(".txt")


def _image_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as handle:
        handle.load()
        width, height = handle.size
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid image dimensions: {width}x{height}")
    return width, height


def _load_good_set(path: Path | None) -> set[str]:
    if path is None:
        return set()
    names: set[str] = set()
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        names.add(Path(line).as_posix().lstrip("./"))
        names.add(Path(line).name)
    return names


def _is_good(relative: str, image: Path, good_set: set[str]) -> bool:
    return relative in good_set or image.name in good_set


def _classify_error(message: str) -> str:
    text = message.lower()
    if "expected 5" in text or "fields" in text:
        return "label_format"
    if "non-numeric" in text:
        return "label_number"
    if "class_id" in text:
        return "label_class"
    if "not finite" in text:
        return "label_nonfinite"
    if "outside [0, 1]" in text or "outside (0, 1]" in text:
        return "label_range"
    if "smaller than one pixel" in text:
        return "label_size"
    if "extends outside" in text:
        return "label_bounds"
    return "label_invalid"


def _add_issue(issues: list[Issue], stats: Stats, issue: Issue) -> None:
    issues.append(issue)
    if issue.severity == "error":
        stats.errors += 1
    else:
        stats.warnings += 1


def validate_labels(
    images_dir: Path,
    labels_dir: Path,
    class_names: Sequence[str] = DEFAULT_NAMES,
    empty_policy: str = "error",
    good_list: Path | None = None,
    expect_size: tuple[int, int] | None = None,
    recursive: bool = True,
) -> dict:
    """Validate a flat or mirrored image/label directory pair.

    ``empty_policy`` controls empty label files that are *not* explicitly listed
    in ``good_list``: ``error`` (default), ``warn`` or ``allow``.  A file listed
    in ``good_list`` is treated as a confirmed negative and only warned about.
    """

    if empty_policy not in {"error", "warn", "allow"}:
        raise ValueError("empty_policy must be 'error', 'warn' or 'allow'")
    if not class_names:
        raise ValueError("class_names must not be empty")

    good_set = _load_good_set(good_list)
    images = _iter_images(images_dir, recursive)
    labels = _iter_labels(labels_dir, recursive)
    expected = {_relative(_label_path(images_dir, labels_dir, image), labels_dir) for image in images}
    issues: list[Issue] = []
    stats = Stats(boxes_by_class={name: 0 for name in class_names})

    # Orphan labels: a typo in the stem silently loses an annotation otherwise.
    for label in labels:
        relative = _relative(label, labels_dir)
        if relative not in expected:
            _add_issue(
                issues,
                stats,
                Issue(
                    code="label_orphan",
                    severity="error",
                    detail="label has no matching image",
                    label=relative,
                ),
            )

    for image in images:
        stats.images += 1
        relative_image = _relative(image, images_dir)
        label = _label_path(images_dir, labels_dir, image)
        relative_label = _relative(label, labels_dir)

        try:
            width, height = _image_size(image)
        except Exception as exc:  # noqa: BLE001 - report the exact decoder error
            _add_issue(
                issues,
                stats,
                Issue(
                    code="image_unreadable",
                    severity="error",
                    detail=str(exc),
                    image=relative_image,
                ),
            )
            continue

        if expect_size is not None and (width, height) != expect_size:
            _add_issue(
                issues,
                stats,
                Issue(
                    code="image_size",
                    severity="error",
                    detail=f"expected {expect_size[0]}x{expect_size[1]}, got {width}x{height}",
                    image=relative_image,
                ),
            )

        if not label.exists():
            _add_issue(
                issues,
                stats,
                Issue(
                    code="label_missing",
                    severity="error",
                    detail="no same-stem .txt label; image is unlabelled",
                    image=relative_image,
                    label=relative_label,
                ),
            )
            continue

        stats.label_files += 1
        stats.labels_present += 1
        try:
            lines = label.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            _add_issue(
                issues,
                stats,
                Issue(
                    code="label_unreadable",
                    severity="error",
                    detail=str(exc),
                    image=relative_image,
                    label=relative_label,
                ),
            )
            continue

        meaningful = [
            (line_no, raw.strip())
            for line_no, raw in enumerate(lines, 1)
            if raw.strip() and not raw.strip().startswith("#")
        ]
        if not meaningful:
            stats.empty_labels += 1
            if _is_good(relative_image, image, good_set):
                _add_issue(
                    issues,
                    stats,
                    Issue(
                        code="empty_good_label",
                        severity="warning",
                        detail="empty label accepted as confirmed good negative",
                        image=relative_image,
                        label=relative_label,
                    ),
                )
            else:
                severity = {"error": "error", "warn": "warning", "allow": "warning"}[empty_policy]
                if empty_policy != "allow":
                    _add_issue(
                        issues,
                        stats,
                        Issue(
                            code="empty_label",
                            severity=severity,
                            detail=(
                                "empty label is not an explicit confirmed negative; "
                                "unlabelled images must have no .txt"
                            ),
                            image=relative_image,
                            label=relative_label,
                        ),
                    )
            continue

        seen: set[tuple[int, float, float, float, float]] = set()
        for line_no, line in meaningful:
            try:
                box = parse_label_line(line, len(class_names), width, height)
            except ValueError as exc:
                code = _classify_error(str(exc))
                _add_issue(
                    issues,
                    stats,
                    Issue(
                        code=code,
                        severity="error",
                        detail=str(exc),
                        image=relative_image,
                        label=relative_label,
                        line=line_no,
                    ),
                )
                continue

            key = (box.class_id, round(box.cx, 6), round(box.cy, 6), round(box.w, 6), round(box.h, 6))
            if key in seen:
                _add_issue(
                    issues,
                    stats,
                    Issue(
                        code="duplicate_box",
                        severity="error",
                        detail="exact duplicate box in the same label file",
                        image=relative_image,
                        label=relative_label,
                        line=line_no,
                    ),
                )
            else:
                seen.add(key)

            if box.w * width < 4.0 or box.h * height < 4.0:
                _add_issue(
                    issues,
                    stats,
                    Issue(
                        code="tiny_box",
                        severity="warning",
                        detail="box is smaller than the 4 px minimum side",
                        image=relative_image,
                        label=relative_label,
                        line=line_no,
                    ),
                )
            if (
                box.w * box.h >= 0.98
                and abs(box.cx - 0.5) <= 0.03
                and abs(box.cy - 0.5) <= 0.03
            ):
                _add_issue(
                    issues,
                    stats,
                    Issue(
                        code="whole_image_box",
                        severity="error",
                        detail="near-full-image box is not an acceptable annotation",
                        image=relative_image,
                        label=relative_label,
                        line=line_no,
                    ),
                )

            stats.boxes += 1
            stats.add_box(class_names[box.class_id])

    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "validate_labels",
        "images_dir": str(images_dir),
        "labels_dir": str(labels_dir),
        "class_names": list(class_names),
        "empty_policy": empty_policy,
        "good_list": str(good_list) if good_list else None,
        "expect_size": list(expect_size) if expect_size else None,
        "stats": {
            "images": stats.images,
            "label_files": stats.label_files,
            "labels_present": stats.labels_present,
            "empty_labels": stats.empty_labels,
            "boxes": stats.boxes,
            "errors": stats.errors,
            "warnings": stats.warnings,
            "boxes_by_class": stats.boxes_by_class,
        },
        "ok": stats.errors == 0,
        "issues": [issue.to_dict() for issue in issues],
    }


def _markdown(report: dict) -> str:
    stats = report["stats"]
    lines = [
        "# YOLO label QA report",
        "",
        f"- Verdict: **{'PASS' if report['ok'] else 'FAIL'}**",
        f"- Images dir: `{report['images_dir']}`",
        f"- Labels dir: `{report['labels_dir']}`",
        f"- Classes: {', '.join(f'{i}={name}' for i, name in enumerate(report['class_names']))}",
        f"- Empty policy: `{report['empty_policy']}`",
        f"- Expected size: {report['expect_size'] or 'not enforced'}",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        f"| Images | {stats['images']} |",
        f"| Label files | {stats['label_files']} |",
        f"| Labels present | {stats['labels_present']} |",
        f"| Empty labels | {stats['empty_labels']} |",
        f"| Boxes | {stats['boxes']} |",
        f"| Errors | {stats['errors']} |",
        f"| Warnings | {stats['warnings']} |",
    ]
    for name, count in stats["boxes_by_class"].items():
        lines.append(f"| boxes: {name} | {count} |")
    lines.extend(["", "## Issues", ""])
    if not report["issues"]:
        lines.append("No issues.")
    else:
        lines.extend(["| severity | code | image | label | line | detail |", "| --- | --- | --- | --- | ---: | --- |"])
        for issue in report["issues"]:
            detail = str(issue["detail"]).replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| {issue['severity']} | {issue['code']} | {issue.get('image', '')} | "
                f"{issue.get('label', '')} | {issue.get('line', '')} | {detail} |"
            )
    lines.extend([
        "",
        "---",
        "Generated by `algorithm/scripts/validate_labels.py`; this report does **not** modify labels.",
        "",
    ])
    return "\n".join(lines)


def _parse_size(value: str) -> tuple[int, int]:
    match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", value)
    if not match:
        raise argparse.ArgumentTypeError("expected WIDTHxHEIGHT, e.g. 640x480")
    width, height = int(match.group(1)), int(match.group(2))
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("width and height must be positive")
    return width, height


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, required=True, help="image directory")
    parser.add_argument("--labels", type=Path, required=True, help="label directory")
    parser.add_argument("--names", default=",".join(DEFAULT_NAMES), help="comma-separated class names")
    parser.add_argument(
        "--empty-policy",
        choices=("error", "warn", "allow"),
        default="error",
        help="how to treat empty labels not listed in --good-list (default: error)",
    )
    parser.add_argument("--good-list", type=Path, default=None, help="file of confirmed good image names")
    parser.add_argument("--expect-size", type=_parse_size, default=None, help="enforce image size, e.g. 640x480")
    parser.add_argument("--no-recursive", action="store_true", help="only inspect the top level")
    parser.add_argument("--json", type=Path, default=None, help="write JSON report to this path")
    parser.add_argument("--markdown", type=Path, default=None, help="write Markdown report to this path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    class_names = tuple(item.strip() for item in args.names.split(",") if item.strip())
    if not class_names:
        print("error: --names must contain at least one class", file=sys.stderr)
        return 2
    if not args.images.is_dir():
        print(f"error: image directory not found: {args.images}", file=sys.stderr)
        return 2
    if not args.labels.is_dir():
        print(f"error: label directory not found: {args.labels}", file=sys.stderr)
        return 2
    if args.good_list is not None and not args.good_list.is_file():
        print(f"error: good list not found: {args.good_list}", file=sys.stderr)
        return 2

    report = validate_labels(
        args.images,
        args.labels,
        class_names=class_names,
        empty_policy=args.empty_policy,
        good_list=args.good_list,
        expect_size=args.expect_size,
        recursive=not args.no_recursive,
    )
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.markdown is not None:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(_markdown(report), encoding="utf-8")
    if args.json is None and args.markdown is None:
        print(json.dumps(report, indent=2, ensure_ascii=False))

    stats = report["stats"]
    print(
        f"validate_labels: images={stats['images']} labels={stats['labels_present']} "
        f"boxes={stats['boxes']} errors={stats['errors']} warnings={stats['warnings']} "
        f"-> {'PASS' if report['ok'] else 'FAIL'}",
        file=sys.stderr,
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())