"""Tests for pre-demo checks and non-destructive state archiving."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pc_host.app.archive_state import archive  # noqa: E402
from pc_host.app.preflight import _disk_check, _tcp_check, _writable_check, render_markdown  # noqa: E402


def test_writable_and_disk_checks(tmp_path: Path) -> None:
    assert _writable_check(tmp_path / "host.db")["ok"]
    assert _disk_check(tmp_path)["ok"]


def test_tcp_check_reports_closed_port() -> None:
    result = _tcp_check("127.0.0.1", 9, timeout=0.2)
    assert result["ok"] is False
    assert "unreachable" in result["detail"]


def test_preflight_markdown() -> None:
    report = {
        "ok": True,
        "generated_at": "2026-12-04T00:00:00+08:00",
        "checks": [{"name": "x", "ok": True, "critical": True, "detail": "ok"}],
    }
    text = render_markdown(report)
    assert "PASS" in text and "| x | YES |" in text


def test_archive_copies_and_verifies(tmp_path: Path) -> None:
    src = tmp_path / "host.jsonl"
    src.write_text('{"a":1}\n', encoding="utf-8")
    out = tmp_path / "archive"
    report = archive([src, tmp_path / "missing.jsonl"], out)
    assert report["files"][0]["ok"] is True
    assert report["files"][1]["ok"] is False
    assert src.exists()
    manifest = json.loads(Path(report["manifest"]).read_text(encoding="utf-8"))
    assert len(manifest["files"]) == 2