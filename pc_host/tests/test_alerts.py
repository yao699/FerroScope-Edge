"""Tests for the deterministic PC-host alert engine."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.alerts import AlertEngine  # noqa: E402
from pc_host.app.host import HostFrame  # noqa: E402


def _frame(status: str = "no_detection", score: float | None = None, count: int = 0) -> HostFrame:
    return HostFrame(
        received_at="2026-12-04T10:00:00+08:00",
        raw="{}",
        valid=True,
        message={
            "result": {"status": status, "count": count, "max_score": score},
            "detections": [],
        },
        codes=[],
    )


def test_three_no_detection_frames_emit_one_alert(tmp_path: Path) -> None:
    path = tmp_path / "alerts.jsonl"
    engine = AlertEngine(path, no_detection_n=3, low_confidence_n=99)
    at = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    assert engine.feed(_frame("no_detection"), at) == []
    assert engine.feed(_frame("no_detection"), at + timedelta(seconds=1)) == []
    alerts = engine.feed(_frame("no_detection"), at + timedelta(seconds=2))
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "NO_DETECTION"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["kind"] == "NO_DETECTION"


def test_stale_then_recovered(tmp_path: Path) -> None:
    engine = AlertEngine(tmp_path / "a.jsonl", no_detection_n=99, low_confidence_n=99, stale_after_s=5)
    base = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    assert engine.feed(_frame("ok", 0.9, 1), base) == []
    stale = engine.check_stale(base + timedelta(seconds=6))
    assert stale is not None and stale["kind"] == "SOURCE_STALE"
    recovered = engine.feed(_frame("ok", 0.9, 1), base + timedelta(seconds=7))
    assert len(recovered) == 1
    assert recovered[0]["kind"] == "SOURCE_RECOVERED"


def test_alert_csv_export(tmp_path: Path) -> None:
    engine = AlertEngine(tmp_path / "a.jsonl", no_detection_n=1)
    engine.feed(_frame("no_detection"), datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc))
    out = tmp_path / "alerts.csv"
    assert engine.export_csv(out) == 1
    text = out.read_text(encoding="utf-8-sig")
    assert "NO_DETECTION" in text


def test_low_confidence_resets_on_normal_frame(tmp_path: Path) -> None:
    engine = AlertEngine(tmp_path / "a.jsonl", no_detection_n=99, low_confidence_n=3, low_score=0.25)
    at = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)
    assert engine.feed(_frame("ok", 0.10, 1), at) == []
    assert engine.feed(_frame("ok", 0.10, 1), at + timedelta(seconds=1)) == []
    assert engine.feed(_frame("ok", 0.60, 1), at + timedelta(seconds=2)) == []
    assert engine.feed(_frame("ok", 0.10, 1), at + timedelta(seconds=3)) == []
    assert engine.feed(_frame("ok", 0.10, 1), at + timedelta(seconds=4)) == []
    alerts = engine.feed(_frame("ok", 0.10, 1), at + timedelta(seconds=5))
    assert len(alerts) == 1
    assert alerts[0]["kind"] == "LOW_CONFIDENCE"