"""Unified PC host entry for the industrial-vision project.

Mainline responsibilities:
  * accept K230 ``k230.detection.v1`` frames from replay / serial / MQTT;
  * validate every frame before storing it;
  * persist to SQLite and append-only JSONL;
  * show recent frames, per-class/status counts, and export CSV.

The host is deliberately model-agnostic.  It does not run YOLO and does not
compare v4/v9; the model name is just a field in the incoming message.
"""

from __future__ import annotations

import argparse
import csv
import json
import queue
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pc_host.protocol.k230_detection import MAX_FRAME_BYTES, adapt_t13, validate_json  # noqa: E402
from pc_host.app.alerts import AlertEngine  # noqa: E402
from pc_host.app.source_events import SourceEventLog  # noqa: E402


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


_SOURCE_LOCK = threading.Lock()
_SOURCE_STATUS: dict[str, str] = {"name": "-", "state": "IDLE", "detail": "", "updated": "-"}
_SOURCE_EVENT_LOG: SourceEventLog | None = None


def configure_source_events(path: str | Path | None) -> None:
    global _SOURCE_EVENT_LOG
    _SOURCE_EVENT_LOG = SourceEventLog(path) if path else None


def set_source_status(name: str, state: str, detail: str = "") -> None:
    with _SOURCE_LOCK:
        _SOURCE_STATUS.update(
            name=name, state=state, detail=detail, updated=now_iso()
        )
        event_log = _SOURCE_EVENT_LOG
    if event_log is not None:
        event_log.update(name, state, detail)


def get_source_status() -> dict[str, str]:
    with _SOURCE_LOCK:
        return dict(_SOURCE_STATUS)


@dataclass
class HostFrame:
    received_at: str
    raw: str
    valid: bool
    message: dict | None
    codes: list[str]
    alerts: list[dict] = field(default_factory=list)

    @property
    def status(self) -> str:
        return str((self.message or {}).get("result", {}).get("status", "-"))

    @property
    def labels(self) -> str:
        dets = (self.message or {}).get("detections") or []
        return ",".join(str(d.get("label", "?")) for d in dets) or "-"

    @property
    def max_score(self) -> float | None:
        return (self.message or {}).get("result", {}).get("max_score")

    @property
    def inference_ms(self) -> float | None:
        value = ((self.message or {}).get("timing_ms") or {}).get("inference")
        return float(value) if value is not None else None

    @property
    def total_ms(self) -> float | None:
        value = ((self.message or {}).get("timing_ms") or {}).get("total")
        return float(value) if value is not None else None

    @property
    def capture_latency_ms(self) -> float | None:
        value = ((self.message or {}).get("capture") or {}).get("capture_latency_ms")
        return float(value) if value is not None else None

    @property
    def message_id(self) -> str:
        return str((self.message or {}).get("message_id", "-"))


class HostStore:
    """SQLite + JSONL sink.  One writer lock keeps MQTT/serial callbacks safe."""

    def __init__(self, db_path: Path | str, jsonl_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = Path(jsonl_path) if jsonl_path else None
        if self.jsonl_path:
            self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS frames (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                received_at TEXT NOT NULL,
                message_id TEXT,
                status TEXT,
                count INTEGER,
                labels TEXT,
                max_score REAL,
                inference_ms REAL,
                total_ms REAL,
                capture_latency_ms REAL,
                trigger_id INTEGER,
                trigger_timestamp TEXT,
                device_id TEXT,
                model TEXT,
                valid INTEGER NOT NULL,
                codes TEXT,
                raw TEXT
            )"""
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_frames_received ON frames(received_at)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_frames_status ON frames(status)")
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS host_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )"""
        )
        self._ensure_columns()
        self._dedupe_existing()
        self.conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_frames_message_id ON frames(message_id)"
        )
        self.conn.commit()
        self._jsonl = self.jsonl_path.open("a", encoding="utf-8", newline="\n") if self.jsonl_path else None

    def _ensure_columns(self) -> None:
        existing = {row[1] for row in self.conn.execute("PRAGMA table_info(frames)")}
        for name, ddl in (
            ("inference_ms", "ALTER TABLE frames ADD COLUMN inference_ms REAL"),
            ("total_ms", "ALTER TABLE frames ADD COLUMN total_ms REAL"),
            ("capture_latency_ms", "ALTER TABLE frames ADD COLUMN capture_latency_ms REAL"),
        ):
            if name not in existing:
                self.conn.execute(ddl)

    def _dedupe_existing(self) -> None:
        """Keep one row per non-null message_id, then add the unique index.

        Older builds had no unique constraint.  Existing duplicates are removed
        before the index is created; the surviving row is the newest copy.
        """
        try:
            cur = self.conn.execute(
                """DELETE FROM frames
                   WHERE message_id IS NOT NULL
                     AND id NOT IN (
                         SELECT MAX(id) FROM frames
                         WHERE message_id IS NOT NULL
                         GROUP BY message_id
                     )"""
            )
            if cur.rowcount:
                self._bump_duplicate(cur.rowcount)
        except sqlite3.OperationalError:
            # Very old schema may not have message_id; _ensure_columns covers
            # other columns but not this case, so leave it alone if absent.
            return

    def _duplicate_count(self) -> int:
        row = self.conn.execute(
            "SELECT value FROM host_meta WHERE key='duplicate_deliveries'"
        ).fetchone()
        try:
            return int(row[0]) if row else 0
        except (TypeError, ValueError):
            return 0

    def _bump_duplicate(self, count: int = 1) -> None:
        row = self.conn.execute(
            "SELECT value FROM host_meta WHERE key='duplicate_deliveries'"
        ).fetchone()
        if row:
            self.conn.execute(
                "UPDATE host_meta SET value=CAST(CAST(value AS INTEGER)+? AS TEXT) "
                "WHERE key='duplicate_deliveries'",
                (int(count),),
            )
        else:
            self.conn.execute(
                "INSERT INTO host_meta(key,value) VALUES('duplicate_deliveries',?)",
                (str(int(count)),),
            )

    def close(self) -> None:
        with self._lock:
            if self._jsonl:
                self._jsonl.close()
                self._jsonl = None
            self.conn.close()

    def add(self, frame: HostFrame) -> bool:
        """Persist one frame.  Returns False when message_id was already stored."""
        msg = frame.message or {}
        result = msg.get("result") or {}
        capture = msg.get("capture") or {}
        with self._lock:
            try:
                self.conn.execute(
                    """INSERT INTO frames
                       (received_at, message_id, status, count, labels, max_score,
                        inference_ms, total_ms, capture_latency_ms,
                        trigger_id, trigger_timestamp, device_id, model, valid, codes, raw)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        frame.received_at,
                        msg.get("message_id"),
                        result.get("status"),
                        result.get("count"),
                        frame.labels,
                        frame.max_score,
                        frame.inference_ms,
                        frame.total_ms,
                        frame.capture_latency_ms,
                        capture.get("trigger_id"),
                        capture.get("trigger_timestamp"),
                        (msg.get("device") or {}).get("device_id"),
                        (msg.get("model") or {}).get("name"),
                        1 if frame.valid else 0,
                        ",".join(frame.codes),
                        frame.raw,
                    ),
                )
            except sqlite3.IntegrityError:
                self._bump_duplicate()
                self.conn.commit()
                return False
            self.conn.commit()
            if self._jsonl:
                self._jsonl.write(json.dumps(
                    {"received_at": frame.received_at, "valid": frame.valid,
                     "codes": frame.codes, "message": frame.message, "raw": frame.raw},
                    ensure_ascii=False,
                ) + "\n")
                self._jsonl.flush()
            return True

    @staticmethod
    def _where(min_score: float | None, since: str | None, *,
               status: str | None = None, label: str | None = None,
               model: str | None = None, q: str | None = None) -> tuple[str, list]:
        clauses: list[str] = []
        args: list = []
        if min_score is not None:
            clauses.append("max_score >= ?")
            args.append(float(min_score))
        if since:
            clauses.append("received_at >= ?")
            args.append(since)
        if status:
            clauses.append("status = ?")
            args.append(status)
        if label:
            clauses.append("labels LIKE ?")
            args.append(f"%{label}%")
        if model:
            clauses.append("model = ?")
            args.append(model)
        if q:
            clauses.append(
                "(message_id LIKE ? OR labels LIKE ? OR model LIKE ? OR codes LIKE ?)"
            )
            like = f"%{q}%"
            args.extend([like, like, like, like])
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", args

    def recent(self, limit: int = 200, min_score: float | None = None,
               since: str | None = None, *, status: str | None = None,
               label: str | None = None, model: str | None = None,
               q: str | None = None, offset: int = 0) -> list[dict]:
        where, args = self._where(min_score, since, status=status, label=label,
                                  model=model, q=q)
        with self._lock:
            cur = self.conn.execute(
                "SELECT received_at,status,labels,max_score,trigger_id,message_id,valid,codes,model,"
                "inference_ms,total_ms,capture_latency_ms "
                "FROM frames" + where + " ORDER BY id DESC LIMIT ? OFFSET ?",
                (*args, limit, offset),
            )
            rows = cur.fetchall()
        return [
            {"received_at": r[0], "status": r[1], "labels": r[2], "max_score": r[3],
             "trigger_id": r[4], "message_id": r[5], "valid": bool(r[6]), "codes": r[7],
             "model": r[8], "inference_ms": r[9], "total_ms": r[10],
             "capture_latency_ms": r[11]}
            for r in rows
        ]

    def get(self, message_id: str) -> dict | None:
        """Return one frame including its original JSON payload."""
        with self._lock:
            row = self.conn.execute(
                "SELECT received_at,status,labels,max_score,trigger_id,message_id,valid,codes,"
                "model,inference_ms,total_ms,capture_latency_ms,raw "
                "FROM frames WHERE message_id = ? ORDER BY id DESC LIMIT 1",
                (message_id,),
            ).fetchone()
        if not row:
            return None
        item = {
            "received_at": row[0], "status": row[1], "labels": row[2],
            "max_score": row[3], "trigger_id": row[4], "message_id": row[5],
            "valid": bool(row[6]), "codes": row[7], "model": row[8],
            "inference_ms": row[9], "total_ms": row[10],
            "capture_latency_ms": row[11],
        }
        raw = row[12]
        try:
            item["message"] = json.loads(raw) if raw else None
        except (TypeError, ValueError):
            item["message"] = None
        item["raw"] = raw
        return item

    def hourly(self, hours: int = 24) -> list[dict]:
        """Aggregate frames per hour for the recent window (oldest first)."""
        hours = max(1, min(int(hours), 24 * 14))
        since = (datetime.now().astimezone() - timedelta(hours=hours)).isoformat(
            timespec="seconds")
        with self._lock:
            rows = self.conn.execute(
                "SELECT substr(received_at, 1, 13) AS hour, COUNT(*), "
                "SUM(valid), SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) "
                "FROM frames WHERE received_at >= ? "
                "GROUP BY hour ORDER BY hour ASC",
                (since,),
            ).fetchall()
        return [
            {"hour": r[0], "total": r[1], "valid": r[2] or 0, "ok": r[3] or 0}
            for r in rows
        ]

    def performance(self, hours: int = 24) -> dict:
        """Real measured throughput/latency from stored frames.

        No simulated values: fps and intervals are computed from the actual
        ``received_at`` timestamps in the selected window.
        """
        hours = max(1, min(int(hours), 24 * 14))
        since = (datetime.now().astimezone() - timedelta(hours=hours)).isoformat(
            timespec="seconds")
        with self._lock:
            rows = self.conn.execute(
                "SELECT received_at, inference_ms, total_ms, capture_latency_ms, "
                "status, valid FROM frames WHERE received_at >= ? ORDER BY received_at ASC",
                (since,),
            ).fetchall()

        def pct(values: list[float], q: float) -> float | None:
            if not values:
                return None
            ordered = sorted(values)
            idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
            return round(ordered[idx], 3)

        valid_times: list[datetime] = []
        inference: list[float] = []
        total: list[float] = []
        capture: list[float] = []
        status_counts: dict[str, int] = {}
        for received_at, infer_ms, total_ms, capture_ms, status, valid in rows:
            try:
                ts = datetime.fromisoformat(str(received_at))
            except ValueError:
                continue
            if valid:
                valid_times.append(ts)
            if status is not None:
                status_counts[str(status)] = status_counts.get(str(status), 0) + 1
            if infer_ms is not None:
                inference.append(float(infer_ms))
            if total_ms is not None:
                total.append(float(total_ms))
            if capture_ms is not None:
                capture.append(float(capture_ms))

        span_s = 0.0
        fps = 0.0
        intervals_ms: list[float] = []
        if len(valid_times) >= 2:
            span_s = max(0.0, (valid_times[-1] - valid_times[0]).total_seconds())
            if span_s > 0:
                fps = (len(valid_times) - 1) / span_s
            intervals_ms = [
                (b - a).total_seconds() * 1000.0
                for a, b in zip(valid_times, valid_times[1:])
            ]

        return {
            "hours": hours,
            "since": since,
            "frames": len(rows),
            "valid": len(valid_times),
            "span_s": round(span_s, 3),
            "fps": round(fps, 3),
            "interval_ms": {"p50": pct(intervals_ms, 0.50),
                            "p95": pct(intervals_ms, 0.95)},
            "inference_ms": {"p50": pct(inference, 0.50),
                             "p95": pct(inference, 0.95)},
            "total_ms": {"p50": pct(total, 0.50),
                        "p95": pct(total, 0.95)},
            "capture_latency_ms": {"p50": pct(capture, 0.50),
                                   "p95": pct(capture, 0.95)},
            "status": status_counts,
        }

    def summary(self, min_score: float | None = None, since: str | None = None, *,
                status: str | None = None, label: str | None = None,
                model: str | None = None, q: str | None = None) -> dict:
        where, args = self._where(min_score, since, status=status, label=label,
                                  model=model, q=q)
        with self._lock:
            total = self.conn.execute(
                "SELECT COUNT(*) FROM frames" + where, args).fetchone()[0]
            valid = self.conn.execute(
                "SELECT COUNT(*) FROM frames" + where + (" AND " if where else " WHERE ")
                + "valid=1", args).fetchone()[0]
            by_status = dict(self.conn.execute(
                "SELECT status, COUNT(*) FROM frames" + where
                + (" AND " if where else " WHERE ") + "valid=1 GROUP BY status",
                args).fetchall())
            by_label = dict(self.conn.execute(
                "SELECT labels, COUNT(*) FROM frames" + where
                + (" AND " if where else " WHERE ") + "valid=1 GROUP BY labels",
                args).fetchall())
            latency_rows = self.conn.execute(
                "SELECT inference_ms, total_ms FROM frames" + where
                + (" AND " if where else " WHERE ")
                + "valid=1 AND inference_ms IS NOT NULL",
                args).fetchall()
        latency: dict[str, float | None] = {"p50_inference_ms": None, "p95_inference_ms": None,
                                             "p50_total_ms": None, "p95_total_ms": None}
        if latency_rows:
            def pct(values: list[float], q: float) -> float:
                ordered = sorted(values)
                if not ordered:
                    return 0.0
                idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
                return round(ordered[idx], 3)
            latency = {
                "p50_inference_ms": pct([r[0] for r in latency_rows], 0.50),
                "p95_inference_ms": pct([r[0] for r in latency_rows], 0.95),
                "p50_total_ms": pct([r[1] for r in latency_rows if r[1] is not None], 0.50),
                "p95_total_ms": pct([r[1] for r in latency_rows if r[1] is not None], 0.95),
            }
        return {"total": total, "valid": valid, "invalid": total - valid,
                "duplicates": self._duplicate_count(),
                "status": by_status, "labels": by_label, "latency": latency}

    def export_csv(self, path: Path | str, min_score: float | None = None,
                   since: str | None = None, *, status: str | None = None,
                   label: str | None = None, model: str | None = None) -> int:
        rows = self.recent(limit=1_000_000, min_score=min_score, since=since,
                           status=status, label=label, model=model)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [])
            if rows:
                writer.writeheader()
                writer.writerows(rows)
        return len(rows)


class HostIngestor:
    def __init__(self, store: HostStore, alert_engine: AlertEngine | None = None) -> None:
        self.store = store
        self.alert_engine = alert_engine
        self.frames: list[HostFrame] = []
        self.invalid = 0

    def feed(self, raw: bytes | str, received_at: str | None = None) -> HostFrame:
        if isinstance(raw, bytes):
            raw_text = raw.decode("utf-8", errors="replace")
        else:
            raw_text = raw
        raw_text = raw_text.strip()
        # K230 T13 also writes a flat legacy JSON next to the v1 JSON.
        # Accept it explicitly instead of silently rejecting a real device file.
        try:
            obj = json.loads(raw_text)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict) and "schema" not in obj and "run_id" in obj:
            try:
                raw_text = json.dumps(adapt_t13(obj), ensure_ascii=False)
            except Exception:
                pass
        result = validate_json(raw_text)
        if result.ok and result.data is not None:
            frame = HostFrame(received_at or now_iso(), raw_text, True, result.data, [])
        else:
            codes = [i.code for i in result.issues]
            frame = HostFrame(received_at or now_iso(), raw_text, False, None, codes)
            self.invalid += 1
        if not self.store.add(frame):
            # MQTT QoS1 may deliver the same message_id twice.  Keep the
            # original row and do not re-run alerts / in-memory counters.
            return frame
        if self.alert_engine is not None:
            frame.alerts = self.alert_engine.feed(frame)
        self.frames.append(frame)
        return frame


def _raw_from_replay_line(line: str) -> str:
    line = line.strip().lstrip("\ufeff")
    if not line:
        return ""
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return line
    if isinstance(obj, dict):
        if isinstance(obj.get("message"), dict):
            return json.dumps(obj["message"], ensure_ascii=False)
        if isinstance(obj.get("raw"), str):
            return obj["raw"]
    return line


def run_replay(path: Path | str, ingestor: HostIngestor, *, limit: int | None = None,
               headless: bool = False) -> list[HostFrame]:
    frames: list[HostFrame] = []
    with Path(path).open("r", encoding="utf-8-sig", errors="replace") as fh:
        for line in fh:
            raw = _raw_from_replay_line(line)
            if not raw:
                continue
            frames.append(ingestor.feed(raw))
            if limit and len(frames) >= limit:
                break
    if headless:
        for i, f in enumerate(frames, 1):
            if f.valid:
                print(f"FRAME {i} valid=True status={f.status} labels={f.labels} "
                      f"score={f.max_score} message_id={f.message_id}")
                for alert in f.alerts:
                    print("ALERT " + json.dumps(alert, ensure_ascii=False), flush=True)
            else:
                print(f"FRAME {i} valid=False codes={','.join(f.codes)} raw={f.raw[:80]!r}")
        print("SUMMARY " + json.dumps(ingestor.store.summary(), ensure_ascii=False))
    return frames


def run_serial(port: str, ingestor: HostIngestor, *, baud: int = 115200,
               duration: float = 0, headless: bool = True) -> None:
    try:
        import serial
    except ImportError:
        raise SystemExit("ERROR: pyserial not installed (python -m pip install pyserial)")
    from pc_host.app.serial_ingest import FrameSplitter

    deadline = time.monotonic() + duration if duration else None
    splitter = FrameSplitter()
    while True:
        if deadline and time.monotonic() >= deadline:
            break
        try:
            with serial.Serial(port, baudrate=baud, timeout=0.2) as ser:
                print(f"SERIAL_OPEN {port} baud={baud}", flush=True)
                set_source_status("serial", "OPEN", f"{port} @ {baud}")
                while True:
                    if deadline and time.monotonic() >= deadline:
                        return
                    chunk = ser.read(4096)
                    if chunk:
                        for raw in splitter.feed(chunk):
                            frame = ingestor.feed(raw)
                            if headless:
                                print(f"FRAME valid={frame.valid} status={frame.status} "
                                      f"labels={frame.labels} score={frame.max_score}", flush=True)
                                for alert in frame.alerts:
                                    print("ALERT " + json.dumps(alert, ensure_ascii=False), flush=True)
        except (OSError, serial.SerialException) as exc:
            print(f"SERIAL_DISCONNECT {type(exc).__name__}: {exc}", flush=True)
            set_source_status("serial", "DISCONNECTED", f"{type(exc).__name__}: {exc}")
            time.sleep(1.0)


def run_mqtt(broker: str, topic: str, ingestor: HostIngestor, *,
             port: int = 1883, duration: float = 0, headless: bool = True) -> None:
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise SystemExit("ERROR: paho-mqtt not installed (python -m pip install paho-mqtt)")

    def on_connect(client, userdata, flags, rc, properties=None):
        print(f"MQTT_CONNECTED {broker}:{port} rc={rc}", flush=True)
        set_source_status("mqtt", "CONNECTED", f"{broker}:{port} rc={rc}")
        client.subscribe(topic, qos=1)

    def on_disconnect(client, userdata, flags, rc, properties=None):
        print(f"MQTT_DISCONNECT {broker}:{port} rc={rc}", flush=True)
        set_source_status("mqtt", "DISCONNECTED", f"{broker}:{port} rc={rc}")

    def on_message(client, userdata, mqtt_msg):
        frame = ingestor.feed(mqtt_msg.payload)
        if headless:
            print(f"FRAME valid={frame.valid} status={frame.status} "
                  f"labels={frame.labels} score={frame.max_score}", flush=True)
            for alert in frame.alerts:
                print("ALERT " + json.dumps(alert, ensure_ascii=False), flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    set_source_status("mqtt", "CONNECTING", f"{broker}:{port}")
    client.connect(broker, port, 30)
    client.loop_start()
    try:
        if duration:
            time.sleep(duration)
        else:
            print("MQTT listening; Ctrl+C to stop", flush=True)
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


class HostUI:
    def __init__(self, store: HostStore, ingestor: HostIngestor, alert_engine: AlertEngine | None = None,
                 source_events: SourceEventLog | None = None) -> None:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox

        self.tk = tk
        self.store = store
        self.ingestor = ingestor
        self.alert_engine = alert_engine
        self.source_events = source_events
        self.root = tk.Tk()
        self.root.title("Industrial Vision - PC Host (mainline)")
        self.root.geometry("1100x640")
        self.filter_var = tk.StringVar()
        self.min_score_var = tk.StringVar()
        self.since_var = tk.StringVar()
        self.filter_status_var = tk.StringVar(value="All")
        self.filter_label_var = tk.StringVar(value="All")
        self.status_var = tk.StringVar(value="READY")
        self.paused = False
        self.queue: queue.Queue[HostFrame] = queue.Queue()

        top = ttk.Frame(self.root, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Filter:").pack(side="left")
        ttk.Entry(top, textvariable=self.filter_var, width=18).pack(side="left", padx=4)
        ttk.Label(top, text="Min score:").pack(side="left")
        ttk.Entry(top, textvariable=self.min_score_var, width=7).pack(side="left", padx=4)
        ttk.Label(top, text="Since (ISO):").pack(side="left")
        ttk.Entry(top, textvariable=self.since_var, width=22).pack(side="left", padx=4)
        ttk.Label(top, text="Status:").pack(side="left")
        ttk.Combobox(top, textvariable=self.filter_status_var, width=13, state="readonly",
                     values=("All", "ok", "no_detection")).pack(side="left", padx=4)
        ttk.Label(top, text="Label:").pack(side="left")
        ttk.Combobox(top, textvariable=self.filter_label_var, width=10, state="readonly",
                     values=("All", "scratch", "dent", "crack", "stain")).pack(side="left", padx=4)
        ttk.Button(top, text="Apply", command=self.refresh).pack(side="left")
        self.pause_button = ttk.Button(top, text="Pause", command=self.toggle_pause)
        self.pause_button.pack(side="left", padx=4)
        ttk.Button(top, text="Clear view", command=self.clear_view).pack(side="left")
        ttk.Button(top, text="Export CSV", command=self.export_csv).pack(side="left", padx=8)
        ttk.Button(top, text="Export Report", command=self.export_report).pack(side="left")
        ttk.Label(top, textvariable=self.status_var).pack(side="right")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=4)
        frame_tab = ttk.Frame(self.notebook)
        alert_tab = ttk.Frame(self.notebook)
        event_tab = ttk.Frame(self.notebook)
        report_tab = ttk.Frame(self.notebook)
        self.notebook.add(frame_tab, text="Frames")
        self.notebook.add(alert_tab, text="Alerts")
        self.notebook.add(event_tab, text="Source events")
        self.notebook.add(report_tab, text="Report")

        cols = ("time", "status", "labels", "score", "infer_ms", "trigger", "model", "message_id", "valid", "codes")
        self.tree = ttk.Treeview(frame_tab, columns=cols, show="headings")
        widths = {"time": 190, "status": 90, "labels": 220, "score": 80, "infer_ms": 80,
                  "trigger": 80, "model": 150, "message_id": 300, "valid": 50,
                  "codes": 140}
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=widths[c], anchor="w")
        self.tree.pack(fill="both", expand=True)

        self.stats = ttk.Label(frame_tab, text="", padding=4)
        self.stats.pack(fill="x")

        alert_bar = ttk.Frame(alert_tab)
        alert_bar.pack(fill="x", pady=3)
        ttk.Button(alert_bar, text="Export Alerts CSV", command=self.export_alerts_csv).pack(side="left")

        acols = ("time", "kind", "severity", "detail")
        self.alert_tree = ttk.Treeview(alert_tab, columns=acols, show="headings")
        awidths = {"time": 210, "kind": 140, "severity": 80, "detail": 650}
        for c in acols:
            self.alert_tree.heading(c, text=c)
            self.alert_tree.column(c, width=awidths[c], anchor="w")
        self.alert_tree.pack(fill="both", expand=True)

        ecols = ("time", "source", "state", "detail")
        self.event_tree = ttk.Treeview(event_tab, columns=ecols, show="headings")
        ewidths = {"time": 210, "source": 100, "state": 130, "detail": 650}
        for c in ecols:
            self.event_tree.heading(c, text=c)
            self.event_tree.column(c, width=ewidths[c], anchor="w")
        self.event_tree.pack(fill="both", expand=True)

        report_bar = ttk.Frame(report_tab)
        report_bar.pack(fill="x", pady=3)
        ttk.Button(report_bar, text="Refresh Report", command=self.refresh_report).pack(side="left")
        ttk.Label(report_bar, text="Markdown preview (same content as Export Report)").pack(side="left", padx=8)
        self.report_text = tk.Text(report_tab, wrap="word", height=24)
        self.report_text.pack(fill="both", expand=True)
        self.refresh_report()
        self.refresh()
        self.root.after(400, self.drain_queue)

    def feed(self, raw: bytes | str) -> None:
        self.ingestor.feed(raw)

    def drain_queue(self) -> None:
        try:
            while True:
                self.queue.get_nowait()
        except queue.Empty:
            pass
        if self.alert_engine is not None:
            self.alert_engine.check_stale()
        if not self.paused:
            self.refresh()
        self.root.after(500, self.drain_queue)

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        self.pause_button.config(text="Resume" if self.paused else "Pause")
        if not self.paused:
            self.refresh()

    def clear_view(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

    def refresh(self) -> None:
        query = self.filter_var.get().strip().lower()
        try:
            min_score = float(self.min_score_var.get()) if self.min_score_var.get().strip() else None
        except ValueError:
            min_score = None
        since = self.since_var.get().strip() or None
        status = None if self.filter_status_var.get() == "All" else self.filter_status_var.get()
        label = None if self.filter_label_var.get() == "All" else self.filter_label_var.get()
        for item in self.tree.get_children():
            self.tree.delete(item)
        rows = self.store.recent(limit=500, min_score=min_score, since=since,
                                 status=status, label=label)
        for row in rows:
            text = " ".join(str(row.get(k, "")) for k in ("status", "labels", "message_id", "codes"))
            if query and query not in text.lower():
                continue
            self.tree.insert("", "end", values=(
                row["received_at"], row["status"], row["labels"], row["max_score"],
                row["inference_ms"], row["trigger_id"], row["model"] or "-", row["message_id"],
                "Y" if row["valid"] else "N", row["codes"] or "-",
            ))
        s = self.store.summary(min_score=min_score, since=since,
                               status=status, label=label)
        src = get_source_status()
        self.status_var.set(
            f"source={src['name']}:{src['state']}  "
            f"total={s['total']} valid={s['valid']} invalid={s['invalid']} "
            f"status={s['status']}"
        )
        last_alert = self.alert_engine.last if self.alert_engine is not None else None
        alert_text = f"  alert={last_alert['kind']}:{last_alert['detail']}" if last_alert else ""
        lat = s.get("latency") or {}
        lat_text = (f"  infer p50/p95={lat.get('p50_inference_ms')}/"
                    f"{lat.get('p95_inference_ms')} ms")
        self.stats.config(text=f"labels: {s['labels']}{lat_text}{alert_text}")
        self.refresh_alerts()
        self.refresh_events()

    def refresh_report(self) -> None:
        from pc_host.app.report import build_report
        engine = self.alert_engine or AlertEngine(None)
        events = self.source_events or SourceEventLog(None)
        text = build_report(self.store, engine, events)
        self.report_text.delete("1.0", "end")
        self.report_text.insert("1.0", text)

    def refresh_alerts(self) -> None:
        if self.alert_engine is None:
            rows = []
        else:
            rows = self.alert_engine.recent(limit=500)
        for item in self.alert_tree.get_children():
            self.alert_tree.delete(item)
        for row in rows:
            self.alert_tree.insert("", "end", values=(
                row.get("at", ""), row.get("kind", ""),
                row.get("severity", ""), row.get("detail", ""),
            ))

    def export_report(self) -> None:
        from tkinter import filedialog, messagebox
        from pc_host.app.report import build_report
        path = filedialog.asksaveasfilename(
            defaultextension=".md", filetypes=[("Markdown", "*.md"), ("All files", "*.*")],
            initialfile="host_summary.md",
        )
        if not path:
            return
        engine = self.alert_engine or AlertEngine(None)
        events = self.source_events or SourceEventLog(None)
        text = build_report(self.store, engine, events)
        Path(path).write_text(text, encoding="utf-8")
        messagebox.showinfo("Export Report", f"Wrote {Path(path).stat().st_size} bytes to {path}")

    def export_alerts_csv(self) -> None:
        from tkinter import filedialog, messagebox
        if self.alert_engine is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                             filetypes=[("CSV", "*.csv")])
        if path:
            n = self.alert_engine.export_csv(path)
            messagebox.showinfo("Export Alerts CSV", f"Wrote {n} rows to {path}")

    def refresh_events(self) -> None:
        rows = self.source_events.recent(limit=500) if self.source_events else []
        for item in self.event_tree.get_children():
            self.event_tree.delete(item)
        for row in rows:
            self.event_tree.insert("", "end", values=(
                row.get("at", ""), row.get("source", ""),
                row.get("state", ""), row.get("detail", ""),
            ))

    def export_csv(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.asksaveasfilename(defaultextension=".csv",
                                             filetypes=[("CSV", "*.csv")])
        if path:
            try:
                min_score = float(self.min_score_var.get()) if self.min_score_var.get().strip() else None
            except ValueError:
                min_score = None
            since = self.since_var.get().strip() or None
            status = None if self.filter_status_var.get() == "All" else self.filter_status_var.get()
            label = None if self.filter_label_var.get() == "All" else self.filter_label_var.get()
            n = self.store.export_csv(path, min_score=min_score, since=since,
                                      status=status, label=label)
            messagebox.showinfo("Export CSV", f"Wrote {n} rows to {path}")

    def run(self, smoke_ms: int | None = None) -> None:
        if smoke_ms:
            self.root.after(smoke_ms, self.root.destroy)
        self.root.mainloop()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Unified PC host (replay / serial / MQTT)")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--replay", help="JSONL file (raw frames or wrapper with message/raw)")
    src.add_argument("--serial", help="serial port, e.g. COM16")
    src.add_argument("--mqtt", action="store_true", help="subscribe to MQTT")
    p.add_argument("--broker", default="test.mosquitto.org")
    p.add_argument("--topic", default="industrial/k230/+/detection")
    p.add_argument("--port", type=int, default=1883, help="MQTT port")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--duration", type=float, default=0, help="seconds; 0 = until Ctrl+C")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--db", default="pc_host/storage/host.db")
    p.add_argument("--jsonl", default="pc_host/storage/host.jsonl")
    p.add_argument("--alerts", default="pc_host/storage/alerts.jsonl")
    p.add_argument("--source-events", default="pc_host/storage/source_events.jsonl")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--smoke-ui", action="store_true")
    p.add_argument("--summary", action="store_true", help="print DB summary and exit")
    p.add_argument("--export-csv", help="export DB rows to CSV and exit")
    p.add_argument("--min-score", type=float, default=None,
                   help="only frames with max_score >= this value")
    p.add_argument("--since", default=None,
                   help="only frames with received_at >= this ISO timestamp")
    p.add_argument("--status", default=None, help="filter exact status, e.g. ok/no_detection")
    p.add_argument("--label", default=None, help="filter label substring, e.g. scratch")
    p.add_argument("--model", default=None, help="filter exact model name")
    p.add_argument("--no-detection-n", type=int, default=3)
    p.add_argument("--low-conf-n", type=int, default=3)
    p.add_argument("--low-score", type=float, default=0.25)
    p.add_argument("--stale-after", type=float, default=15.0)
    p.add_argument("--alert-cooldown", type=float, default=30.0)
    return p


def _start_background(name: str, target) -> threading.Thread:
    set_source_status(name, "STARTING")

    def guarded() -> None:
        try:
            target()
        except BaseException as exc:  # keep the UI alive even if a source dies
            set_source_status(name, "STOPPED", f"{type(exc).__name__}: {exc}")
            print(f"{name.upper()}_SOURCE_STOPPED {type(exc).__name__}: {exc}", flush=True)

    thread = threading.Thread(target=guarded, name=f"host-{name}", daemon=True)
    thread.start()
    print(f"{name.upper()}_SOURCE_STARTED (background)", flush=True)
    return thread


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = HostStore(args.db, args.jsonl)
    alert_engine = AlertEngine(
        args.alerts,
        no_detection_n=args.no_detection_n,
        low_confidence_n=args.low_conf_n,
        low_score=args.low_score,
        stale_after_s=args.stale_after,
        cooldown_s=args.alert_cooldown,
    )
    configure_source_events(args.source_events)
    ingestor = HostIngestor(store, alert_engine)
    try:
        if args.replay:
            run_replay(args.replay, ingestor, limit=args.limit or None,
                       headless=args.headless)
            if args.summary:
                print(json.dumps(store.summary(min_score=args.min_score,
                                               since=args.since, status=args.status,
                                               label=args.label, model=args.model),
                                     ensure_ascii=False))
            if args.export_csv:
                n = store.export_csv(args.export_csv, min_score=args.min_score,
                                     since=args.since, status=args.status,
                                     label=args.label, model=args.model)
                print(f"EXPORTED {n} rows -> {args.export_csv}")
            if not args.headless and not args.summary and not args.export_csv:
                ui = HostUI(store, ingestor, alert_engine, _SOURCE_EVENT_LOG)
                ui.run(800 if args.smoke_ui else None)
            return 0
        if args.serial:
            if args.headless:
                run_serial(args.serial, ingestor, baud=args.baud, duration=args.duration,
                           headless=True)
                print("SUMMARY " + json.dumps(
                    store.summary(min_score=args.min_score, since=args.since,
                                  status=args.status, label=args.label, model=args.model),
                    ensure_ascii=False))
            else:
                _start_background(
                    "serial",
                    lambda: run_serial(args.serial, ingestor, baud=args.baud,
                                       duration=0, headless=False),
                )
                ui = HostUI(store, ingestor, alert_engine, _SOURCE_EVENT_LOG)
                ui.run(800 if args.smoke_ui else None)
            return 0
        if args.mqtt:
            if args.headless:
                run_mqtt(args.broker, args.topic, ingestor, port=args.port,
                         duration=args.duration, headless=True)
                print("SUMMARY " + json.dumps(
                    store.summary(min_score=args.min_score, since=args.since,
                                  status=args.status, label=args.label, model=args.model),
                    ensure_ascii=False))
            else:
                _start_background(
                    "mqtt",
                    lambda: run_mqtt(args.broker, args.topic, ingestor, port=args.port,
                                     duration=0, headless=False),
                )
                ui = HostUI(store, ingestor, alert_engine, _SOURCE_EVENT_LOG)
                ui.run(800 if args.smoke_ui else None)
            return 0
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())