"""CPython unit tests for the pure T04 logic (no board, no media imports).

Run from k230/camera_lcd:
    python -m unittest discover -s tests -p "test_*.py" -v
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import fps_stats
import cli_utils


class TestNaming(unittest.TestCase):
    def test_timestamp_slug(self):
        ts = (2026, 11, 24, 12, 0, 5, 0, 0)
        self.assertEqual(fps_stats.timestamp_slug(ts), "20261124_120005")
        self.assertEqual(fps_stats.timestamp_text(ts), "2026-11-24 12:00:05")

    def test_sample_filename(self):
        ts = (2026, 11, 24, 12, 0, 5, 0, 0)
        self.assertEqual(
            fps_stats.sample_filename(1, ts),
            "k230_sample_01_20261124_120005.jpg",
        )
        self.assertEqual(
            fps_stats.sample_filename(12, ts, prefix="x", ext="jpeg"),
            "x_12_20261124_120005.jpeg",
        )

    def test_format_duration(self):
        self.assertEqual(fps_stats.format_duration(5), "5s")
        self.assertEqual(fps_stats.format_duration(65), "1m05s")
        self.assertEqual(fps_stats.format_duration(3661), "1h01m01s")

    def test_percentile(self):
        self.assertIsNone(fps_stats.percentile([], 50))
        self.assertEqual(fps_stats.percentile([10, 20, 30, 40], 50), 30)
        self.assertEqual(fps_stats.percentile([10, 20, 30, 40], 95), 40)


class TestFpsStats(unittest.TestCase):
    def test_constant_10fps(self):
        stats = fps_stats.FpsStats()
        for t in range(0, 1001, 100):
            stats.add(t)
        summary = stats.summary(1000)
        self.assertEqual(summary["frames"], 11)
        self.assertAlmostEqual(summary["elapsed_s"], 1.0, places=6)
        self.assertAlmostEqual(summary["fps_avg"], 10.0, places=6)
        self.assertAlmostEqual(summary["fps_min_window"], 10.0, places=2)
        self.assertAlmostEqual(summary["fps_max_window"], 10.0, places=2)
        self.assertEqual(summary["frame_ms_p50"], 100)
        self.assertEqual(summary["frame_ms_p95"], 100)
        self.assertEqual(summary["window_count"], 1)

    def test_recent_and_empty(self):
        stats = fps_stats.FpsStats()
        self.assertEqual(stats.summary()["frames"], 0)
        self.assertEqual(stats.fps_recent(0), 0.0)
        stats.add(0)
        stats.add(50)
        stats.add(100)
        self.assertAlmostEqual(stats.fps_recent(100), 20.0, places=6)

    def test_jitter_percentiles(self):
        stats = fps_stats.FpsStats()
        for t in (0, 30, 70, 100, 160):
            stats.add(t)
        summary = stats.summary(160)
        self.assertEqual(summary["frames"], 5)
        self.assertEqual(summary["frame_ms_p50"], 40)
        self.assertEqual(summary["frame_ms_p95"], 60)


class TestCli(unittest.TestCase):
    DEFAULTS = {
        "count": 10,
        "interval": 2.0,
        "display": True,
        "to_ide": False,
        "manual_exposure_us": None,
        "sample_dir": "/sdcard/x",
    }

    def test_parse_values_and_flags(self):
        opts = cli_utils.parse_opts(
            ["--count", "3", "--interval=0.2", "--no-display", "--to-ide",
             "--manual-exposure-us", "5000"],
            self.DEFAULTS,
        )
        self.assertEqual(opts["count"], 3)
        self.assertAlmostEqual(opts["interval"], 0.2)
        self.assertFalse(opts["display"])
        self.assertTrue(opts["to_ide"])
        self.assertEqual(opts["manual_exposure_us"], 5000)
        self.assertEqual(opts["sample_dir"], "/sdcard/x")

    def test_errors(self):
        with self.assertRaises(ValueError):
            cli_utils.parse_opts(["--bogus", "1"], self.DEFAULTS)
        with self.assertRaises(ValueError):
            cli_utils.parse_opts(["--count"], self.DEFAULTS)
        with self.assertRaises(ValueError):
            cli_utils.parse_opts(["positional"], self.DEFAULTS)

    def test_boolean_coercion(self):
        opts = cli_utils.parse_opts(["--display=false"], self.DEFAULTS)
        self.assertFalse(opts["display"])


if __name__ == "__main__":
    unittest.main()