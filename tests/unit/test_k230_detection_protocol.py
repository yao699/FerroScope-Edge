"""k230.detection.v1 协议校验器单元测试（标准库 unittest，无硬件可跑）。

运行：
    python -m unittest discover -s tests/unit -v
"""

from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pc_host.protocol import k230_detection as proto  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def sample_ok() -> dict:
    return {
        "schema": "k230.detection.v1",
        "message_id": "k230-lp4-01:1",
        "device": {"device_id": "k230-lp4-01", "board": "01Studio CanMV-K230-LP4-V3.0"},
        "model": {
            "name": "yolo11n-k230-uint8",
            "version": "t08-v1",
            "class_names": ["scratch", "dent", "crack", "stain"],
            "input_size": [320, 320],
            "quantization": "uint8",
        },
        "capture": {
            "trigger_source": "gpio",
            "trigger_id": 7,
            "trigger_timestamp": "2026-12-01T15:30:00.123+08:00",
            "clock_synced": True,
            "capture_latency_ms": 11.2,
            "conf_threshold": 0.25,
            "nms_iou": 0.45,
            "image_sha256": "63a4dd5b13b5321f3b2a4e9cc41901846e266a0836c3f8bd7faf4805f89e91f2",
            "image_bytes": 26388,
            "roi": [400, 300],
        },
        "timing_ms": {"load": 742, "preprocess": 1, "inference": 20, "postprocess": 1, "total": 1856},
        "result": {"status": "ok", "count": 1, "max_score": 0.4126, "is_defect": True},
        "detections": [
            {"class_id": 2, "label": "crack", "score": 0.4126, "bbox": [232.0, 156.0, 26.0, 26.0], "bbox_space": "roi"}
        ],
        "error": None,
    }


def sample_no_detection() -> dict:
    msg = sample_ok()
    msg["result"] = {"status": "no_detection", "count": 0, "max_score": None, "is_defect": False}
    msg["detections"] = []
    return msg


def sample_timeout() -> dict:
    msg = sample_ok()
    msg["capture"] = {
        "trigger_source": "gpio",
        "trigger_id": None,
        "trigger_timestamp": None,
        "capture_latency_ms": None,
        "image_sha256": None,
        "image_bytes": None,
        "roi": [400, 300],
    }
    msg["result"] = {"status": "timeout", "count": 0, "max_score": None, "is_defect": False}
    msg["detections"] = []
    msg["error"] = {"code": "K230_TRIGGER_TIMEOUT", "message": "no trigger event within 1.000 s"}
    return msg


def sample_error() -> dict:
    msg = sample_timeout()
    msg["result"] = {"status": "error", "count": 0, "max_score": None, "is_defect": False}
    msg["error"] = {"code": "K230_CAMERA_FAIL", "message": "snapshot failed"}
    return msg


class ValidateMessageTests(unittest.TestCase):
    def test_valid_ok_message_passes(self):
        result = proto.validate_message(sample_ok())
        self.assertTrue(result.ok, result.issues)

    def test_valid_no_detection_passes(self):
        self.assertTrue(proto.validate_message(sample_no_detection()).ok)

    def test_valid_timeout_passes(self):
        self.assertTrue(proto.validate_message(sample_timeout()).ok)

    def test_valid_error_passes(self):
        self.assertTrue(proto.validate_message(sample_error()).ok)

    def test_schema_missing(self):
        msg = sample_ok()
        del msg["schema"]
        self.assertIn("V001_SCHEMA_MISSING", proto.validate_message(msg).codes)

    def test_schema_unsupported(self):
        msg = sample_ok()
        msg["schema"] = "k230.detection.v2"
        self.assertIn("V002_SCHEMA_UNSUPPORTED", proto.validate_message(msg).codes)

    def test_device_id_missing(self):
        msg = sample_ok()
        del msg["device"]["device_id"]
        self.assertIn("V003_FIELD_MISSING", proto.validate_message(msg).codes)

    def test_status_enum_invalid(self):
        msg = sample_ok()
        msg["result"]["status"] = "done"
        self.assertIn("V005_ENUM_INVALID", proto.validate_message(msg).codes)

    def test_trigger_source_invalid(self):
        msg = sample_ok()
        msg["capture"]["trigger_source"] = "sensor"
        self.assertIn("V005_ENUM_INVALID", proto.validate_message(msg).codes)

    def test_timestamp_without_offset_rejected(self):
        msg = sample_ok()
        msg["capture"]["trigger_timestamp"] = "2026-12-01 15:30:00"
        self.assertIn("V007_TIMESTAMP_INVALID", proto.validate_message(msg).codes)

    def test_bbox_zero_width_rejected(self):
        msg = sample_ok()
        msg["detections"][0]["bbox"] = [10.0, 10.0, 0.0, 5.0]
        self.assertIn("V008_BBOX_INVALID", proto.validate_message(msg).codes)

    def test_bbox_beyond_roi_rejected(self):
        msg = sample_ok()
        msg["detections"][0]["bbox"] = [390.0, 10.0, 50.0, 5.0]
        self.assertIn("V008_BBOX_INVALID", proto.validate_message(msg).codes)

    def test_bbox_model_space_requires_input_size(self):
        msg = sample_ok()
        del msg["model"]["input_size"]
        msg["detections"][0]["bbox_space"] = "model"
        self.assertIn("V008_BBOX_INVALID", proto.validate_message(msg).codes)

    def test_class_id_out_of_range(self):
        msg = sample_ok()
        msg["detections"][0]["class_id"] = 9
        self.assertIn("V009_CLASS_UNKNOWN", proto.validate_message(msg).codes)

    def test_label_class_mismatch(self):
        msg = sample_ok()
        msg["detections"][0]["label"] = "stain"
        self.assertIn("V010_CLASS_LABEL_MISMATCH", proto.validate_message(msg).codes)

    def test_count_mismatch(self):
        msg = sample_ok()
        msg["result"]["count"] = 3
        self.assertIn("V011_COUNT_MISMATCH", proto.validate_message(msg).codes)

    def test_max_score_mismatch(self):
        msg = sample_ok()
        msg["result"]["max_score"] = 0.9
        self.assertIn("V011_COUNT_MISMATCH", proto.validate_message(msg).codes)

    def test_nan_score_rejected(self):
        msg = sample_ok()
        msg["detections"][0]["score"] = float("nan")
        self.assertIn("V012_NON_FINITE", proto.validate_message(msg).codes)

    def test_ok_status_requires_detection(self):
        msg = sample_ok()
        msg["detections"] = []
        msg["result"] = {"status": "ok", "count": 0, "max_score": None, "is_defect": False}
        self.assertIn("V013_STATUS_INCONSISTENT", proto.validate_message(msg).codes)

    def test_timeout_must_not_carry_trigger(self):
        msg = sample_timeout()
        msg["capture"]["trigger_id"] = 3
        self.assertIn("V013_STATUS_INCONSISTENT", proto.validate_message(msg).codes)

    def test_timeout_error_code_enforced(self):
        msg = sample_timeout()
        msg["error"] = {"code": "K230_CAMERA_FAIL", "message": "x"}
        self.assertIn("V013_STATUS_INCONSISTENT", proto.validate_message(msg).codes)

    def test_image_sha_invalid(self):
        msg = sample_ok()
        msg["capture"]["image_sha256"] = "xyz"
        self.assertIn("V014_IMAGE_HASH_INVALID", proto.validate_message(msg).codes)

    def test_unknown_field_strict_and_lenient(self):
        msg = sample_ok()
        msg["extra"] = 1
        self.assertIn("V018_UNKNOWN_FIELD", proto.validate_message(msg, strict=True).codes)
        self.assertTrue(proto.validate_message(msg, strict=False).ok)

    def test_capture_latency_range(self):
        msg = sample_ok()
        msg["capture"]["capture_latency_ms"] = 99999
        self.assertIn("V006_RANGE_INVALID", proto.validate_message(msg).codes)

    def test_result_missing_fields(self):
        msg = sample_ok()
        del msg["result"]["count"]
        self.assertIn("V003_FIELD_MISSING", proto.validate_message(msg).codes)

    def test_trigger_id_zero_invalid(self):
        msg = sample_ok()
        msg["capture"]["trigger_id"] = 0
        self.assertIn("V015_TRIGGER_ID_INVALID", proto.validate_message(msg).codes)

    def test_negative_timing_invalid(self):
        msg = sample_ok()
        msg["timing_ms"]["total"] = -1
        self.assertIn("V016_TIMING_INVALID", proto.validate_message(msg).codes)


class ValidateJsonAndStreamTests(unittest.TestCase):
    def test_json_invalid(self):
        result = proto.validate_json("{not json")
        self.assertIn("V000_JSON_INVALID", result.codes)

    def test_json_trailing_garbage(self):
        self.assertIn("V000_JSON_INVALID", proto.validate_json('{"a": 1} trailing').codes)

    def test_validate_lines_mixed(self):
        lines = [json.dumps(sample_ok()), "", "{bad", json.dumps(sample_timeout())]
        results = proto.validate_lines(lines)
        self.assertEqual([lineno for lineno, _ in results], [1, 3, 4])
        self.assertTrue(results[0][1].ok)
        self.assertIn("V000_JSON_INVALID", results[1][1].codes)
        self.assertTrue(results[2][1].ok)

    def test_validate_lines_oversize_frame(self):
        big = json.dumps(sample_ok()) + " " * (proto.MAX_FRAME_BYTES + 10)
        results = proto.validate_lines([big])
        self.assertIn("V017_STREAM_LINE_INVALID", results[0][1].codes)

    def test_validate_file_missing(self):
        result = proto.validate_file("tests/data/does_not_exist.json")
        self.assertIn("V000_JSON_INVALID", result.codes)


class LegacyAdapterTests(unittest.TestCase):
    def test_adapt_real_t13_run1(self):
        payload = json.loads((DATA_DIR / "k230_t13_run1.json").read_text(encoding="utf-8"))
        adapted = proto.adapt_t13(payload)
        result = proto.validate_message(adapted)
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(adapted["capture"]["trigger_source"], "software")
        self.assertEqual(adapted["capture"]["trigger_id"], 1)
        self.assertEqual(adapted["capture"]["capture_latency_ms"], 11)
        self.assertEqual(adapted["result"]["status"], "ok")
        self.assertEqual(adapted["result"]["count"], 4)
        self.assertEqual(adapted["model"]["class_names"], ["scratch", "dent", "crack", "stain"])
        self.assertFalse(adapted["capture"]["clock_synced"])
        self.assertEqual(adapted["capture"]["roi"], [400, 300])
        self.assertTrue(adapted["capture"]["trigger_timestamp"].endswith("+00:00"))

    def test_adapt_real_t13_timeout(self):
        payload = json.loads((DATA_DIR / "k230_t13_gpio_timeout.json").read_text(encoding="utf-8"))
        adapted = proto.adapt_t13(payload)
        result = proto.validate_message(adapted)
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(adapted["result"]["status"], "timeout")
        self.assertIsNone(adapted["capture"]["trigger_id"])
        self.assertIsNone(adapted["capture"]["image_sha256"])
        self.assertEqual(adapted["error"]["code"], "K230_TRIGGER_TIMEOUT")

    def test_validate_file_legacy_flag(self):
        result = proto.validate_file(DATA_DIR / "k230_t13_run1.json", legacy=True)
        self.assertTrue(result.ok, result.issues)


class SchemaConsistencyTests(unittest.TestCase):
    def test_schema_json_matches_module_constants(self):
        schema = json.loads((REPO_ROOT / "pc_host" / "protocol" / "schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schema"]["const"], proto.SCHEMA_ID)
        self.assertEqual(schema["properties"]["result"]["properties"]["status"]["enum"], list(proto.STATUSES))
        self.assertEqual(
            schema["properties"]["capture"]["properties"]["trigger_source"]["enum"], list(proto.TRIGGER_SOURCES)
        )
        self.assertEqual(
            schema["properties"]["detections"]["items"]["properties"]["bbox_space"]["enum"], list(proto.BBOX_SPACES)
        )
        self.assertEqual(schema["properties"]["model"]["properties"]["quantization"]["enum"], list(proto.QUANTIZATIONS))
        self.assertEqual(
            set(schema["properties"]["error"]["oneOf"][1]["properties"]["code"]["enum"]),
            set(proto.RUNTIME_ERROR_CODES),
        )
        self.assertEqual(set(schema["properties"]), set(proto.TOP_LEVEL_REQUIRED))

    def test_schema_examples_validate(self):
        schema = json.loads((REPO_ROOT / "pc_host" / "protocol" / "schema.json").read_text(encoding="utf-8"))
        for example in schema["examples"]:
            result = proto.validate_message(example)
            self.assertTrue(result.ok, result.issues)


class CliTests(unittest.TestCase):
    def _run(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = proto.main(argv)
        return code, out.getvalue()

    def test_cli_valid_file_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.json"
            path.write_text(json.dumps(sample_ok()), encoding="utf-8")
            code, out = self._run(["--file", str(path), "--json"])
        self.assertEqual(code, 0, out)
        self.assertIn('"ok": true', out)

    def test_cli_invalid_file_exit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            bad = sample_ok()
            del bad["schema"]
            path.write_text(json.dumps(bad), encoding="utf-8")
            code, out = self._run(["--file", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("V001_SCHEMA_MISSING", out)

    def test_cli_legacy_fixture_exit_zero(self):
        code, out = self._run(["--file", str(DATA_DIR / "k230_t13_run1.json"), "--legacy"])
        self.assertEqual(code, 0, out)
        self.assertIn("ok: True", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)