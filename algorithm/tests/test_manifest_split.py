#!/usr/bin/env python3
"""Tests for annotate_yolo.py and split_manifest.py (synthetic fixtures only).

Run: ``algorithm/.venv/Scripts/python.exe -m pytest algorithm/tests -q``
The real 20-image batch is never read or modified here.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


annotate = _load("annotate_yolo", "algorithm/scripts/annotate_yolo.py")
split = _load("split_manifest", "algorithm/scripts/split_manifest.py")

HEADER = [
    "file", "class", "width", "height", "sha256", "source",
    "split_group", "trigger", "batch", "scene", "source_path",
]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _row(name: str, cls: str = "scratch", group: str | None = None) -> dict[str, str]:
    return {
        "file": name,
        "class": cls,
        "width": "640",
        "height": "480",
        "sha256": _sha(name),
        "source": "k230_ov5647_canmv",
        "split_group": group or name,
        "trigger": "false",
        "batch": "b1",
        "scene": "metal_surface",
        "source_path": f"k230/datasets/raw/{cls}/{name}",
    }


# ---------------------------------------------------------------- annotation


def test_xyxy_roundtrip_and_one_pixel_box():
    cx, cy, w, h = annotate.xyxy_to_yolo(100, 50, 300, 250, 640, 480)
    label = annotate.Label(0, cx, cy, w, h)
    x1, y1, x2, y2 = annotate.yolo_to_xyxy(label, 640, 480)
    assert (x1, y1, x2, y2) == (100, 50, 300, 250)
    tiny = annotate.xyxy_to_yolo(10, 10, 11, 11, 640, 480)
    assert tiny[2] > 0


def test_xyxy_rejects_degenerate_and_out_of_bounds():
    with pytest.raises(ValueError):
        annotate.xyxy_to_yolo(10, 10, 10, 20, 640, 480)
    with pytest.raises(ValueError):
        annotate.xyxy_to_yolo(700, 10, 720, 30, 640, 480)
    with pytest.raises(ValueError):
        annotate.xyxy_to_yolo(641, 10, 660, 30, 640, 480)


def test_parse_label_line_validates_class_and_geometry():
    label = annotate.parse_label_line("2 0.5 0.5 0.25 0.5", class_count=4, width=640, height=480)
    assert label.class_id == 2
    for bad in ("9 0.5 0.5 0.2 0.2", "0 0 0.5 0.2 0.2", "0 0.5 0.5 0 0.2"):
        with pytest.raises(ValueError):
            annotate.parse_label_line(bad, class_count=4, width=640, height=480)


def test_save_load_empty_label_and_label_path(tmp_path):
    image = tmp_path / "images" / "good_001.png"
    image.parent.mkdir()
    image.write_bytes(b"not-used")
    label_path = annotate.label_path_for(image.parent, tmp_path / "labels", image)
    assert label_path == tmp_path / "labels" / "good_001.txt"
    annotate.save_labels(label_path, [], 640, 480)
    assert label_path.read_text(encoding="utf-8") == ""
    assert annotate.load_labels(label_path, class_count=4, width=640, height=480) == []


def test_summary_reports_pending_scratch_and_empty_good(tmp_path):
    images = tmp_path / "images"
    labels = tmp_path / "labels"
    images.mkdir()
    labels.mkdir()
    Image.new("RGB", (64, 48), (10, 10, 10)).save(images / "scratch_001.png")
    Image.new("RGB", (64, 48), (10, 10, 10)).save(images / "good_001.png")
    (labels / "good_001.txt").write_text("", encoding="utf-8")
    result = annotate.summary(images, labels)
    assert result["images"] == 2
    assert result["labeled"] == 1
    assert result["unlabeled"] == 1
    assert result["empty_labels"] == 1
    assert result["invalid"] == []


# ------------------------------------------------------------ manifest split


def test_manifest_rejects_duplicate_sha_and_bad_class(tmp_path):
    path = tmp_path / "m.csv"
    first = _row("a.png")
    duplicate = dict(first, file="b.png")
    _write_manifest(path, [first, duplicate])
    with pytest.raises(split.ManifestError):
        split.load_manifest(path)

    bad = _row("c.png")
    bad["class"] = "rust"
    _write_manifest(path, [bad])
    with pytest.raises(split.ManifestError):
        split.load_manifest(path)


def test_groups_stay_whole_and_splits_are_nonempty(tmp_path):
    rows = [_row(f"scratch_{i:03d}.png", "scratch", f"g{i}") for i in range(1, 8)]
    rows += [_row(f"good_{i:03d}.png", "good", f"h{i}") for i in range(1, 4)]
    path = tmp_path / "m.csv"
    _write_manifest(path, rows)
    loaded = split.load_manifest(path)
    assignments = split.assign_splits(loaded)
    for row in loaded:
        assert assignments[row["split_group"]]
    assert set(assignments.values()) == {"train", "val", "test"}
    # One group per file here: no group can appear in two splits.
    assert len(set(assignments.values())) == 3


def test_mixed_class_group_is_rejected(tmp_path):
    path = tmp_path / "m.csv"
    _write_manifest(path, [_row("a.png", "scratch", "same"), _row("b.png", "good", "same")])
    loaded = split.load_manifest(path)
    with pytest.raises(split.ManifestError):
        split.assign_splits(loaded)


def test_write_split_outputs_and_warns_pending(tmp_path):
    rows = [_row(f"s{i}.png", "scratch", f"g{i}") for i in range(10)]
    rows += [_row(f"g{i}.png", "good", f"h{i}") for i in range(10)]
    path = tmp_path / "m.csv"
    _write_manifest(path, rows)
    loaded = split.load_manifest(path)
    assignments = split.assign_splits(loaded)
    summary = split.write_split(
        loaded, assignments, tmp_path / "out", 20261124, (0.7, 0.2, 0.1),
        label_status="pending",
    )
    assert summary["images"] == 20
    assert summary["groups"] == 20
    assert any("not complete" in item for item in summary["warnings"])
    for split_name in ("train", "val", "test"):
        assert (tmp_path / "out" / f"{split_name}.txt").is_file()
    lines = {
        split_name: (tmp_path / "out" / f"{split_name}.txt").read_text(encoding="utf-8").splitlines()
        for split_name in ("train", "val", "test")
    }
    assert sum(len(value) for value in lines.values()) == 20
    assert all(line.startswith("images/") for value in lines.values() for line in value)
    rows_out = list(csv.DictReader((tmp_path / "out" / "assignments.csv").open(encoding="utf-8")))
    assert len(rows_out) == 20
    assert {row["split"] for row in rows_out} == {"train", "val", "test"}
    manifest = json.loads((tmp_path / "out" / "split_manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 20261124
    assert sum(value["images"] for value in manifest["counts"].values()) == 20


def test_split_is_deterministic_for_seed(tmp_path):
    rows = [_row(f"a{i}.png", "scratch", f"g{i}") for i in range(10)]
    path = tmp_path / "m.csv"
    _write_manifest(path, rows)
    loaded = split.load_manifest(path)
    first = split.assign_splits(loaded, seed=7)
    second = split.assign_splits(loaded, seed=7)
    assert first == second
    assert first != split.assign_splits(loaded, seed=8)


def test_cli_check_accepts_valid_manifest(tmp_path, capsys):
    rows = [_row(f"a{i}.png", "good", f"g{i}") for i in range(4)]
    path = tmp_path / "m.csv"
    _write_manifest(path, rows)
    code = split.main(["--manifest", str(path), "--out", str(tmp_path / "out"), "--check"])
    assert code == 0
    assert "OK:" in capsys.readouterr().out


def test_cli_rejects_bad_manifest(tmp_path):
    path = tmp_path / "m.csv"
    path.write_text("file,class\nbad,scratch\n", encoding="utf-8")
    assert split.main(["--manifest", str(path), "--out", str(tmp_path / "out")]) == 2