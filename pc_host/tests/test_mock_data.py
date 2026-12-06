"""Unit tests for pc_host/app/mock_data.py (T50 mock UI skeleton).

Run from the repo root:
    python -m unittest discover -s pc_host/tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import mock_data  # noqa: E402


def sample_record(**overrides):
    record = {
        "image": "sample.png",
        "class": "scratch",
        "confidence": 0.75,
        "bbox": [10, 20, 110, 120],
        "trigger_id": "trg-test",
        "trigger_timestamp": "2026-11-30T10:00:00.000+08:00",
        "capture_latency_ms": 12,
        "mock_only": True,
    }
    record.update(overrides)
    return record


class RealDatasetTests(unittest.TestCase):
    def setUp(self):
        self.rows = mock_data.load_mock_results()

    def test_dataset_has_at_least_20_records_with_required_fields(self):
        self.assertGreaterEqual(len(self.rows), 20)
        for record in self.rows:
            for field in mock_data.REQUIRED_FIELDS:
                self.assertIn(field, record)
            self.assertTrue(record["mock_only"])

    def test_dataset_covers_all_five_classes(self):
        counts = {name: 0 for name in mock_data.CLASSES}
        for record in self.rows:
            counts[record["class"]] += 1
        self.assertEqual(
            counts, {"scratch": 6, "dent": 5, "crack": 4, "stain": 4, "good": 5}
        )

    def test_bbox_stays_inside_640x480(self):
        for record in self.rows:
            if not record["bbox"]:
                continue
            x1, y1, x2, y2 = record["bbox"]
            self.assertLessEqual(0, x1)
            self.assertLessEqual(0, y1)
            self.assertLessEqual(x2, 640)
            self.assertLessEqual(y2, 480)
            self.assertLess(x1, x2)
            self.assertLess(y1, y2)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.rows = mock_data.load_mock_results()

    def test_filter_by_class_returns_only_that_class(self):
        for label in mock_data.CLASSES:
            filtered = mock_data.filter_results(self.rows, label, 0.0)
            self.assertTrue(filtered, msg=f"no rows for class {label}")
            self.assertTrue(all(row["class"] == label for row in filtered))

    def test_min_confidence_threshold(self):
        self.assertEqual(len(mock_data.filter_results(self.rows, "ALL", 0.0)), len(self.rows))
        high = mock_data.filter_results(self.rows, "ALL", 0.9)
        self.assertTrue(high)
        self.assertTrue(all(float(row["confidence"]) >= 0.9 for row in high))
        self.assertTrue(len(high) < len(self.rows))

    def test_filter_rejects_unknown_class_and_bad_threshold(self):
        with self.assertRaises(ValueError):
            mock_data.filter_results(self.rows, "unknown", 0.0)
        with self.assertRaises(ValueError):
            mock_data.filter_results(self.rows, "ALL", 1.5)

    def test_stats_counts_and_latency(self):
        stats = mock_data.compute_stats(self.rows)
        self.assertEqual(stats["total"], len(self.rows))
        self.assertEqual(stats["defects"], len(self.rows) - 5)
        self.assertEqual(sum(stats["per_class"].values()), len(self.rows))
        self.assertLessEqual(stats["latency_min_ms"], stats["latency_avg_ms"])
        self.assertLessEqual(stats["latency_avg_ms"], stats["latency_max_ms"])

    def test_bbox_and_confidence_formatting(self):
        self.assertEqual(mock_data.format_bbox([12, 34, 56, 78]), "[12, 34, 56, 78]")
        self.assertEqual(mock_data.format_bbox([]), "[]")
        self.assertEqual(mock_data.format_confidence(0.875), "0.88")


class ValidationTests(unittest.TestCase):
    def test_validate_accepts_a_well_formed_record(self):
        mock_data.validate_record(sample_record())

    def test_validate_rejects_malformed_records(self):
        cases = {
            "missing field": {key: value for key, value in sample_record().items() if key != "bbox"},
            "unknown class": sample_record(**{"class": "hole"}),
            "confidence out of range": sample_record(confidence=1.2),
            "good with bbox": sample_record(**{"class": "good", "confidence": 0.0}),
            "defect without bbox": sample_record(bbox=[]),
            "negative latency": sample_record(capture_latency_ms=-1),
            "mock flag missing": sample_record(mock_only=False),
        }
        for name, record in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    mock_data.validate_record(record)

    def test_load_reports_bad_json_with_line_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text(json.dumps(sample_record()) + "\nnot-json\n", encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                mock_data.load_mock_results(path)
            self.assertIn(":2:", str(ctx.exception))

    def test_load_rejects_empty_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.jsonl"
            path.write_text("\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                mock_data.load_mock_results(path)

    def test_load_roundtrip_from_tempfile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.jsonl"
            path.write_text(json.dumps(sample_record()) + "\n", encoding="utf-8")
            rows = mock_data.load_mock_results(path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["trigger_id"], "trg-test")


if __name__ == "__main__":
    unittest.main(verbosity=2)