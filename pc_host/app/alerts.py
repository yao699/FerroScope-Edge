"""Small, deterministic alert engine for the PC host mainline.

Rules are intentionally simple and explainable:
  * NO_DETECTION: N consecutive valid frames with status=no_detection;
  * LOW_CONFIDENCE: M consecutive frames whose max score is below a threshold;
  * SOURCE_STALE: no valid frame for G seconds while a source is connected.

Alerts are append-only JSONL.  The engine never raises into the ingest path.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AlertEngine:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        no_detection_n: int = 3,
        low_confidence_n: int = 3,
        low_score: float = 0.25,
        stale_after_s: float = 15.0,
        cooldown_s: float = 30.0,
    ) -> None:
        self.path = Path(path) if path else None
        self.no_detection_n = max(1, int(no_detection_n))
        self.low_confidence_n = max(1, int(low_confidence_n))
        self.low_score = float(low_score)
        self.stale_after_s = float(stale_after_s)
        self.cooldown_s = float(cooldown_s)
        self._no_det = 0
        self._low = 0
        self._last_frame_at: datetime | None = None
        self._stale = False
        self._last_emit: dict[str, datetime] = {}
        self.last: dict | None = None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def configure(
        self,
        *,
        no_detection_n: int | None = None,
        low_confidence_n: int | None = None,
        low_score: float | None = None,
        stale_after_s: float | None = None,
        cooldown_s: float | None = None,
    ) -> None:
        """Update thresholds from the web settings page and reset counters."""
        if no_detection_n is not None:
            self.no_detection_n = max(1, int(no_detection_n))
        if low_confidence_n is not None:
            self.low_confidence_n = max(1, int(low_confidence_n))
        if low_score is not None:
            self.low_score = min(1.0, max(0.0, float(low_score)))
        if stale_after_s is not None:
            self.stale_after_s = max(1.0, float(stale_after_s))
        if cooldown_s is not None:
            self.cooldown_s = max(0.0, float(cooldown_s))
        self._no_det = 0
        self._low = 0
        self._stale = False

    def _emit(self, kind: str, severity: str, detail: str, at: datetime) -> dict | None:
        previous = self._last_emit.get(kind)
        if previous and (at - previous).total_seconds() < self.cooldown_s:
            return None
        self._last_emit[kind] = at
        alert = {
            "at": at.astimezone().isoformat(timespec="milliseconds"),
            "kind": kind,
            "severity": severity,
            "detail": detail,
        }
        self.last = alert
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(alert, ensure_ascii=False) + "\n")
        return alert

    def feed(self, frame, at: datetime | None = None) -> list[dict]:
        """Evaluate one host frame; returns alerts emitted (usually [])."""
        if not getattr(frame, "valid", False):
            return []
        at = at or _now()
        self._last_frame_at = at
        alerts: list[dict] = []
        if self._stale:
            self._stale = False
            recovered = self._emit(
                "SOURCE_RECOVERED",
                "info",
                "valid frame received after stale interval",
                at,
            )
            if recovered:
                alerts.append(recovered)
        msg = getattr(frame, "message", None) or {}
        result = msg.get("result") or {}
        status = str(result.get("status", ""))
        count = result.get("count")
        score = result.get("max_score")

        if status == "no_detection" or count == 0:
            self._no_det += 1
        else:
            self._no_det = 0
        if self._no_det >= self.no_detection_n:
            a = self._emit(
                "NO_DETECTION",
                "warning",
                f"{self._no_det} consecutive frames with no detection",
                at,
            )
            if a:
                alerts.append(a)

        try:
            low = score is not None and float(score) < self.low_score and int(count or 0) > 0
        except (TypeError, ValueError):
            low = False
        if low:
            self._low += 1
        else:
            self._low = 0
        if self._low >= self.low_confidence_n:
            a = self._emit(
                "LOW_CONFIDENCE",
                "warning",
                f"{self._low} consecutive frames with max_score < {self.low_score}",
                at,
            )
            if a:
                alerts.append(a)
        return alerts

    def recent(self, limit: int = 200) -> list[dict]:
        """Return newest-first alerts from the JSONL sink (best effort)."""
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

    def export_csv(self, path: str | Path, limit: int = 100000) -> int:
        import csv
        rows = self.recent(limit=limit)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = ["at", "kind", "severity", "detail"]
        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({k: row.get(k, "") for k in fields})
        return len(rows)

    def check_stale(self, at: datetime | None = None) -> dict | None:
        """Call periodically; emits one SOURCE_STALE alert per outage window."""
        if self._last_frame_at is None:
            return None
        at = at or _now()
        if (at - self._last_frame_at).total_seconds() < self.stale_after_s:
            return None
        self._stale = True
        return self._emit(
            "SOURCE_STALE",
            "error",
            f"no valid frame for >= {self.stale_after_s:.0f}s",
            at,
        )