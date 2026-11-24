"""Unit tests for the annotation converters and dataset validator.

Run::

    algorithm\\.venv\\Scripts\\python.exe -m pytest algorithm/tests -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from convert_annotations import coco_to_yolo, voc_to_yolo, yolo_to_coco  # noqa: E402
from validate_dataset import validate  # noqa: E402


def _write_image(path: Path, width: int = 64, height: int = 48, value: int = 10) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pixels = np.full((height, width, 3), value, dtype=np.uint8)
    Image.fromarray(pixels).save(path)


def _coco_fixture(root: Path) -> tuple[Path, Path]:
    images = root / "images"
    _write_image(images / "a.png", value=30)
    _write_image(images / "b.png", value=60)
    payload = {
        "images": [
            {"id": 1, "file_name": "a.png", "width": 64, "height": 48},
            {"id": 2, "file_name": "b.png", "width": 64, "height": 48},
        ],
        "categories": [{"id": 3, "name": "crack"}, {"id": 5, "name": "scratch"}],
        "annotations": [
            {"id": 1, "image_id": 1, "category_id": 3, "bbox": [8, 4, 16, 8]},
            {"id": 2, "image_id": 1, "category_id": 5, "bbox": [40, 24, 8, 8]},
            {"id": 3, "image_id": 2, "category_id": 3, "bbox": [0, 0, 64, 48]},
        ],
    }
    path = root / "instances.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path, images


def test_coco_to_yolo_boxes_are_normalized(tmp_path: Path) -> None:
    coco_path, images = _coco_fixture(tmp_path)
    report = coco_to_yolo(coco_path, tmp_path / "out", images, ["crack", "scratch"], copy_images="copy")

    assert report["images"] == 2
    assert report["boxes"] == 3
    assert report["class_counts"] == {"0": 2, "1": 1}

    lines = (tmp_path / "out" / "labels" / "a.txt").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "0 0.250000 0.166667 0.250000 0.166667"
    assert lines[1] == "1 0.687500 0.583333 0.125000 0.166667"
    full = (tmp_path / "out" / "labels" / "b.txt").read_text(encoding="utf-8").strip()
    assert full == "0 0.500000 0.500000 1.000000 1.000000"
    assert (tmp_path / "out" / "images" / "a.png").exists()

    data_yaml = (tmp_path / "out" / "data.yaml").read_text(encoding="utf-8")
    assert "nc: 2" in data_yaml and "crack" in data_yaml


def test_coco_skips_degenerate_boxes(tmp_path: Path) -> None:
    coco_path, images = _coco_fixture(tmp_path)
    payload = json.loads(coco_path.read_text(encoding="utf-8"))
    payload["annotations"].append({"id": 9, "image_id": 2, "category_id": 3, "bbox": [4, 4, 0, 9]})
    payload["annotations"].append({"id": 10, "image_id": 2, "category_id": 99, "bbox": [1, 1, 2, 2]})
    coco_path.write_text(json.dumps(payload), encoding="utf-8")
    report = coco_to_yolo(coco_path, tmp_path / "out", images, ["crack", "scratch"])
    assert report["boxes"] == 3
    assert report["skipped"]["degenerate_box"] == 1
    assert report["skipped"]["unmapped_category"] == 1


def test_coco_requires_class_names_to_match(tmp_path: Path) -> None:
    coco_path, images = _coco_fixture(tmp_path)
    report = coco_to_yolo(coco_path, tmp_path / "out", images, ["crack"])
    assert report["unmapped_categories"] == ["scratch"]
    assert report["boxes"] == 2


def test_voc_to_yolo(tmp_path: Path) -> None:
    images = tmp_path / "images"
    _write_image(images / "sample.png")
    voc = tmp_path / "voc"
    voc.mkdir()
    (voc / "sample.xml").write_text(
        """<annotation>
             <filename>sample.png</filename>
             <size><width>64</width><height>48</height><depth>3</depth></size>
             <object><name>dent</name><bndbox><xmin>8</xmin><ymin>8</ymin><xmax>24</xmax><ymax>20</ymax></bndbox></object>
           </annotation>""",
        encoding="utf-8",
    )
    report = voc_to_yolo(voc, tmp_path / "out", images)
    assert report["class_names"] == ["dent"]
    assert report["boxes"] == 1
    line = (tmp_path / "out" / "labels" / "sample.txt").read_text(encoding="utf-8").strip()
    assert line == "0 0.250000 0.291667 0.250000 0.250000"


def test_yolo_coco_round_trip(tmp_path: Path) -> None:
    coco_path, images = _coco_fixture(tmp_path)
    out = tmp_path / "out"
    coco_to_yolo(coco_path, out, images, ["crack", "scratch"], copy_images="copy")
    coco_out = tmp_path / "roundtrip.json"
    yolo_to_coco(out / "images", out / "labels", coco_out, ["crack", "scratch"])

    result = json.loads(coco_out.read_text(encoding="utf-8"))
    original = json.loads(coco_path.read_text(encoding="utf-8"))
    names = {category["id"]: category["name"] for category in original["categories"]}
    expected = {
        (annotation["image_id"], names[annotation["category_id"]]): annotation["bbox"]
        for annotation in original["annotations"]
    }
    actual = {
        (annotation["image_id"], result["categories"][annotation["category_id"] - 1]["name"]):
        annotation["bbox"]
        for annotation in result["annotations"]
    }
    assert set(actual) == set(expected)
    for key, box in expected.items():
        assert actual[key] == pytest.approx(box, abs=0.01)


def _make_split_dataset(root: Path, leaked: bool = False, bad_class: bool = False) -> Path:
    for split in ("train", "val"):
        _write_image(root / "images" / split / f"{split}.png", value=20 + len(split))
        (root / "labels" / split).mkdir(parents=True, exist_ok=True)
    (root / "labels" / "train" / "train.txt").write_text(
        f"{'9' if bad_class else '0'} 0.500000 0.500000 0.250000 0.250000\n", encoding="utf-8"
    )
    (root / "labels" / "val" / "val.txt").write_text(
        "1 0.500000 0.500000 0.200000 0.200000\n", encoding="utf-8"
    )
    if leaked:
        _write_image(root / "images" / "val" / "copy.png", value=20 + len("train"))
        (root / "labels" / "val" / "copy.txt").write_text(
            "0 0.500000 0.500000 0.250000 0.250000\n", encoding="utf-8"
        )
    return root


def test_validator_accepts_clean_dataset(tmp_path: Path) -> None:
    root = _make_split_dataset(tmp_path / "clean")
    stats = validate(root=root, splits=["train", "val"], class_names=["crack", "scratch"])
    assert stats["error_count"] == 0
    assert stats["totals"]["images"] == 2
    assert stats["totals"]["boxes"] == 2
    assert stats["class_counts"] == {"0": 1, "1": 1}


def test_validator_detects_leakage_and_bad_class(tmp_path: Path) -> None:
    root = _make_split_dataset(tmp_path / "broken", leaked=True, bad_class=True)
    stats = validate(root=root, splits=["train", "val"], class_names=["crack", "scratch"])
    codes = {item["code"] for item in stats["errors"]}
    assert "split_leakage" in codes
    assert "class_out_of_range" in codes


def test_validator_detects_missing_and_orphan_labels(tmp_path: Path) -> None:
    root = _make_split_dataset(tmp_path / "broken")
    (root / "labels" / "train" / "train.txt").unlink()
    (root / "labels" / "train" / "orphan.txt").write_text("0 0.5 0.5 0.1 0.1\n", encoding="utf-8")
    stats = validate(root=root, splits=["train", "val"], class_names=["crack", "scratch"])
    codes = {item["code"] for item in stats["errors"]}
    assert "label_missing" in codes
    assert "label_orphan" in codes


def test_validator_detects_bad_boxes(tmp_path: Path) -> None:
    root = _make_split_dataset(tmp_path / "broken")
    (root / "labels" / "train" / "train.txt").write_text(
        "0 0.500000 0.500000 1.400000 0.100000\n"
        "0 0.500000 0.500000 -0.100000 0.100000\n"
        "0 0.5 0.5 0.1\n",
        encoding="utf-8",
    )
    stats = validate(root=root, splits=["train", "val"], class_names=["crack", "scratch"])
    codes = {item["code"] for item in stats["errors"]}
    assert "box_size" in codes
    assert "box_degenerate" in codes
    assert "label_fields" in codes


def test_validator_writes_json_report(tmp_path: Path) -> None:
    root = _make_split_dataset(tmp_path / "clean")
    report_path = tmp_path / "report.json"
    validate(root=root, splits=["train", "val"], class_names=["crack", "scratch"], json_out=report_path)
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["totals"]["images"] == 2
    assert payload["splits"]["train"]["boxes"] == 1