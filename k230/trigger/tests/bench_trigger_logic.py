"""On-board bench check for trigger_logic.py (no sensor, no camera).

Deploy to /sdcard/trigger and run through the CanMV REPL:
    exec(open('/sdcard/trigger/tests/bench_trigger_logic.py').read())

It feeds synthetic levels through the same state machine used by
trigger_capture.py.  This is a logic bench, not a hardware trigger test.
"""

import sys
import json

sys.path.append("/sdcard/trigger")

import trigger_logic as tl


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def run():
    # A 4 ms glitch shorter than the 10 ms debounce must be ignored.
    t = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
    t.update(1, 0)
    t.update(0, 1)
    t.update(1, 5)
    t.update(0, 10)
    t.update(1, 15)
    t.update(0, 20)
    check(t.triggered_count == 0, "jitter produced a trigger")
    check(t.update(0, 30) is not None, "stable occlusion was missed")

    # Twenty occlusions, each 10 ms low and 20 ms high.
    t = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
    now = 0
    t.update(1, now)
    now += 1
    for _ in range(20):
        t.update(0, now)
        event = t.update(0, now + 10)
        check(event is not None, "occlusion %d missed" % (t.triggered_count + 1))
        now += 10
        t.update(1, now)
        t.update(1, now + 20)
        now += 20
    check(t.triggered_count == 20, "expected 20 triggers, got %d" % t.triggered_count)

    # No-trigger timeout.
    t = tl.DebouncedTrigger()
    session = tl.TriggerSession(t, timeout_ms=100)
    session.poll(1, 0)
    session.poll(1, 99)
    check(not session.timed_out, "timeout fired early")
    session.poll(1, 100)
    check(session.timed_out, "timeout did not fire")
    check(t.triggered_count == 0, "timeout run produced a trigger")

    # 2**30 tick wrap.
    t = tl.DebouncedTrigger(debounce_ms=10, release_ms=20)
    base = (1 << 30) - 10
    t.update(1, base)
    t.update(0, (base + 1) & ((1 << 30) - 1))
    check(t.update(0, 1) is not None, "wrap lost the trigger")

    print("T36_BENCH_OK %s" % json.dumps({"cases": 4, "logic": "trigger_logic"}))


run()