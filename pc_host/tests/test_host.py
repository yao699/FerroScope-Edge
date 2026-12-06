"""Tests for the unified PC host (no hardware required)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.host import HostIngestor, HostStore, get_source_status, set_source_status  # noqa: E402

SAMPLE = ROOT / "pc_host/samples/k230_v4_scratch_v4/t13_20250101_081702_1022887_v1.json"

LEGACY = {
    "run_id": "20250101_000001",
    "trigger_id": 1,
    "status": "no_detection",
    "captures": 1,
    "release_ms": 20,
    "nms": 0.45,
    "detections": [],
}


def test_valid_v1_and_invalid(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db", tmp_path / "host.jsonl")
    ing = HostIngestor(store)
    try:
        assert ing.feed(SAMPLE.read_text(encoding="utf-8")).valid
        assert not ing.feed("not json").valid
        s = store.summary()
        assert s["total"] == 2 and s["valid"] == 1 and s["invalid"] == 1
    finally:
        store.close()


def test_legacy_flat_json_is_adapted(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db")
    ing = HostIngestor(store)
    try:
        frame = ing.feed(json.dumps(LEGACY))
        assert frame.valid, frame.codes
        assert store.summary()["valid"] == 1
    finally:
        store.close()


def test_source_status_roundtrip() -> None:
    set_source_status("serial", "OPEN", "COM16")
    status = get_source_status()
    assert status["name"] == "serial"
    assert status["state"] == "OPEN"
    assert status["detail"] == "COM16"
    assert status["updated"] != "-"


def test_recent_and_summary_filters(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db")
    ing = HostIngestor(store)
    try:
        ing.feed(SAMPLE.read_text(encoding="utf-8"))
        assert len(store.recent(min_score=0.2)) == 1
        assert len(store.recent(min_score=0.9)) == 0
        assert store.summary(min_score=0.9)["total"] == 0
        assert len(store.recent(since="2099-01-01T00:00:00+08:00")) == 0
        assert len(store.recent(status="ok")) == 1
        assert len(store.recent(label="crack")) == 1
        assert len(store.recent(model="t08_full_v4_320_uint8")) == 1
        assert len(store.recent(status="no_detection")) == 0
        assert store.summary(status="ok", label="crack")["total"] == 1
    finally:
        store.close()


def test_latency_fields_and_summary(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db")
    ing = HostIngestor(store)
    try:
        assert ing.feed(SAMPLE.read_text(encoding="utf-8")).valid
        row = store.recent(limit=1)[0]
        assert row["inference_ms"] == 19.0
        assert row["total_ms"] is not None
        assert row["capture_latency_ms"] is not None
        latency = store.summary()["latency"]
        assert latency["p50_inference_ms"] == 19.0
        assert latency["p95_inference_ms"] == 19.0
    finally:
        store.close()


def test_duplicate_message_id_is_dropped_and_counted(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db", tmp_path / "host.jsonl")
    ing = HostIngestor(store)
    try:
        raw = SAMPLE.read_text(encoding="utf-8")
        assert ing.feed(raw).valid
        assert ing.feed(raw).valid
        summary = store.summary()
        assert summary["total"] == 1
        assert summary["valid"] == 1
        assert summary["duplicates"] == 1
        assert len(store.recent()) == 1
    finally:
        store.close()


def test_performance_uses_real_timestamps(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db")
    ing = HostIngestor(store)
    try:
        raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
        now = datetime.now().astimezone()
        first = dict(raw)
        first["message_id"] = "k230-lp4-01:20250101_000010:1"
        second = dict(raw)
        second["message_id"] = "k230-lp4-01:20250101_000011:1"
        ing.feed(json.dumps(first), (now - timedelta(seconds=10)).isoformat(timespec="seconds"))
        ing.feed(json.dumps(second), now.isoformat(timespec="seconds"))
        perf = store.performance(1)
        assert perf["frames"] == 2
        assert perf["fps"] > 0
        assert perf["interval_ms"]["p50"] == 10000.0
        assert perf["inference_ms"]["p50"] == 19.0
    finally:
        store.close()


def test_export_csv(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "host.db")
    ing = HostIngestor(store)
    try:
        ing.feed(SAMPLE.read_text(encoding="utf-8"))
        out = tmp_path / "out.csv"
        assert store.export_csv(out) == 1
        assert out.read_text(encoding="utf-8-sig").startswith("received_at,")
    finally:
        store.close()