"""Unit tests for the read-only YOLO label QA tool (T49).

Run::

    algorithm\\.venv\\Scripts\\python.exe -m pytest algorithm/tests/test_validate_labels.py -q
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_labels import main, validate_labels  # noqa: E402


def _write_image(path: Path, width: int = 100, height: int = 80) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), (120, 120, 120)).save(path)


def _write_label(path: Path, lines: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(lines, encoding="utf-8")


def _fixture(tmp_path: Path, image: str = "a.png") -> tuple[Path, Path]:
    images = tmp_path / "images"
    labels = tmp_path / "labels"
    _write_image(images / image)
    labels.mkdir(parents=True, exist_ok=True)
    return images, labels


def _codes(report: dict) -> set[str]:
    return {issue["code"] for issue in report["issues"]}


def test_valid_dataset_passes(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.2 0.2\n")
    report = validate_labels(images, labels)
    assert report["ok"] is True
    assert report["stats"]["boxes"] == 1
    assert report["stats"]["errors"] == 0


def test_missing_label_is_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    report = validate_labels(images, labels)
    assert report["ok"] is False
    assert "label_missing" in _codes(report)


def test_orphan_label_is_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.2 0.2\n")
    _write_label(labels / "gone.txt", "0 0.5 0.5 0.2 0.2\n")
    report = validate_labels(images, labels)
    assert "label_orphan" in _codes(report)
    assert report["ok"] is False


def test_class_out_of_range_is_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "4 0.5 0.5 0.2 0.2\n")
    report = validate_labels(images, labels)
    assert "label_class" in _codes(report)
    assert report["stats"]["boxes"] == 0


def test_coordinate_out_of_bounds_is_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.99 0.5 0.2 0.2\n")
    report = validate_labels(images, labels)
    assert "label_bounds" in _codes(report)
    assert report["ok"] is False


def test_empty_label_is_rejected_by_default(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "")
    report = validate_labels(images, labels)
    assert "empty_label" in _codes(report)
    assert report["stats"]["empty_labels"] == 1
    assert report["ok"] is False


def test_empty_label_is_allowed_only_for_explicit_good(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path, "good_001.png")
    _write_label(labels / "good_001.txt", "\n")
    good_list = tmp_path / "good.txt"
    good_list.write_text("good_001.png\n", encoding="utf-8")
    report = validate_labels(images, labels, good_list=good_list)
    assert "empty_good_label" in _codes(report)
    assert report["ok"] is True
    assert report["stats"]["warnings"] == 1


def test_duplicate_box_is_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.2 0.2\n0 0.5 0.5 0.2 0.2\n")
    report = validate_labels(images, labels)
    assert "duplicate_box" in _codes(report)
    assert report["ok"] is False


def test_whole_image_box_is_rejected(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 1.0 1.0\n")
    report = validate_labels(images, labels)
    assert "whole_image_box" in _codes(report)
    assert report["ok"] is False


def test_tiny_box_is_a_warning_not_an_error(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.02 0.02\n")
    report = validate_labels(images, labels)
    assert "tiny_box" in _codes(report)
    assert report["stats"]["warnings"] == 1
    assert report["ok"] is True


def test_expected_image_size_is_enforced(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.2 0.2\n")
    report = validate_labels(images, labels, expect_size=(64, 48))
    assert "image_size" in _codes(report)
    assert report["ok"] is False


def test_json_and_markdown_reports_are_written(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    _write_label(labels / "a.txt", "0 0.5 0.5 0.2 0.2\n")
    json_path = tmp_path / "report.json"
    md_path = tmp_path / "report.md"
    assert main(["--images", str(images), "--labels", str(labels), "--json", str(json_path), "--markdown", str(md_path)]) == 0
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["ok"] is True and payload["stats"]["boxes"] == 1
    assert "Verdict: **PASS**" in md_path.read_text(encoding="utf-8")


def test_validation_does_not_modify_labels(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    label_path = labels / "a.txt"
    _write_label(label_path, "0 0.5 0.5 0.2 0.2\n")
    before = hashlib.sha256(label_path.read_bytes()).hexdigest()
    validate_labels(images, labels)
    after = hashlib.sha256(label_path.read_bytes()).hexdigest()
    assert before == after


def test_cli_returns_two_for_missing_input_dir(tmp_path: Path) -> None:
    images, labels = _fixture(tmp_path)
    assert main(["--images", str(images), "--labels", str(tmp_path / "missing")]) == 2
    assert labels.is_dir()