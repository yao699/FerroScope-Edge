"""Unit tests for T39 pure geometry/ROI logic (runs on CPython)."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import resolution_logic as rl


class ParseTests(unittest.TestCase):
    def test_parse_mode(self):
        self.assertEqual(rl.parse_mode("800x480"), (800, 480))
        self.assertEqual(rl.parse_mode(" 1280X720 "), (1280, 720))
        for bad in ("800", "800x", "ax480", "0x480", "800x-1"):
            with self.assertRaises(ValueError):
                rl.parse_mode(bad)

    def test_parse_mode_list_deduplicates(self):
        self.assertEqual(rl.parse_mode_list("800x480, 800x480;1280x720"),
                         [(800, 480), (1280, 720)])

    def test_parse_target_pixels(self):
        got = rl.parse_target_pixels("800x480=400,1280x720=640")
        self.assertEqual(got[(800, 480)], 400.0)
        self.assertEqual(got[(1280, 720)], 640.0)
        with self.assertRaises(ValueError):
            rl.parse_target_pixels("800x480")


class GeometryTests(unittest.TestCase):
    def test_centered_roi(self):
        self.assertEqual(rl.centered_roi(1280, 720, 400, 300), (440, 210, 400, 300))
        with self.assertRaises(ValueError):
            rl.centered_roi(800, 480, 801, 300)

    def test_scale_and_fov(self):
        scale = rl.px_per_mm(400, 100)
        self.assertEqual(scale, 4.0)
        self.assertEqual(rl.fov_mm(800, scale), 200.0)
        self.assertAlmostEqual(rl.fov_deg(200.0, 100.0), 90.0)

    def test_resize_density(self):
        self.assertAlmostEqual(rl.resized_px_per_mm(4.0, 800, 320), 1.6)
        self.assertAlmostEqual(rl.roi_resized_px_per_mm(4.0, 400, 320), 3.2)
        self.assertEqual(rl.density_gain(800, 400), 2.0)

    def test_defect_pixels(self):
        # 1 mm defect at 4 px/mm, full 800->320: 1.6 input px
        self.assertAlmostEqual(rl.defect_pixels(1.0, 4.0, 800, 320), 1.6)

    def test_model_input_table(self):
        table = rl.model_input_table(4.0, 800, 400, (320, 512))
        self.assertEqual([row["model_input"] for row in table], [320, 512])
        self.assertAlmostEqual(table[0]["full_px_per_mm"], 1.6)
        self.assertAlmostEqual(table[0]["roi_px_per_mm"], 3.2)
        self.assertEqual(table[0]["roi_gain"], 2.0)

    def test_geometry_for_mode(self):
        record = rl.geometry_for_mode(
            "800x480", 400, 100, 400, 300, distance_mm=100, model_inputs=(320,))
        self.assertEqual(record["mode"], "800x480")
        self.assertEqual(record["px_per_mm"], 4.0)
        self.assertEqual(record["fov_mm"], 200.0)
        self.assertAlmostEqual(record["fov_deg"], 90.0)
        self.assertEqual(record["roi"]["width"], 400)
        self.assertEqual(record["model_table"][0]["model_input"], 320)


class RecommendationTests(unittest.TestCase):
    def test_no_measured_rows(self):
        rec = rl.recommendation([{"mode": "800x480", "measured": False}])
        self.assertIsNone(rec["mode"])

    def test_choose_smallest_mode_meeting_floor(self):
        rows = [
            {"mode": "800x480", "image_width": 800, "image_height": 480,
             "measured": True, "fps_30": 30.0, "px_per_mm": 4.0},
            {"mode": "1280x720", "image_width": 1280, "image_height": 720,
             "measured": True, "fps_30": 24.0, "px_per_mm": 6.4},
            {"mode": "1920x1080", "image_width": 1920, "image_height": 1080,
             "measured": True, "fps_30": 12.0, "px_per_mm": 9.6},
        ]
        rec = rl.recommendation(rows, min_fps=15.0, min_input_px_per_mm=1.0)
        self.assertEqual(rec["mode"], "800x480")

    def test_floor_can_force_larger_mode(self):
        rows = [
            {"mode": "800x480", "image_width": 800, "image_height": 480,
             "measured": True, "fps_30": 30.0, "px_per_mm": 0.5},
            {"mode": "1280x720", "image_width": 1280, "image_height": 720,
             "measured": True, "fps_30": 24.0, "px_per_mm": 6.4},
        ]
        rec = rl.recommendation(rows, min_fps=15.0, min_input_px_per_mm=2.0)
        self.assertEqual(rec["mode"], "1280x720")


if __name__ == "__main__":
    unittest.main()