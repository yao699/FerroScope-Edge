"""Offline tests for the T36 debounce / one-shot / release-lock state machine.

Run from the repository root:
    python -m unittest discover -s k230/trigger/tests -p "test_*.py" -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import trigger_logic as tl


def feed(machine, samples):
    events = []
    for level, now_ms in samples:
        event = machine.update(level, now_ms)
        if event is not None:
            events.append(event)
    return events


class TriggerConfigTests(unittest.TestCase):
    def test_defaults_are_t35_contract(self):
        trigger = tl.DebouncedTrigger()
        self.assertEqual(trigger.pin, 52)
        self.assertEqual(trigger.edge, "falling")
        self.assertEqual(trigger.debounce_ms, 10)
        self.assertEqual(trigger.release_ms, 20)
        self.assertEqual(trigger.active_level, 0)

    def test_rejects_unsafe_config(self):
        with self.assertRaises(ValueError):
            tl.validate_config(edge="both")
        with self.assertRaises(ValueError):
            tl.validate_config(debounce_ms=-1)
        with self.assertRaises(ValueError):
            tl.validate_config(debounce_ms=4)
        with self.assertRaises(ValueError):
            tl.validate_config(debounce_ms=21)
        with self.assertRaises(ValueError):
            tl.validate_config(release_ms=-1)
        with self.assertRaises(ValueError):
            tl.validate_config(pin=-1)

    def test_release_below_safe_minimum_is_rejected(self):
        # A 0/1 ms release can re-arm on contact bounce and is forbidden.
        for release_ms in (0, 1, 19):
            with self.assertRaises(ValueError):
                tl.validate_config(release_ms=release_ms)
        self.assertTrue(tl.validate_config(release_ms=tl.MIN_RELEASE_MS))

    def test_pin_outside_k230_gpio_range_is_rejected(self):
        for pin in (64, 999):
            with self.assertRaises(ValueError):
                tl.validate_config(pin=pin)
            with self.assertRaises(ValueError):
                tl.validate_pin(pin)
        self.assertTrue(tl.validate_pin(tl.MAX_GPIO))
        self.assertTrue(tl.validate_pin(52))

    def test_rising_edge_is_configurable(self):
        trigger = tl.DebouncedTrigger(pin=47, edge="rising", debounce_ms=10, release_ms=20)
        self.assertEqual(trigger.active_level, 1)
        self.assertIsNone(trigger.update(0, 0))
        self.assertIsNone(trigger.update(1, 1))
        event = trigger.update(1, 11)
        self.assertIsNotNone(event)
        self.assertEqual(event.trigger_id, 1)


class DebounceTests(unittest.TestCase):
    def test_one_occlusion_one_trigger(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        self.assertIsNone(trigger.update(1, 0))
        self.assertIsNone(trigger.update(0, 1))
        self.assertIsNone(trigger.update(0, 10))  # 9 ms stable, not yet
        event = trigger.update(0, 11)             # 10 ms stable
        self.assertIsNotNone(event)
        self.assertEqual(event.trigger_id, 1)
        self.assertEqual(event.edge_ms, 1)
        self.assertEqual(event.timestamp_ms, 11)
        # Holding the beam low must not produce a second event.
        for now_ms in range(12, 200):
            self.assertIsNone(trigger.update(0, now_ms))
        self.assertEqual(trigger.triggered_count, 1)
        self.assertEqual(trigger.state, "active")

    def test_jitter_shorter_than_debounce_is_ignored(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        samples = [
            (1, 0),
            (0, 1),   # first candidate
            (1, 5),   # 4 ms glitch: discard
            (0, 10),  # second candidate
            (1, 15),  # 5 ms glitch: discard
            (0, 20),  # third candidate, stable from here
        ]
        self.assertEqual(feed(trigger, samples), [])
        self.assertIsNone(trigger.update(0, 29))
        event = trigger.update(0, 30)
        self.assertIsNotNone(event)
        self.assertEqual(event.trigger_id, 1)

    def test_release_must_be_stable_before_rearm(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        feed(trigger, [(1, 0), (0, 1), (0, 11)])
        self.assertEqual(trigger.triggered_count, 1)
        # Release for only 10 ms: not enough, and a new low must not trigger.
        feed(trigger, [(1, 100), (1, 110), (0, 111)])
        self.assertEqual(trigger.triggered_count, 1)
        # Stay high for 20 ms: re-arm, then a new 10 ms occlusion triggers.
        feed(trigger, [(1, 120), (1, 140), (0, 141), (0, 151)])
        self.assertEqual(trigger.triggered_count, 2)

    def test_short_release_glitch_does_not_retrigger(self):
        # After trigger 1, a release shorter than release_ms followed by a new
        # occlusion must not create a second event.
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        feed(trigger, [(1, 0), (0, 1), (0, 11)])
        self.assertEqual(trigger.triggered_count, 1)
        self.assertIsNone(trigger.update(1, 20))   # start releasing
        self.assertIsNone(trigger.update(1, 25))   # only 5 ms high
        self.assertIsNone(trigger.update(0, 26))   # re-assert active
        self.assertEqual(trigger.triggered_count, 1)
        # Still inside the same occlusion; no second event.
        self.assertIsNone(trigger.update(0, 40))
        self.assertEqual(trigger.triggered_count, 1)
        # A full 20 ms release and a fresh 10 ms occlusion do trigger again.
        self.assertIsNone(trigger.update(1, 41))
        self.assertIsNone(trigger.update(1, 61))
        self.assertIsNone(trigger.update(0, 62))
        event = trigger.update(0, 72)
        self.assertIsNotNone(event)
        self.assertEqual(event.trigger_id, 2)

    def test_sustained_low_never_repeats(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        feed(trigger, [(1, 0), (0, 1), (0, 11)])
        for now_ms in range(12, 1000):
            trigger.update(0, now_ms)
        self.assertEqual(trigger.triggered_count, 1)

    def test_twenty_consecutive_occlusions(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        now_ms = 0
        trigger.update(1, now_ms)
        now_ms += 1
        for _ in range(20):
            trigger.update(0, now_ms)
            event = trigger.update(0, now_ms + 10)
            self.assertIsNotNone(event)
            now_ms += 10
            trigger.update(1, now_ms)
            trigger.update(1, now_ms + 20)
            now_ms += 20
        self.assertEqual(trigger.triggered_count, 20)
        self.assertEqual(trigger.last_event.trigger_id, 20)

    def test_ticks_wrap_at_2_to_30(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        base = (1 << 30) - 10
        trigger.update(1, base)
        trigger.update(0, (base + 1) & ((1 << 30) - 1))
        # edge at 2**30-9; 10 ms later wraps to tick 1
        event = trigger.update(0, 1)
        self.assertIsNotNone(event)
        self.assertEqual(event.trigger_id, 1)


class TimeoutTests(unittest.TestCase):
    def test_no_trigger_timeout(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        session = tl.TriggerSession(trigger, timeout_ms=100)
        self.assertIsNone(session.poll(1, 0))
        self.assertIsNone(session.poll(1, 50))
        self.assertIsNone(session.poll(1, 99))
        self.assertFalse(session.timed_out)
        self.assertIsNone(session.poll(1, 100))
        self.assertTrue(session.timed_out)
        self.assertEqual(trigger.triggered_count, 0)

    def test_event_wins_over_timeout(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        session = tl.TriggerSession(trigger, timeout_ms=10)
        scope = []
        scope.append(session.poll(0, 0))
        event = session.poll(0, 10)
        self.assertIsNotNone(event)
        self.assertFalse(session.timed_out)

    def test_completed_requires_no_timeout(self):
        self.assertFalse(tl.run_completed(2, True, 1, 0, 0))
        self.assertTrue(tl.run_completed(0, False, 1, 1, 0))
        self.assertFalse(tl.run_completed(0, False, 1, 0, 0))
        self.assertFalse(tl.run_completed(0, False, 1, 1, 1))
        self.assertTrue(tl.run_completed(0, False, 0, 3, 0))


class RecordTests(unittest.TestCase):
    def test_event_record_has_required_fields(self):
        trigger = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
        event = feed(trigger, [(1, 0), (0, 1), (0, 11)])[0]
        record = tl.event_record(
            event,
            12.5,
            True,
            capture_path="/sdcard/trigger/captures/trigger_0001.jpg",
            capture_bytes=1234,
            timestamp_text="2026-11-27 13:00:00",
        )
        for key in (
            "trigger_id",
            "trigger_timestamp",
            "capture_ok",
            "latency_ms",
            "capture_latency_ms",
            "pin",
            "edge",
            "debounce_ms",
            "release_ms",
        ):
            self.assertIn(key, record)
        self.assertEqual(record["trigger_id"], 1)
        self.assertEqual(record["trigger_timestamp"], "2026-11-27 13:00:00")
        self.assertTrue(record["capture_ok"])
        self.assertEqual(record["latency_ms"], 12.5)
        self.assertEqual(record["capture_latency_ms"], 12.5)

    def test_csv_escapes_path_with_comma(self):
        record = {
            "trigger_id": 1,
            "trigger_timestamp": "2026-11-27 13:00:00",
            "capture_path": 'a,"b".jpg',
        }
        row = tl.csv_row(record)
        self.assertIn('"a,""b"".jpg"', row)

    def test_csv_covers_audit_fields(self):
        expected = {
            "task",
            "trigger_id",
            "trigger_timestamp",
            "trigger_ticks_ms",
            "edge_ticks_ms",
            "latency_ms",
            "capture_latency_ms",
            "capture_service_ms",
            "capture_ok",
            "capture_bytes",
            "exposure_us",
            "gain_db",
            "capture_path",
            "pin",
            "edge",
            "debounce_ms",
            "release_ms",
            "sha256",
            "error",
        }
        self.assertTrue(expected.issubset(set(tl.CSV_FIELDS)))
        self.assertEqual(len(tl.CSV_FIELDS), len(set(tl.CSV_FIELDS)))
        header = tl.csv_header().split(",")
        self.assertEqual(header, list(tl.CSV_FIELDS))

    def test_stats_summary(self):
        stats = tl.TriggerStats()
        stats.record(10, True)
        stats.record(20, True)
        stats.record(30, False)
        summary = stats.summary()
        self.assertEqual(summary["triggers"], 3)
        self.assertEqual(summary["captures_ok"], 2)
        self.assertEqual(summary["captures_failed"], 1)
        self.assertEqual(summary["latency_ms_avg"], 20.0)
        self.assertEqual(summary["latency_ms_p95"], 30)
        self.assertEqual(summary["latency_ms_max"], 30)


if __name__ == "__main__":
    unittest.main()