#!/usr/bin/env python3
"""Tests for prepare_annotation.py (synthetic fixtures only)."""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "prepare_annotation", REPO_ROOT / "algorithm/scripts/prepare_annotation.py"
)
prepare = importlib.util.module_from_spec(spec)
sys.modules["prepare_annotation"] = prepare
spec.loader.exec_module(prepare)

HEADER = [
    "file", "class", "width", "height", "sha256", "source",
    "split_group", "trigger", "batch", "scene", "source_path", "notes",
]


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _write_assignments(path: Path, mapping: dict[str, str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=("split", "group", "file"), lineterminator="\n"
        )
        writer.writeheader()
        for file_name, split in mapping.items():
            writer.writerow({"split": split, "group": file_name, "file": file_name})


def _rows() -> list[dict[str, str]]:
    return [
        {
            "file": "scratch_004.png", "class": "scratch", "width": "640",
            "height": "480", "sha256": "a" * 64, "source": "k230",
            "split_group": "scratch_004", "trigger": "false", "batch": "b1",
            "scene": "metal", "source_path": "k230/scratch_004.png",
            "notes": "low_visibility",
        },
        {
            "file": "good_scratch_006.png", "class": "good", "width": "640",
            "height": "480", "sha256": "b" * 64, "source": "k230",
            "split_group": "good_scratch_006", "trigger": "false", "batch": "b1",
            "scene": "metal", "source_path": "k230/good_scratch_006.png",
            "notes": "red_dot",
        },
        {
            "file": "crack_001.png", "class": "crack", "width": "640",
            "height": "480", "sha256": "c" * 64, "source": "k230",
            "split_group": "crack_001", "trigger": "false", "batch": "b1",
            "scene": "metal", "source_path": "k230/crack_001.png",
            "notes": "",
        },
    ]


def test_prepare_enriches_manifest_and_marks_uncertain(tmp_path):
    manifest = tmp_path / "m.csv"
    assignments = tmp_path / "assignments.csv"
    rows = _rows()
    _write_manifest(manifest, rows)
    _write_assignments(
        assignments,
        {
            "scratch_004.png": "test",
            "good_scratch_006.png": "val",
            "crack_001.png": "train",
        },
    )
    out_manifest = tmp_path / "out.csv"
    queue = tmp_path / "queue.csv"
    labelimg = tmp_path / "labelimg"
    summary = prepare.prepare(
        manifest, assignments, out_manifest, queue, labelimg,
        image_root="dataset/raw/k230_ov5647/v1/images",
        uncertain=["scratch_004.png", "good_scratch_006.png"],
    )
    assert summary["images"] == 3
    assert summary["label_status"] == {"uncertain": 2, "unlabelled": 1}
    assert summary["splits"] == {"train": 1, "val": 1, "test": 1}
    with out_manifest.open(encoding="utf-8", newline="") as handle:
        enriched = list(csv.DictReader(handle))
    by_file = {row["file"]: row for row in enriched}
    assert by_file["scratch_004.png"]["split"] == "test"
    assert by_file["scratch_004.png"]["label_status"] == "uncertain"
    assert by_file["crack_001.png"]["label_status"] == "unlabelled"


def test_queue_orders_by_class_and_prioritises_review(tmp_path):
    manifest = tmp_path / "m.csv"
    assignments = tmp_path / "assignments.csv"
    _write_manifest(manifest, _rows())
    _write_assignments(
        assignments,
        {
            "scratch_004.png": "test",
            "good_scratch_006.png": "val",
            "crack_001.png": "train",
        },
    )
    queue = tmp_path / "queue.csv"
    prepare.prepare(
        manifest, assignments, tmp_path / "out.csv", queue, tmp_path / "labelimg",
        uncertain=["scratch_004.png"],
    )
    with queue.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["order"] for row in rows] == ["1", "2", "3"]
    assert rows[0]["file"] == "scratch_004.png"  # scratch before crack/good
    assert rows[0]["priority"] == "review"
    assert rows[0]["image_path"].endswith("/scratch_004.png")
    assert rows[1]["label_status"] == "unlabelled"
    assert rows[2]["class"] == "good"


def test_labelimg_template_has_four_classes_and_no_good(tmp_path):
    prepare.write_labelimg(tmp_path / "labelimg")
    assert (tmp_path / "labelimg" / "classes.txt").read_text(encoding="utf-8").split() == [
        "scratch", "dent", "crack", "stain",
    ]
    readme = (tmp_path / "labelimg" / "README.md").read_text(encoding="utf-8")
    assert "不画空框" in readme
    assert "good" in readme  # documented as not a box class


def test_missing_assignment_is_rejected(tmp_path):
    manifest = tmp_path / "m.csv"
    assignments = tmp_path / "assignments.csv"
    _write_manifest(manifest, _rows())
    _write_assignments(assignments, {"scratch_004.png": "train"})
    with pytest.raises(prepare.PrepareError):
        prepare.enrich_rows(
            prepare.load_manifest(manifest)[1],
            prepare.load_assignments(assignments),
        )