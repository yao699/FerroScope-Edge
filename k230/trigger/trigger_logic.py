"""T36: pure debounce / one-shot / release-lock logic for the K230 trigger input.

This module deliberately has no ``machine`` or ``media`` imports so the same
state machine can be exercised on CPython (``k230/trigger/tests``) and on the
CanMV board (``tests/bench_trigger_logic.py``).

Electrical contract (hardware/docs/photoelectric_sensor.md, T35):
    idle high, active low, falling edge, 10 ms debounce (5-20 ms allowed),
    release must stay high for 20 ms before the next occlusion is accepted.
The pin and all timings remain configurable because the GPIO52 PinMux is only
runtime-verified; see the T36 report.

Time is passed in as integer milliseconds.  CanMV's ``time.ticks_ms()`` wraps
at 2**30, so interval arithmetic is done modulo that period.
"""

_TICKS_PERIOD = 1 << 30
_TICKS_MASK = _TICKS_PERIOD - 1

VALID_EDGES = ("falling", "rising")
MIN_RELEASE_MS = 20
MAX_GPIO = 63

# State names are strings to keep the module friendly to small MicroPython.
_IDLE = "idle"
_DEBOUNCING = "debouncing"
_ACTIVE = "active"
_RELEASING = "releasing"

CSV_FIELDS = (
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
)


def ticks_diff(now_ms, then_ms):
    """Signed-free tick difference that survives the 2**30 ms wrap."""
    return (int(now_ms) - int(then_ms)) & _TICKS_MASK


def validate_pin(pin):
    """Reject pins outside the K230 GPIO range (0..63)."""
    if (
        not isinstance(pin, int)
        or isinstance(pin, bool)
        or pin < 0
        or pin > MAX_GPIO
    ):
        raise ValueError("pin must be a K230 GPIO number in the 0..%d range" % MAX_GPIO)
    return True


def validate_config(pin=52, edge="falling", debounce_ms=10, release_ms=20):
    """Raise ValueError for values that would make the state machine unsafe."""
    validate_pin(pin)
    if edge not in VALID_EDGES:
        raise ValueError("edge must be one of %s" % (VALID_EDGES,))
    for name, value in (("debounce_ms", debounce_ms), ("release_ms", release_ms)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError("%s must be a non-negative integer" % name)
    if debounce_ms < 5 or debounce_ms > 20:
        raise ValueError("debounce_ms must be in the 5..20 ms range")
    if release_ms < MIN_RELEASE_MS:
        raise ValueError(
            "release_ms must be >= %d ms so a short release glitch cannot re-arm"
            % MIN_RELEASE_MS
        )
    return True


class TriggerEvent:
    """One accepted occlusion, before a frame is captured."""

    __slots__ = ("trigger_id", "edge_ms", "timestamp_ms")

    def __init__(self, trigger_id, edge_ms, timestamp_ms):
        self.trigger_id = trigger_id
        self.edge_ms = edge_ms
        self.timestamp_ms = timestamp_ms


class DebouncedTrigger:
    """Debounce + one-shot + release-lock state machine.

    ``update(level, now_ms)`` must be called from a poll loop.  It returns a
    ``TriggerEvent`` exactly once per accepted occlusion, or ``None``.
    """

    def __init__(self, pin=52, edge="falling", debounce_ms=10, release_ms=20):
        validate_config(pin, edge, debounce_ms, release_ms)
        self.pin = pin
        self.edge = edge
        self.debounce_ms = debounce_ms
        self.release_ms = release_ms
        self.active_level = 0 if edge == "falling" else 1
        self.triggered_count = 0
        self.last_event = None
        self._state = _IDLE
        self._active_since = None
        self._release_since = None

    @property
    def state(self):
        return self._state

    def armed(self):
        return self._state == _IDLE

    def update(self, level, now_ms):
        level = 1 if level else 0
        now_ms = int(now_ms)

        if self._state == _IDLE:
            if level == self.active_level:
                self._active_since = now_ms
                self._state = _DEBOUNCING
            return None

        if self._state == _DEBOUNCING:
            if level != self.active_level:
                # Short glitch: discard the candidate entirely.
                self._active_since = None
                self._state = _IDLE
                return None
            if ticks_diff(now_ms, self._active_since) >= self.debounce_ms:
                self.triggered_count += 1
                event = TriggerEvent(
                    self.triggered_count, self._active_since, now_ms
                )
                self.last_event = event
                self._state = _ACTIVE
                return event
            return None

        if self._state == _ACTIVE:
            if level != self.active_level:
                self._release_since = now_ms
                self._state = _RELEASING
            # Holding the beam low must not produce a second capture.
            return None

        # _RELEASING: require the inactive level to be stable for release_ms.
        if level == self.active_level:
            # Contact bounce while the product is still in the beam.
            self._release_since = None
            self._state = _ACTIVE
            return None
        if ticks_diff(now_ms, self._release_since) >= self.release_ms:
            self._release_since = None
            self._state = _IDLE
        return None


class TriggerSession:
    """Poll wrapper with an optional no-trigger timeout.

    ``timeout_ms=0`` disables the timeout (production wait-forever mode).
    ``timed_out`` becomes True only when a poll reaches the deadline without
    an event; a simultaneous event wins over the timeout.
    """

    def __init__(self, trigger, timeout_ms=0):
        if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or timeout_ms < 0:
            raise ValueError("timeout_ms must be a non-negative integer")
        self.trigger = trigger
        self.timeout_ms = timeout_ms
        self.started_ms = None
        self.timed_out = False

    def poll(self, level, now_ms):
        if self.started_ms is None:
            self.started_ms = int(now_ms)
        event = self.trigger.update(level, now_ms)
        if event is not None:
            return event
        if self.timeout_ms and ticks_diff(now_ms, self.started_ms) >= self.timeout_ms:
            self.timed_out = True
        return None


def _percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    k = int((len(ordered) - 1) * pct / 100.0 + 0.5)
    return ordered[k]


class TriggerStats:
    """Capture counters and latency summary for one run."""

    __slots__ = ("events", "captures_ok", "captures_failed", "latencies")

    def __init__(self):
        self.events = 0
        self.captures_ok = 0
        self.captures_failed = 0
        self.latencies = []

    def record(self, latency_ms, capture_ok):
        self.events += 1
        if capture_ok:
            self.captures_ok += 1
        else:
            self.captures_failed += 1
        self.latencies.append(float(latency_ms))

    def summary(self):
        count = len(self.latencies)
        total = 0.0
        for value in self.latencies:
            total += value
        return {
            "triggers": self.events,
            "captures_ok": self.captures_ok,
            "captures_failed": self.captures_failed,
            "latency_ms_avg": (total / count) if count else None,
            "latency_ms_p95": _percentile(self.latencies, 95),
            "latency_ms_max": max(self.latencies) if count else None,
        }


def event_record(
    event,
    latency_ms,
    capture_ok,
    capture_path="",
    capture_bytes=0,
    timestamp_text="",
    pin=52,
    edge="falling",
    debounce_ms=10,
    release_ms=20,
):
    """Build the JSONL/CSV record required by T36."""
    return {
        "task": "T36",
        "trigger_id": event.trigger_id,
        "trigger_timestamp": timestamp_text or ("ticks:%d" % event.timestamp_ms),
        "trigger_ticks_ms": event.timestamp_ms,
        "edge_ticks_ms": event.edge_ms,
        "latency_ms": round(float(latency_ms), 3),
        "capture_latency_ms": round(float(latency_ms), 3),
        "capture_ok": bool(capture_ok),
        "capture_bytes": int(capture_bytes),
        "capture_path": capture_path,
        "pin": pin,
        "edge": edge,
        "debounce_ms": debounce_ms,
        "release_ms": release_ms,
    }


def run_completed(rc, timed_out, max_triggers, trigger_count, captures_failed):
    """A timeout or a capture failure must never look like a completed run."""
    return (
        int(rc) == 0
        and not timed_out
        and (int(max_triggers) == 0 or int(trigger_count) >= int(max_triggers))
        and int(captures_failed) == 0
    )


def _csv_escape(value):
    text = "" if value is None else str(value)
    if "," in text or '"' in text or "\n" in text:
        text = '"' + text.replace('"', '""') + '"'
    return text


def csv_header():
    return ",".join(CSV_FIELDS)


def csv_row(record):
    return ",".join(_csv_escape(record.get(name)) for name in CSV_FIELDS)