"""T36 safe pin probe: map GPIO52 (or --pin) to GPIO, read it, optionally watch.

This does NOT initialize the camera and does NOT capture.  It is the first
command to run after wiring, to confirm the FPIOA mapping and the idle level
before enabling the full trigger script.
"""

import os
import sys
import time
import json

try:
    _HERE = os.path.dirname(__file__)
except Exception:
    _HERE = "/sdcard/trigger"
for _candidate in (_HERE, "/sdcard/camera_lcd"):
    if _candidate not in sys.path:
        sys.path.append(_candidate)

import cli_utils
import trigger_logic
import board_pin

DEFAULTS = {
    "pin": 52,
    "edge": "falling",
    "watch_seconds": 0.0,
}


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    opts = cli_utils.parse_opts(argv, DEFAULTS)
    trigger_logic.validate_pin(opts["pin"])
    pin, info = board_pin.setup_input_pin(opts["pin"], opts["edge"])
    print("T36_PIN %s" % json.dumps(info))

    seconds = float(opts["watch_seconds"])
    if seconds > 0:
        start = time.ticks_ms()
        last = pin.value()
        print("T36_PIN_WATCH_START %s" % json.dumps({"seconds": seconds, "level": last}))
        while time.ticks_diff(time.ticks_ms(), start) < int(seconds * 1000):
            level = pin.value()
            if level != last:
                print(
                    "T36_LEVEL %s"
                    % json.dumps(
                        {
                            "ticks_ms": time.ticks_ms(),
                            "level": level,
                            "edge": "falling" if last == 1 and level == 0 else "rising",
                        }
                    )
                )
                last = level
            time.sleep_ms(5)
        print("T36_PIN_WATCH_END %s" % json.dumps({"level": last}))
    print("T36_PIN_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())