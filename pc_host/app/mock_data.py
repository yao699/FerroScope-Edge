"""Mock detection-result loading and filtering for the PC host UI prototype (T50).

MOCK ONLY
=========
Every record in ``pc_host/samples/mock_results.jsonl`` is synthetic and was
written by hand for UI development. It is NOT produced by the K230 pipeline,
NOT captured from a product, and must never be presented as a real detection.

Field set follows the trigger metadata agreed in DECISIONS D-007
(``trigger_id`` / ``trigger_timestamp`` / ``capture_latency_ms``) plus the
``image`` / ``class`` / ``confidence`` / ``bbox`` fields needed by the UI.

Scope of this module: load JSONL -> validate -> filter -> aggregate stats.
No serial port, MQTT, camera or inference code lives here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "image",
    "class",
    "confidence",
    "bbox",
    "trigger_id",
    "trigger_timestamp",
    "capture_latency_ms",
    "mock_only",
)
CLASSES = ("scratch", "dent", "crack", "stain", "good")
DEFECT_CLASSES = CLASSES[:-1]
DEFAULT_DATA_PATH = Path(__file__).resolve().parents[1] / "samples" / "mock_results.jsonl"


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_record(record: Any, where: str = "<record>") -> None:
    """Raise ``ValueError`` when a record does not match the mock schema."""
    if not isinstance(record, dict):
        raise ValueError(f"{where}: record is not a JSON object")

    missing = [field for field in REQUIRED_FIELDS if field not in record]
    if missing:
        raise ValueError(f"{where}: missing field(s): {', '.join(missing)}")

    label = record["class"]
    if label not in CLASSES:
        raise ValueError(f"{where}: unknown class {label!r} (allowed: {', '.join(CLASSES)})")

    confidence = record["confidence"]
    if not _is_number(confidence) or not 0.0 <= float(confidence) <= 1.0:
        raise ValueError(f"{where}: confidence must be a number in [0, 1], got {confidence!r}")

    bbox = record["bbox"]
    if not isinstance(bbox, list) or len(bbox) not in (0, 4):
        raise ValueError(f"{where}: bbox must be [] or [x1, y1, x2, y2], got {bbox!r}")
    if bbox and not all(_is_number(value) for value in bbox):
        raise ValueError(f"{where}: bbox values must be numbers, got {bbox!r}")
    if label == "good" and bbox:
        raise ValueError(f"{where}: class 'good' must not carry a bbox")
    if label != "good" and not bbox:
        raise ValueError(f"{where}: defect class {label!r} must carry a bbox")

    if not isinstance(record["image"], str) or not record["image"]:
        raise ValueError(f"{where}: image must be a non-empty string")
    if not isinstance(record["trigger_id"], str) or not record["trigger_id"]:
        raise ValueError(f"{where}: trigger_id must be a non-empty string")
    if not isinstance(record["trigger_timestamp"], str) or not record["trigger_timestamp"]:
        raise ValueError(f"{where}: trigger_timestamp must be a non-empty string")
    if not _is_number(record["capture_latency_ms"]) or record["capture_latency_ms"] < 0:
        raise ValueError(f"{where}: capture_latency_ms must be a non-negative number")
    if record["mock_only"] is not True:
        raise ValueError(f"{where}: mock_only must be true (this dataset is MOCK ONLY)")


def load_mock_results(path: Path | str | None = None) -> list[dict[str, Any]]:
    """Read and validate a JSONL mock dataset; raises ``ValueError``/``FileNotFoundError``."""
    data_path = Path(path) if path is not None else DEFAULT_DATA_PATH
    rows: list[dict[str, Any]] = []
    with data_path.open("r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                record = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{data_path}:{lineno}: invalid JSON ({exc.msg})") from exc
            validate_record(record, where=f"{data_path}:{lineno}")
            rows.append(record)
    if not rows:
        raise ValueError(f"{data_path}: no mock records found")
    return rows


def filter_results(
    rows: list[dict[str, Any]],
    class_filter: str | None = None,
    min_confidence: float = 0.0,
) -> list[dict[str, Any]]:
    """Filter by class (``ALL`` or a known class) and minimum confidence.

    The threshold is compared against each row's ``confidence``. ``good`` rows
    carry ``confidence = 0.0`` (no defect detected), so any positive threshold
    hides them; that is intentional - the slider filters defect detections.
    """
    label = (class_filter or "ALL").strip()
    if label.upper() != "ALL" and label not in CLASSES:
        raise ValueError(f"unknown class filter {class_filter!r}")
    threshold = float(min_confidence)
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"min_confidence must be in [0, 1], got {min_confidence!r}")

    return [
        row
        for row in rows
        if (label.upper() == "ALL" or row["class"] == label)
        and float(row["confidence"]) >= threshold
    ]


def compute_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate counts and capture-latency figures for the status bar."""
    per_class = {name: 0 for name in CLASSES}
    latencies: list[float] = []
    for row in rows:
        per_class[row["class"]] += 1
        latencies.append(float(row["capture_latency_ms"]))
    total = len(rows)
    return {
        "total": total,
        "per_class": per_class,
        "defects": total - per_class["good"],
        "latency_avg_ms": round(sum(latencies) / total, 1) if total else 0.0,
        "latency_min_ms": min(latencies) if latencies else None,
        "latency_max_ms": max(latencies) if latencies else None,
    }


def format_bbox(bbox: list[Any] | None) -> str:
    if not bbox:
        return "[]"
    return "[" + ", ".join(f"{float(value):.0f}" for value in bbox) + "]"


def format_confidence(confidence: float) -> str:
    return f"{float(confidence):.2f}"


def format_stats(stats: dict[str, Any]) -> str:
    """One-line ASCII summary used by the headless mode and the status bar."""
    per_class = " ".join(f"{name}={count}" for name, count in stats["per_class"].items())
    latency = (
        f"latency_ms avg={stats['latency_avg_ms']} "
        f"min={stats['latency_min_ms']} max={stats['latency_max_ms']}"
    )
    return f"total={stats['total']} defects={stats['defects']} | {per_class} | {latency}"