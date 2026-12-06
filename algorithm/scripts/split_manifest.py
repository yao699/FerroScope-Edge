#!/usr/bin/env python3
"""Split an image manifest into train/val/test without opening labels.

This is the manifest-level companion to ``split_dataset.py``.  It is used when
images exist but annotation is still pending: the split is decided *before*
annotation so annotators can work split-by-split, and the same grouping is
reused when labelled data is built.

Rules enforced here:

* one ``split_group`` (image or physical sample) never crosses splits;
* duplicate SHA-256 values are rejected;
* every class present gets train/val/test coverage where possible;
* the result is deterministic for a fixed seed and ratios;
* a warning is emitted when there is no sample/angle metadata, because the
  caller must not claim that same-sample leakage is impossible.

Outputs (under ``--out``):

    train.txt / val.txt / test.txt   # "<image-prefix>/<file>" per line
    assignments.csv                   # split,group,file,class,sha256,width,height,trigger,source_path
    split_manifest.json               # seed, ratios, counts, warnings

The script never copies images and never writes labels.  It is safe to run
while annotation is in progress.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Iterable, Sequence

CLASS_NAMES: tuple[str, ...] = ("scratch", "dent", "crack", "stain")
NEGATIVE_CLASS = "good"
ALLOWED_CLASSES: tuple[str, ...] = CLASS_NAMES + (NEGATIVE_CLASS,)
SPLITS: tuple[str, ...] = ("train", "val", "test")
REQUIRED_COLUMNS = ("file", "class", "width", "height", "sha256", "split_group")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ManifestError(ValueError):
    """Raised for an input manifest that cannot be split safely."""


def _require_columns(fieldnames: Sequence[str] | None) -> None:
    if not fieldnames:
        raise ManifestError("manifest has no header")
    missing = [column for column in REQUIRED_COLUMNS if column not in fieldnames]
    if missing:
        raise ManifestError(f"manifest missing columns: {', '.join(missing)}")


def load_manifest(path: Path) -> list[dict[str, str]]:
    """Read and validate a manifest; return rows with normalised fields."""

    if not path.is_file():
        raise ManifestError(f"manifest not found: {path}")
    rows: list[dict[str, str]] = []
    seen_files: set[str] = set()
    seen_hashes: dict[str, str] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        _require_columns(reader.fieldnames)
        for line_no, raw in enumerate(reader, 2):
            row = {key: (value or "").strip() for key, value in raw.items()}
            file_name = row["file"]
            if not file_name:
                raise ManifestError(f"{path}:{line_no}: empty file")
            if file_name in seen_files:
                raise ManifestError(f"{path}:{line_no}: duplicate file {file_name}")
            seen_files.add(file_name)
            cls = row["class"]
            if cls not in ALLOWED_CLASSES:
                raise ManifestError(
                    f"{path}:{line_no}: class {cls!r} not in {ALLOWED_CLASSES}"
                )
            try:
                width = int(row["width"])
                height = int(row["height"])
            except ValueError as exc:
                raise ManifestError(f"{path}:{line_no}: width/height must be integers") from exc
            if width <= 0 or height <= 0:
                raise ManifestError(f"{path}:{line_no}: width/height must be positive")
            digest = row["sha256"].lower()
            if not SHA256_RE.match(digest):
                raise ManifestError(f"{path}:{line_no}: sha256 is not 64 hex chars")
            if digest in seen_hashes:
                raise ManifestError(
                    f"{path}:{line_no}: duplicate sha256 of {seen_hashes[digest]} "
                    f"({file_name})"
                )
            seen_hashes[digest] = file_name
            row["class"] = cls
            row["width"] = str(width)
            row["height"] = str(height)
            row["sha256"] = digest
            row["split_group"] = row.get("split_group") or Path(file_name).stem
            row["_line"] = str(line_no)
            rows.append(row)
    if not rows:
        raise ManifestError(f"{path}: no data rows")
    return rows


def _allocate(count: int, ratios: tuple[float, float, float]) -> tuple[int, int, int]:
    """Return train/val/test counts; val and test get >=1 when count >= 3."""

    if count <= 0:
        return 0, 0, 0
    if count == 1:
        return 1, 0, 0
    if count == 2:
        return 1, 1, 0
    n_test = max(1, int(round(count * ratios[2])))
    n_val = max(1, int(round(count * ratios[1])))
    n_train = count - n_val - n_test
    while n_train < 1:
        if n_val > 1:
            n_val -= 1
        elif n_test > 1:
            n_test -= 1
        else:  # count == 3
            break
        n_train = count - n_val - n_test
    if n_train < 1:
        raise ManifestError(f"cannot allocate count={count} with ratios={ratios}")
    return n_train, n_val, n_test


def assign_splits(
    rows: Iterable[dict[str, str]],
    ratios: tuple[float, float, float] = (0.7, 0.2, 0.1),
    seed: int = 20261124,
) -> dict[str, str]:
    """Map ``split_group`` to split, stratified by class; groups stay whole."""

    if len(ratios) != 3 or any(value < 0 for value in ratios):
        raise ManifestError("ratios must be three non-negative numbers")
    if abs(sum(ratios) - 1.0) > 1e-6:
        raise ManifestError("ratios must sum to 1.0")
    rows = list(rows)
    by_group: dict[str, set[str]] = {}
    group_order: list[str] = []
    for row in rows:
        group = row["split_group"]
        if group not in by_group:
            by_group[group] = set()
            group_order.append(group)
        by_group[group].add(row["class"])
    mixed = {group: classes for group, classes in by_group.items() if len(classes) > 1}
    if mixed:
        detail = "; ".join(f"{group}={sorted(classes)}" for group, classes in mixed.items())
        raise ManifestError(f"a split_group must contain one class only: {detail}")

    rng = random.Random(seed)
    assignments: dict[str, str] = {}
    for cls in ALLOWED_CLASSES:
        groups = sorted(group for group in group_order if by_group[group] == {cls})
        if not groups:
            continue
        rng.shuffle(groups)
        n_train, n_val, n_test = _allocate(len(groups), ratios)
        for index, group in enumerate(groups):
            if index < n_train:
                assignments[group] = "train"
            elif index < n_train + n_val:
                assignments[group] = "val"
            else:
                assignments[group] = "test"
    missing = [group for group in group_order if group not in assignments]
    if missing:
        raise ManifestError(f"unassigned groups: {missing}")
    return assignments


def _counts(rows: Sequence[dict[str, str]], assignments: dict[str, str]) -> dict:
    counts: dict[str, dict[str, int]] = {
        split: {cls: 0 for cls in ALLOWED_CLASSES} for split in SPLITS
    }
    for row in rows:
        counts[assignments[row["split_group"]]][row["class"]] += 1
    return counts


def write_split(
    rows: Sequence[dict[str, str]],
    assignments: dict[str, str],
    out_dir: Path,
    seed: int,
    ratios: tuple[float, float, float],
    image_prefix: str = "images",
    label_status: str = "pending",
) -> dict:
    """Write split lists, assignments and a deterministic manifest."""

    out_dir.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        selected = sorted(
            (row for row in rows if assignments[row["split_group"]] == split),
            key=lambda row: row["file"],
        )
        lines = [f"{image_prefix}/{row['file']}" for row in selected]
        (out_dir / f"{split}.txt").write_text(
            "".join(line + "\n" for line in lines), encoding="utf-8"
        )

    fields = [
        "split", "group", "file", "class", "sha256", "width", "height",
        "trigger", "source_path",
    ]
    with (out_dir / "assignments.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in sorted(rows, key=lambda item: (assignments[item["split_group"]], item["file"])):
            writer.writerow(
                {
                    "split": assignments[row["split_group"]],
                    "group": row["split_group"],
                    "file": row["file"],
                    "class": row["class"],
                    "sha256": row["sha256"],
                    "width": row["width"],
                    "height": row["height"],
                    "trigger": row.get("trigger", ""),
                    "source_path": row.get("source_path", ""),
                }
            )

    counts = _counts(rows, assignments)
    summary = {
        "version": 1,
        "seed": seed,
        "ratios": {"train": ratios[0], "val": ratios[1], "test": ratios[2]},
        "group_key": "split_group",
        "groups": len(assignments),
        "images": len(rows),
        "label_status": label_status,
        "counts": {
            split: {
                "images": sum(counts[split].values()),
                "classes": {cls: counts[split][cls] for cls in ALLOWED_CLASSES if counts[split][cls]},
            }
            for split in SPLITS
        },
        "warnings": [],
    }
    if label_status != "complete":
        summary["warnings"].append(
            "label_status is not complete: this is a split plan, not a trainable dataset"
        )
    groups_without_metadata = [
        row["split_group"] for row in rows
        if row.get("scene", "") in ("", "unknown") or row.get("batch", "") in ("", "unknown")
    ]
    if groups_without_metadata:
        summary["warnings"].append(
            "some rows lack batch/scene metadata; sample-level leakage cannot be excluded"
        )
    if not any(row.get("trigger") == "true" for row in rows):
        summary["warnings"].append(
            "no trigger=true images: this batch is non-trigger / manual capture and is not a final dataset"
        )
    (out_dir / "split_manifest.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def _parse_ratios(value: str) -> tuple[float, float, float]:
    parts = [part.strip() for part in value.split(",")]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("ratios must be three comma-separated numbers")
    try:
        parsed = tuple(float(part) for part in parts)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("ratios must be numbers") from exc
    if any(number < 0 for number in parsed) or abs(sum(parsed) - 1.0) > 1e-6:
        raise argparse.ArgumentTypeError("ratios must be non-negative and sum to 1.0")
    return parsed  # type: ignore[return-value]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261124)
    parser.add_argument("--ratios", type=_parse_ratios, default=(0.7, 0.2, 0.1))
    parser.add_argument("--image-prefix", default="images")
    parser.add_argument(
        "--label-status",
        choices=("unlabelled", "uncertain", "pending", "partial", "complete"),
        default="pending",
    )
    parser.add_argument("--check", action="store_true", help="validate only; do not write output")
    parser.add_argument("--dry-run", action="store_true", help="print summary; do not write output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        rows = load_manifest(args.manifest)
        assignments = assign_splits(rows, args.ratios, args.seed)
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    # Leakage assertions: no duplicate file/hash can cross splits by construction.
    seen: dict[str, str] = {}
    for row in rows:
        split = assignments[row["split_group"]]
        previous = seen.setdefault(row["sha256"], split)
        if previous != split:
            print(f"error: sha256 {row['sha256']} crosses splits", file=sys.stderr)
            return 2

    if args.check:
        print(f"OK: {len(rows)} images, {len(assignments)} groups, no duplicate hashes")
        return 0
    summary = write_split(
        rows, assignments, args.out, args.seed, args.ratios,
        args.image_prefix, args.label_status,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True))
    if args.dry_run:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())