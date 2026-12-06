"""T43 regression: trigger_timestamp is sampled before snapshot()."""

import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

calls = []


def _timestamp_text():
    calls.append("timestamp")
    return "2026-11-30 14:00:00"


fps = types.ModuleType("fps_stats")
fps.timestamp_text = _timestamp_text
fps.timestamp_slug = lambda: "20261130_140000"
sys.modules["fps_stats"] = fps

ac = types.ModuleType("app_common")
ac.join_path = os.path.join
ac.stat_size = os.path.getsize
ac.read_exposure = lambda sensor: 5000
ac.read_gain = lambda sensor: 0
ac.sha256_file = lambda path: "deadbeef"
sys.modules["app_common"] = ac

cli = types.ModuleType("cli_utils")
cli.parse_opts = lambda argv, defaults: defaults
sys.modules["cli_utils"] = cli

board = types.ModuleType("board_pin")
board.setup_input_pin = lambda pin, edge: (None, {})
sys.modules["board_pin"] = board

import trigger_capture  # noqa: E402


class _FakeTime:
    def __init__(self):
        self.values = [100, 200, 300]

    def ticks_ms(self):
        return self.values.pop(0)

    def ticks_diff(self, later, earlier):
        return later - earlier


class _Image:
    def save(self, path, quality=None):
        calls.append("save")
        with open(path, "wb") as handle:
            handle.write(b"x" * 32)


class _Sensor:
    def snapshot(self):
        calls.append("snapshot")
        return _Image()


class CaptureOrderTests(unittest.TestCase):
    def test_timestamp_before_snapshot(self):
        calls[:] = []
        trigger_capture.time = _FakeTime()
        with tempfile.TemporaryDirectory() as tmp:
            opts = {
                "out_dir": tmp,
                "quality": 90,
                "pin": 52,
                "edge": "falling",
                "debounce_ms": 10,
                "release_ms": 20,
            }
            event = trigger_capture.trigger_logic.TriggerEvent(1, 90, 95)
            record = trigger_capture._capture_one(
                _Sensor(), event, opts, os.path.join(tmp, "trigger_log.csv")
            )
            self.assertEqual(calls[:2], ["timestamp", "snapshot"])
            self.assertEqual(record["trigger_timestamp"], "2026-11-30 14:00:00")
            self.assertTrue(record["capture_ok"])
            self.assertEqual(record["capture_latency_ms"], 10.0)
            self.assertEqual(record["latency_ms"], 110.0)


if __name__ == "__main__":
    unittest.main()