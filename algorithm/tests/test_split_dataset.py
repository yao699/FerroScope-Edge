#!/usr/bin/env python3
"""Tests for algorithm/scripts/split_dataset.py (synthetic fixtures only).

Run: ``algorithm/.venv/Scripts/python.exe -m pytest algorithm/tests -q``
No board images are used or required here.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "algorithm" / "scripts" / "split_dataset.py"
VALIDATE_SCRIPT = REPO_ROOT / "algorithm" / "scripts" / "validate_dataset.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


split_mod = _load("split_dataset", SCRIPT)
validate_mod = _load("validate_dataset", VALIDATE_SCRIPT)

MANIFEST_HEADER = [
    "file", "batch", "scene", "trigger", "trigger_id", "captured_at",
    "width", "height", "exposure_us", "gain_db", "source", "license", "url",
    "annotator", "reviewed",
]


def _write_image(path: Path, color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 64), color).save(path, format="JPEG", quality=90)


def _write_label(path: Path, content: str = "0 0.5 0.5 0.25 0.25\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_manifest(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in MANIFEST_HEADER})


def _make_source(
    root: Path,
    batches: int = 3,
    per_batch: int = 3,
    trigger: str = "true",
) -> tuple[Path, Path, Path]:
    images = root / "images"
    labels = root / "labels"
    rows: list[dict[str, str]] = []
    for batch_index in range(1, batches + 1):
        for item_index in range(1, per_batch + 1):
            name = f"b{batch_index}_{item_index}.jpg"
            _write_image(images / name, (batch_index * 30, item_index * 20, 60))
            class_id = (batch_index + item_index) % 4
            _write_label(
                labels / name.replace(".jpg", ".txt"),
                f"{class_id} 0.5 0.5 0.25 0.25\n",
            )
            rows.append({
                "file": name,
                "batch": f"batch{batch_index}",
                "scene": f"scene{batch_index}",
                "trigger": trigger,
                "trigger_id": f"t{batch_index}{item_index}",
                "captured_at": "2026-11-27T10:00:00+08:00",
                "width": "64",
                "height": "64",
                "exposure_us": "8000",
                "gain_db": "0",
                "source": "k230_ov5647",
                "license": "project-owned",
                "url": "",
                "annotator": "fixture",
                "reviewed": "false",
            })
    manifest = root / "manifest.csv"
    _write_manifest(manifest, rows)
    return images, labels, manifest


def _build(root: Path, out: Path, **overrides):
    kwargs = dict(
        images_dir=root / "images",
        labels_dir=root / "labels",
        out=out,
        manifest_path=root / "manifest.csv",
        seed=20261124,
        copy_mode="copy",
    )
    kwargs.update(overrides)
    return split_mod.build_dataset(**kwargs)


def test_build_creates_valid_split_and_assignment(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    out = tmp_path / "dataset"

    result = _build(source, out, ratios=(0.6, 0.2, 0.2))

    assert result["stats"]["error_count"] == 0
    assert result["frozen"] is False
    assert out.joinpath("dataset.yaml").is_file()
    assert out.joinpath("splits", "assignments.csv").is_file()
    assert out.joinpath("DATA_CARD.md").read_text(encoding="utf-8").startswith(
        "# 数据集数据卡（T07）"
    )
    card = out.joinpath("DATA_CARD.md").read_text(encoding="utf-8")
    assert "DRAFT — NOT FOR TRAINING" in card

    for split in split_mod.SPLITS:
        assert list(out.joinpath("images", split).rglob("*.jpg")), split
        assert list(out.joinpath("labels", split).rglob("*.txt")), split

    # A batch group must never span two splits.
    with out.joinpath("splits", "assignments.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    by_group: dict[str, set[str]] = {}
    for row in rows:
        by_group.setdefault(row["group"], set()).add(row["split"])
    assert all(len(splits) == 1 for splits in by_group.values()), by_group
    assert len(rows) == 9

    # All copied images still validate against the generated yaml.
    stats = validate_mod.validate(
        root=out, splits=split_mod.SPLITS,
        class_names=list(split_mod.CLASS_NAMES), hash_check=True,
    )
    assert stats["error_count"] == 0


def test_freeze_requires_trigger_and_qc(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    out = tmp_path / "dataset"

    with pytest.raises(split_mod.BuildError, match="qc-pass"):
        _build(source, out, freeze=True)
    with pytest.raises(split_mod.BuildError, match="require-trigger"):
        _build(source, out, freeze=True, qc_pass=True)

    result = _build(
        source, out, freeze=True, qc_pass=True, require_trigger=True,
        qc_note="10% double annotation, error 2.1%",
    )
    assert result["frozen"] is True
    card = out.joinpath("DATA_CARD.md").read_text(encoding="utf-8")
    assert "**FROZEN**" in card
    assert "trigger=true" in card
    build = json.loads(out.joinpath("manifests", "build.json").read_text(encoding="utf-8"))
    assert build["frozen"] is True


def test_non_trigger_is_rejected_when_required(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source, trigger="false")
    with pytest.raises(split_mod.BuildError, match="trigger_required"):
        _build(source, tmp_path / "dataset", require_trigger=True)


def test_freeze_refuses_missing_class_instances(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source, batches=3, per_batch=1)
    for label in (source / "labels").glob("*.txt"):
        label.write_text("0 0.5 0.5 0.25 0.25\n", encoding="utf-8")
    with pytest.raises(split_mod.BuildError, match="classes without instances"):
        _build(source, tmp_path / "dataset", freeze=True, qc_pass=True, require_trigger=True)


def test_duplicate_sha_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    duplicate = source / "images" / "duplicate.jpg"
    duplicate.write_bytes((source / "images" / "b1_1.jpg").read_bytes())
    _write_label(source / "labels" / "duplicate.txt")
    rows = list(csv.DictReader(source.joinpath("manifest.csv").open(encoding="utf-8")))
    extra = dict(rows[0], file="duplicate.jpg")
    _write_manifest(source / "manifest.csv", rows + [extra])
    with pytest.raises(split_mod.BuildError, match="duplicate images"):
        _build(source, tmp_path / "dataset")


def test_missing_manifest_row_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    rows = list(csv.DictReader(source.joinpath("manifest.csv").open(encoding="utf-8")))
    _write_manifest(source / "manifest.csv", rows[1:])
    with pytest.raises(split_mod.BuildError, match="metadata_missing"):
        _build(source, tmp_path / "dataset")


def test_public_source_needs_license_and_url(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source, batches=1, per_batch=1)
    rows = list(csv.DictReader(source.joinpath("manifest.csv").open(encoding="utf-8")))
    rows[0]["source"] = "neu-det"
    rows[0]["license"] = ""
    _write_manifest(source / "manifest.csv", rows)
    with pytest.raises(split_mod.BuildError, match="license_missing"):
        _build(source, tmp_path / "dataset", allow_missing_metadata=False)


def test_label_orphan_is_caught_by_final_validation(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source, batches=1, per_batch=1)
    _write_label(source / "labels" / "orphan.txt")
    with pytest.raises(split_mod.BuildError, match="validation failed"):
        _build(source, tmp_path / "dataset")


def test_overwrite_preserves_manifests(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    out = tmp_path / "dataset"
    _build(source, out)
    marker = out / "manifests" / "sources.md"
    marker.write_text("# sources\n", encoding="utf-8")

    with pytest.raises(split_mod.BuildError, match="--overwrite"):
        _build(source, out)
    _build(source, out, overwrite=True)
    assert marker.is_file()


def test_build_is_deterministic(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source, batches=5, per_batch=2)
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    _build(source, out_a)
    _build(source, out_b)
    for name in ("assignments.csv", "train.txt", "val.txt", "test.txt"):
        assert out_a.joinpath("splits", name).read_bytes() == out_b.joinpath("splits", name).read_bytes()
    assert out_a.joinpath("dataset.yaml").read_bytes() == out_b.joinpath("dataset.yaml").read_bytes()


def test_output_may_be_above_source_but_not_inside(tmp_path: Path) -> None:
    source = tmp_path / "raw" / "batch"
    _make_source(source)

    result = _build(source, tmp_path)
    assert result["stats"]["error_count"] == 0
    assert (tmp_path / "images" / "train").is_dir()

    with pytest.raises(split_mod.BuildError, match="inside"):
        _build(source, source / "images" / "out")


def test_cli_frozen_exit_zero(tmp_path: Path) -> None:
    source = tmp_path / "source"
    _make_source(source)
    out = tmp_path / "dataset"
    code = split_mod.main([
        "--images", str(source / "images"),
        "--labels", str(source / "labels"),
        "--manifest", str(source / "manifest.csv"),
        "--out", str(out),
        "--require-trigger", "--freeze", "--qc-pass",
        "--qc-note", "fixture QC",
        "--copy-mode", "copy",
    ])
    assert code == 0
    assert out.joinpath("DATA_CARD.md").is_file()