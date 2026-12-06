#!/usr/bin/env python3
"""Capture ESP32-P4 UART output for a fixed duration.

The T03 PSRAM stress test runs for 600 s by default, so a 660 s capture covers
boot plus the complete stress run.  Output is written verbatim (UTF-8 with
replacement) to the log file and echoed to stdout.

Usage:
    python capture_serial.py --list
    python capture_serial.py --port COM7 --seconds 660 --output psram_run.txt
    python capture_serial.py --port COM7 --seconds 660 --reset
"""

import argparse
import datetime as _dt
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("pyserial is required: install it in the ESP-IDF Python environment", file=sys.stderr)
    raise SystemExit(2)


def list_serial_ports() -> int:
    ports = sorted(list_ports.comports(), key=lambda p: p.device)
    if not ports:
        print("No serial ports found.")
        return 0
    for p in ports:
        print(f"{p.device}\t{p.description}\tVID:PID={p.vid}:{p.pid}\t{p.hwid}")
    return 0


def reset_target(port: "serial.Serial") -> None:
    """Pulse the common ESP32 auto-reset circuit (RTS -> EN, DTR -> GPIO0)."""
    port.dtr = False
    port.rts = True
    time.sleep(0.1)
    port.rts = False
    time.sleep(0.1)
    port.dtr = False


def main() -> int:
    ap = argparse.ArgumentParser(description="Capture ESP32-P4 serial output")
    ap.add_argument("--list", action="store_true", help="list serial ports and exit")
    ap.add_argument("--port", help="serial port, e.g. COM7 or /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=660.0,
                    help="capture duration (default 660 s = boot + 600 s stress + margin)")
    ap.add_argument("--output", default=None, help="log file path")
    ap.add_argument("--reset", action="store_true", help="pulse DTR/RTS before capture")
    ap.add_argument("--quiet", action="store_true", help="write file only, no stdout echo")
    args = ap.parse_args()

    if args.list:
        return list_serial_ports()
    if not args.port:
        ap.error("--port is required unless --list is used")

    output = args.output or (
        "serial_" + _dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".txt"
    )

    try:
        port = serial.Serial(args.port, args.baud, timeout=0.2)
    except serial.SerialException as exc:
        print(f"ERROR: cannot open {args.port}: {exc}", file=sys.stderr)
        return 3

    started = time.monotonic()
    deadline = started + args.seconds
    total = 0
    lines = 0
    try:
        if args.reset:
            reset_target(port)
        with open(output, "w", encoding="utf-8", errors="replace", newline="") as f:
            header = (
                f"# capture_start={_dt.datetime.now().isoformat()}\n"
                f"# port={args.port} baud={args.baud} seconds={args.seconds}\n"
            )
            f.write(header)
            if not args.quiet:
                print(header, end="")
            while time.monotonic() < deadline:
                data = port.read(port.in_waiting or 1)
                if not data:
                    continue
                text = data.decode("utf-8", errors="replace")
                f.write(text)
                f.flush()
                total += len(data)
                lines += text.count("\n")
                if not args.quiet:
                    sys.stdout.write(text)
                    sys.stdout.flush()
    except KeyboardInterrupt:
        print("\n# capture interrupted by user", file=sys.stderr)
    finally:
        port.close()
        elapsed = time.monotonic() - started
        footer = (
            f"# capture_end={_dt.datetime.now().isoformat()}\n"
            f"# elapsed_s={elapsed:.1f} bytes={total} lines={lines}\n"
        )
        with open(output, "a", encoding="utf-8", errors="replace") as f:
            f.write(footer)
        print(footer, end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())