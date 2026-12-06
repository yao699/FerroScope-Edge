"""Frame-rate / frame-interval statistics for the K230 camera pipeline.

Pure Python on purpose: the same file runs under CanMV MicroPython and under
CPython (offline tests).  It has no hardware imports.
"""

import time

try:
    _TICKS_MS = time.ticks_ms
    _TICKS_DIFF = time.ticks_diff
except AttributeError:  # CPython
    _TICKS_MS = None
    _TICKS_DIFF = None


def ticks_ms():
    if _TICKS_MS is not None:
        return _TICKS_MS()
    return int(time.monotonic() * 1000)


def ticks_diff(later, earlier):
    if _TICKS_DIFF is not None:
        return _TICKS_DIFF(later, earlier)
    return later - earlier


def sleep_ms(ms):
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000.0)


def timestamp_slug(ts=None):
    """Return YYYYmmdd_HHMMSS for a time.localtime() tuple."""
    if ts is None:
        ts = time.localtime()
    return "%04d%02d%02d_%02d%02d%02d" % (ts[0], ts[1], ts[2], ts[3], ts[4], ts[5])


def timestamp_text(ts=None):
    """Return YYYY-MM-DD HH:MM:SS for a time.localtime() tuple."""
    if ts is None:
        ts = time.localtime()
    return "%04d-%02d-%02d %02d:%02d:%02d" % (ts[0], ts[1], ts[2], ts[3], ts[4], ts[5])


def sample_filename(index, ts=None, prefix="k230_sample", ext="jpg"):
    """k230_sample_01_20261124_120000.jpg (index is 1-based)."""
    return "%s_%02d_%s.%s" % (prefix, index, timestamp_slug(ts), ext)


def format_duration(seconds):
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours:
        return "%dh%02dm%02ds" % (hours, minutes, secs)
    if minutes:
        return "%dm%02ds" % (minutes, secs)
    return "%ds" % secs


def percentile(values, pct):
    """Nearest-rank percentile (pct in 0..100); None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    k = int((len(ordered) - 1) * pct / 100.0 + 0.5)
    if k < 0:
        k = 0
    if k >= len(ordered):
        k = len(ordered) - 1
    return ordered[k]


class FpsStats:
    """Collect frame timestamps and summarise throughput.

    One add() call per displayed/saved frame.  Frame intervals are the deltas
    between consecutive add() calls, i.e. end-to-end loop interval including
    snapshot wait, drawing and display, not just the sensor clock.
    """

    def __init__(self, window_ms=1000, max_intervals=60000):
        self.window_ms = window_ms
        self.max_intervals = max_intervals
        self.frames = 0
        self.first_ms = None
        self.last_ms = None
        self.intervals = []
        self.windows = []
        self._window_start = None
        self._window_frames = 0

    def add(self, now_ms=None):
        if now_ms is None:
            now_ms = ticks_ms()
        if self.first_ms is None:
            self.first_ms = now_ms
            self.last_ms = now_ms
            self._window_start = now_ms
            self._window_frames = 0
            self.frames = 1
            return None

        dt = ticks_diff(now_ms, self.last_ms)
        if dt > 0:
            self.intervals.append(dt)
            if len(self.intervals) > self.max_intervals:
                del self.intervals[0:len(self.intervals) - self.max_intervals]
        self.frames += 1
        self.last_ms = now_ms
        self._window_frames += 1

        elapsed = ticks_diff(now_ms, self._window_start)
        if elapsed >= self.window_ms:
            fps = self._window_frames * 1000.0 / elapsed
            self.windows.append(fps)
            self._window_start = now_ms
            self._window_frames = 0
            return fps
        return None

    def elapsed_s(self, now_ms=None):
        if self.first_ms is None:
            return 0.0
        if now_ms is None:
            now_ms = self.last_ms
        return ticks_diff(now_ms, self.first_ms) / 1000.0

    def fps_avg(self, now_ms=None):
        elapsed = self.elapsed_s(now_ms)
        if elapsed <= 0 or self.frames < 2:
            return 0.0
        return (self.frames - 1) * 1000.0 / (elapsed * 1000.0)

    def fps_recent(self, now_ms=None, window_ms=1000):
        if not self.intervals:
            return 0.0
        if now_ms is None:
            now_ms = self.last_ms
        total = 0
        count = 0
        for dt in reversed(self.intervals):
            total += dt
            count += 1
            if total >= window_ms:
                break
        if total <= 0:
            return 0.0
        return count * 1000.0 / total

    def summary(self, now_ms=None):
        elapsed = self.elapsed_s(now_ms)
        avg = self.fps_avg(now_ms)
        window_min = None
        window_max = None
        if self.windows:
            window_min = min(self.windows)
            window_max = max(self.windows)
        p50 = percentile(self.intervals, 50)
        p95 = percentile(self.intervals, 95)
        return {
            "frames": self.frames,
            "elapsed_s": elapsed,
            "fps_avg": avg,
            "fps_min_window": window_min,
            "fps_max_window": window_max,
            "frame_ms_p50": p50,
            "frame_ms_p95": p95,
            "window_count": len(self.windows),
        }