"""Tests for append-only source transition events."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.source_events import SourceEventLog  # noqa: E402


def test_transitions_are_deduplicated(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    log = SourceEventLog(path)
    assert log.update("mqtt", "CONNECTING", "broker") is not None
    assert log.update("mqtt", "CONNECTING", "broker") is None
    assert log.update("mqtt", "CONNECTED", "192.168.43.55") is not None
    assert log.update("mqtt", "DISCONNECTED", "rc=7") is not None
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [r["state"] for r in rows] == ["CONNECTING", "CONNECTED", "DISCONNECTED"]
    assert rows[-1]["detail"] == "rc=7"


def test_recent_is_newest_first(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    log = SourceEventLog(path)
    log.update("serial", "OPEN", "COM16")
    log.update("serial", "DISCONNECTED", "OSError")
    recent = log.recent(limit=10)
    assert recent[0]["state"] == "DISCONNECTED"
    assert recent[1]["state"] == "OPEN"