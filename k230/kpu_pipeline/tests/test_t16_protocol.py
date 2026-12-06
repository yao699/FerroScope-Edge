#!/usr/bin/env python3
"""Offline T16 tests: v1 builder, schema validation, upload retry/no-trigger."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "k230" / "kpu_pipeline"))
sys.path.insert(0, str(ROOT))

import protocol_v1  # noqa: E402
import serial_upload  # noqa: E402
from pc_host.protocol.k230_detection import validate_lines, validate_message  # noqa: E402


class FakeTransport:
    def __init__(self, fail_times=0, short=False):
        self.fail_times = fail_times
        self.short = short
        self.writes = []
        self.calls = 0

    def write(self, data):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise OSError("injected write failure")
        self.writes.append(data)
        if self.short:
            return max(0, len(data) - 1)
        return len(data)


class PartialThenSuccessTransport:
    """First call accepts only half the bytes, second call accepts the rest."""

    def __init__(self):
        self.calls = 0
        self.chunks = []

    def write(self, data):
        self.calls += 1
        if self.calls == 1:
            count = max(1, len(data) // 2)
            self.chunks.append(data[:count])
            return count
        self.chunks.append(data)
        return len(data)

    def stream(self):
        return b"".join(self.chunks)


class T16ProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / "k230" / "docs" / "evidence" / "t13" / "t13_run4.json"
        cls.t13 = json.loads(path.read_text(encoding="utf-8"))

    def test_ok_message_is_schema_valid(self):
        msg = protocol_v1.build_v1(self.t13)
        result = validate_message(msg, strict=True)
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(msg["schema"], "k230.detection.v1")
        self.assertEqual(msg["result"]["status"], "ok")
        self.assertEqual(msg["result"]["count"], 10)
        self.assertTrue(msg["result"]["is_defect"])
        self.assertEqual(msg["capture"]["trigger_id"], 1)
        self.assertEqual(msg["capture"]["capture_latency_ms"], 10)
        self.assertFalse(msg["capture"]["clock_synced"])
        self.assertEqual(msg["capture"]["trigger_timestamp"],
                         "2025-01-01T08:11:48+00:00")
        self.assertTrue(protocol_v1.is_uploadable(msg))
        self.assertLessEqual(len(protocol_v1.to_line(msg).encode("utf-8")),
                             protocol_v1.MAX_LINE_BYTES)

    def test_timeout_is_not_uploadable(self):
        payload = {
            "task": "T13", "run_id": "timeout1", "status": "timeout",
            "error": "no trigger event within 1.000 s",
            "trigger_id": None, "trigger_timestamp": None,
            "trigger_source": "gpio", "roi": [400, 300],
            "timings_ms": {"wait_trigger": 1000, "inference": 0, "total": 1001},
        }
        msg = protocol_v1.build_v1(payload)
        self.assertEqual(msg["result"]["status"], "timeout")
        self.assertIsNone(msg["capture"]["trigger_id"])
        self.assertEqual(msg["error"]["code"], "K230_TRIGGER_TIMEOUT")
        self.assertFalse(protocol_v1.is_uploadable(msg))
        self.assertTrue(validate_message(msg, strict=True).ok)
        transport = FakeTransport()
        report = serial_upload.Uploader(transport, retries=2).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "no_trigger")
        self.assertEqual(transport.calls, 0)

    def test_no_detection_with_trigger_is_uploadable(self):
        payload = dict(self.t13)
        payload["detections"] = []
        payload["trigger_id"] = 2
        msg = protocol_v1.build_v1(payload)
        self.assertEqual(msg["result"]["status"], "no_detection")
        self.assertEqual(msg["result"]["count"], 0)
        self.assertFalse(msg["result"]["is_defect"])
        self.assertIsNone(msg["result"]["max_score"])
        self.assertTrue(protocol_v1.is_uploadable(msg))
        self.assertTrue(validate_message(msg, strict=True).ok)

    def test_error_maps_to_error_code(self):
        payload = dict(self.t13)
        payload["status"] = "error"
        payload["error"] = "snapshot failed"
        payload["trigger_id"] = None
        msg = protocol_v1.build_v1(payload)
        self.assertEqual(msg["result"]["status"], "error")
        self.assertEqual(msg["result"]["count"], 0)
        self.assertEqual(msg["detections"], [])
        self.assertEqual(msg["error"]["code"], "K230_CAMERA_FAIL")
        self.assertFalse(protocol_v1.is_uploadable(msg))
        self.assertTrue(validate_message(msg, strict=True).ok)

    def test_uploader_valid_build_sends_once(self):
        msg = protocol_v1.build_v1(self.t13)
        transport = FakeTransport()
        report = serial_upload.Uploader(
            transport, retries=3, retry_delay_ms=0).send(msg)
        self.assertTrue(report["sent"])
        self.assertEqual(report["reason"], "ok")
        self.assertEqual(transport.calls, 1)
        self.assertEqual(len(transport.writes), 1)

    def test_uploader_retries_then_succeeds(self):
        msg = protocol_v1.build_v1(self.t13)
        transport = FakeTransport(fail_times=2)
        report = serial_upload.Uploader(
            transport, retries=3, retry_delay_ms=0).send(msg)
        self.assertTrue(report["sent"])
        self.assertEqual(report["attempts"], 3)
        self.assertEqual(len(transport.writes), 1)
        self.assertTrue(transport.writes[0].endswith(b"\n"))
        decoded = transport.writes[0].decode("utf-8").strip()
        self.assertEqual(json.loads(decoded)["message_id"], msg["message_id"])

    def test_uploader_exhausts_and_reports(self):
        msg = protocol_v1.build_v1(self.t13)
        transport = FakeTransport(fail_times=99)
        report = serial_upload.Uploader(
            transport, retries=2, retry_delay_ms=0).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "write_failed")
        self.assertEqual(report["attempts"], 3)
        self.assertEqual(transport.calls, 3)

    def test_short_write_is_retried(self):
        msg = protocol_v1.build_v1(self.t13)
        transport = FakeTransport(short=True)
        report = serial_upload.Uploader(
            transport, retries=1, retry_delay_ms=0).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["attempts"], 2)

    def test_partial_then_complete_writes_exactly_one_line(self):
        # F-01 regression: retry must write only the unwritten suffix.
        msg = protocol_v1.build_v1(self.t13)
        transport = PartialThenSuccessTransport()
        report = serial_upload.Uploader(
            transport, retries=1, retry_delay_ms=0).send(msg)
        self.assertTrue(report["sent"])
        self.assertEqual(report["attempts"], 2)
        self.assertEqual(report["bytes"], len(protocol_v1.to_line(msg)) + 1)
        stream = transport.stream()
        self.assertEqual(stream, protocol_v1.to_line(msg).encode("utf-8") + b"\n")
        self.assertEqual(stream.count(b"\n"), 1)
        checked = validate_lines(stream.decode("utf-8").splitlines(), strict=True)
        self.assertEqual(len(checked), 1)
        self.assertTrue(checked[0][1].ok, checked[0][1].issues)

    def _assert_missing_capture_field(self, field, nested=False):
        payload = dict(self.t13)
        if nested:
            payload["timings_ms"] = dict(payload.get("timings_ms") or {})
            payload["timings_ms"].pop(field, None)
        else:
            payload.pop(field, None)
        msg = protocol_v1.build_v1(payload)
        self.assertEqual(msg["result"]["status"], "error",
                         "%s should degrade to error" % field)
        self.assertIsNotNone(msg["error"])
        self.assertTrue(str(msg["error"].get("code", "")).startswith("K230_"))
        self.assertEqual(msg["detections"], [])
        self.assertIsNone(msg["capture"]["trigger_id"])
        checked = validate_message(msg, strict=True)
        self.assertTrue(checked.ok, checked.issues)
        self.assertFalse(protocol_v1.is_uploadable(msg))
        transport = FakeTransport()
        report = serial_upload.Uploader(transport, retries=2).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "no_trigger")
        self.assertEqual(transport.calls, 0)

    def test_missing_trigger_timestamp_is_not_uploadable(self):
        self._assert_missing_capture_field("trigger_timestamp")

    def test_missing_image_sha256_is_not_uploadable(self):
        self._assert_missing_capture_field("image_sha256")

    def test_missing_image_bytes_is_not_uploadable(self):
        self._assert_missing_capture_field("image_bytes")

    def test_missing_capture_latency_is_not_uploadable(self):
        self._assert_missing_capture_field("trigger_to_capture", nested=True)

    def test_missing_roi_is_not_uploadable(self):
        self._assert_missing_capture_field("roi")

    def test_invalid_trigger_timestamp_is_not_uploadable(self):
        payload = dict(self.t13)
        payload["trigger_timestamp"] = "not-a-timestamp"
        msg = protocol_v1.build_v1(payload)
        self.assertEqual(msg["result"]["status"], "error")
        self.assertIsNone(msg["capture"]["trigger_id"])
        self.assertFalse(protocol_v1.is_uploadable(msg))
        self.assertTrue(validate_message(msg, strict=True).ok)

    def _assert_tamper_is_not_sent(self, key, value, schema_code):
        msg = protocol_v1.build_v1(self.t13)
        msg["capture"][key] = value
        self.assertFalse(protocol_v1.is_uploadable(msg),
                         "%s=%r must be rejected" % (key, value))
        checked = validate_message(msg, strict=True)
        self.assertFalse(checked.ok)
        self.assertIn(schema_code, checked.codes)
        transport = FakeTransport()
        report = serial_upload.Uploader(transport, retries=2).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "no_trigger")
        self.assertEqual(transport.calls, 0)

    def _assert_raw_schema_tamper_is_not_sent(self, key, value, code):
        # F-01: is_uploadable() is tolerant and would accept these; the raw
        # schema check in Uploader.send() must still refuse to write.
        msg = protocol_v1.build_v1(self.t13)
        msg["capture"][key] = value
        self.assertTrue(protocol_v1.is_uploadable(msg),
                        "%s=%r should evade the tolerant gate" % (key, value))
        verdict = protocol_v1.validate_upload_message(msg, strict=True)
        self.assertFalse(verdict["ok"])
        self.assertEqual(verdict["code"], code)
        checked = validate_message(msg, strict=True)
        self.assertFalse(checked.ok)
        self.assertIn(code, checked.codes)
        transport = FakeTransport()
        report = serial_upload.Uploader(transport, retries=2).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "schema_invalid")
        self.assertEqual(report["validation_code"], code)
        self.assertEqual(transport.calls, 0)

    def test_naive_timestamp_tamper_is_not_sent(self):
        self._assert_raw_schema_tamper_is_not_sent(
            "trigger_timestamp", "2025-01-01T08:11:48", "V007_TIMESTAMP_INVALID")

    def test_string_trigger_id_tamper_is_not_sent(self):
        self._assert_raw_schema_tamper_is_not_sent(
            "trigger_id", "1", "V015_TRIGGER_ID_INVALID")

    def test_string_latency_tamper_is_not_sent(self):
        self._assert_raw_schema_tamper_is_not_sent(
            "capture_latency_ms", "10", "V003_FIELD_MISSING")

    def test_uppercase_sha_tamper_is_not_sent(self):
        sha = protocol_v1.build_v1(self.t13)["capture"]["image_sha256"].upper()
        self._assert_raw_schema_tamper_is_not_sent(
            "image_sha256", sha, "V014_IMAGE_HASH_INVALID")

    def test_bool_image_bytes_is_rejected_and_not_sent(self):
        # F-02: bool is an int subclass in Python; it must not be accepted.
        for value in (False, True):
            msg = protocol_v1.build_v1(self.t13)
            msg["capture"]["image_bytes"] = value
            self.assertFalse(protocol_v1.is_uploadable(msg))
            verdict = protocol_v1.validate_upload_message(msg, strict=True)
            self.assertFalse(verdict["ok"])
            self.assertEqual(verdict["code"], "V003_FIELD_MISSING")
            transport = FakeTransport()
            report = serial_upload.Uploader(transport, retries=2).send(msg)
            self.assertFalse(report["sent"])
            self.assertEqual(transport.calls, 0)

    def test_zero_image_bytes_tamper_is_not_sent(self):
        self._assert_tamper_is_not_sent("image_bytes", 0, "V003_FIELD_MISSING")

    def test_negative_image_bytes_tamper_is_not_sent(self):
        self._assert_tamper_is_not_sent("image_bytes", -1, "V003_FIELD_MISSING")

    def test_invalid_date_tamper_is_not_sent(self):
        self._assert_tamper_is_not_sent(
            "trigger_timestamp", "2025-13-40T08:11:48+00:00",
            "V007_TIMESTAMP_INVALID")

    def test_uploader_revalidates_after_tampering(self):
        # F-02: Uploader.send must re-check capture fields, not trust a message
        # that was mutated after build_v1.
        msg = protocol_v1.build_v1(self.t13)
        msg["capture"]["image_sha256"] = None
        transport = FakeTransport()
        report = serial_upload.Uploader(transport, retries=2).send(msg)
        self.assertFalse(report["sent"])
        self.assertEqual(report["reason"], "no_trigger")
        self.assertEqual(transport.calls, 0)

    def test_long_ids_do_not_collide_and_keep_trigger(self):
        # F-03 regression: device_id=64 + run_id=48 + trigger 1/2.
        payload = dict(self.t13)
        device = "d" * 64
        run = "r" * 48
        first = protocol_v1.build_v1(dict(payload, trigger_id=1, run_id=run),
                                     device_id=device)
        second = protocol_v1.build_v1(dict(payload, trigger_id=2, run_id=run),
                                      device_id=device)
        self.assertNotEqual(first["message_id"], second["message_id"])
        self.assertTrue(first["message_id"].endswith(":1"))
        self.assertTrue(second["message_id"].endswith(":2"))
        self.assertLessEqual(len(first["message_id"]), 80)
        self.assertLessEqual(len(second["message_id"]), 80)
        self.assertTrue(validate_message(first, strict=True).ok)
        self.assertTrue(validate_message(second, strict=True).ok)

    def test_capture_latency_is_taken_after_snapshot(self):
        # F-04 regression: timestamp must be read immediately after
        # snapshot(), not after stop/deinit/save.
        source = (ROOT / "k230" / "kpu_pipeline" / "t13_pipeline.py").read_text(
            encoding="utf-8")
        snapshot_at = source.index("b = sensor.snapshot")
        done_at = source.index("t_snap_done = time.ticks_ms()")
        latency_at = source.index('payload["timings_ms"]["trigger_to_capture"]')
        self.assertLess(snapshot_at, done_at)
        self.assertLess(done_at, latency_at)
        self.assertNotIn("ticks_diff(t_cap0, event.edge_ms)", source)


if __name__ == "__main__":
    unittest.main()