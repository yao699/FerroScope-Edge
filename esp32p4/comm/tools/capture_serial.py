#!/usr/bin/env python3
"""Capture a serial port to a UTF-8 log with timestamps.

Used by the T46 P4 UART smoke evidence.  Requires pyserial (the ESP-IDF
Python environment already provides it).
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time

import serial


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True)
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    try:
        ser = serial.Serial(args.port, args.baud, timeout=0.2)
    except Exception as exc:  # noqa: BLE001 - report the real OS error
        print(f"SERIAL_OPEN_FAILED port={args.port} error={exc}", file=sys.stderr)
        return 2

    started = time.monotonic()
    deadline = started + args.seconds
    with open(args.out, "w", encoding="utf-8", newline="\n") as log:
        log.write(
            f"CAPTURE_START={dt.datetime.now().isoformat(timespec='seconds')}\n"
            f"PORT={args.port}\nBAUD={args.baud}\nSECONDS={args.seconds}\n"
        )
        log.flush()
        try:
            while time.monotonic() < deadline:
                data = ser.read(4096)
                if not data:
                    continue
                stamp = time.monotonic() - started
                text = data.decode("utf-8", errors="replace")
                for line in text.splitlines():
                    entry = f"[{stamp:8.3f}] {line}"
                    print(entry)
                    log.write(entry + "\n")
                log.flush()
        finally:
            log.write(f"CAPTURE_END={dt.datetime.now().isoformat(timespec='seconds')}\n")
            log.write(f"CAPTURE_SECONDS={time.monotonic() - started:.3f}\n")
            log.flush()
            ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())