"""Tests for the Markdown run summary."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.alerts import AlertEngine  # noqa: E402
from pc_host.app.host import HostIngestor, HostStore  # noqa: E402
from pc_host.app.report import build_report  # noqa: E402
from pc_host.app.source_events import SourceEventLog  # noqa: E402

SAMPLE = ROOT / "pc_host/samples/k230_v4_scratch_v4/t13_20250101_081702_1022887_v1.json"


def test_report_has_all_sections(tmp_path: Path) -> None:
    store = HostStore(tmp_path / "h.db", tmp_path / "h.jsonl")
    try:
        ing = HostIngestor(store, AlertEngine(tmp_path / "a.jsonl", no_detection_n=1))
        ing.feed(SAMPLE.read_text(encoding="utf-8"))
        log = SourceEventLog(tmp_path / "s.jsonl")
        log.update("mqtt", "CONNECTED", "local")
        text = build_report(store, ing.alert_engine, log)
        assert "# PC 上位机运行摘要" in text
        assert "## 帧统计" in text
        assert "## 告警" in text
        assert "## 来源事件" in text
        assert "有效帧" in text
    finally:
        store.close()