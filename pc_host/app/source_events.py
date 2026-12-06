"""Append-only source state events (connect / disconnect / stopped)."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class SourceEventLog:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._last: tuple[str, str] | None = None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def update(self, name: str, state: str, detail: str = "", at: str | None = None) -> dict | None:
        """Record a transition; duplicate consecutive states are ignored."""
        key = (str(name), str(state))
        with self._lock:
            if self._last == key:
                return None
            self._last = key
            event = {
                "at": at or _now(),
                "source": str(name),
                "state": str(state),
                "detail": str(detail),
            }
            if self.path:
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            return event

    def recent(self, limit: int = 200) -> list[dict]:
        if not self.path or not self.path.exists():
            return []
        rows: list[dict] = []
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        except OSError:
            return []
        return rows[-max(1, int(limit)):][::-1]