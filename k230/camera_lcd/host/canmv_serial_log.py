#!/usr/bin/env python3
"""Capture the CanMV REPL / T04 program output from the board's USB serial port.

The CanMV K230 exposes a USB CDC serial port after boot (Windows: COMx,
Linux: /dev/ttyACM0).  This logger timestamps every line and writes it to a
file so the 5-minute preview and sample capture runs can be submitted as
evidence.

Setup:
    python -m pip install pyserial

Examples:
    python canmv_serial_log.py --list
    python canmv_serial_log.py --port COM7 --out logs/serial.log
    python canmv_serial_log.py --port COM7 --duration 360
"""

import argparse
import datetime
import os
import sys
import time


def load_serial():
    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        print("ERROR: pyserial is not installed; run: python -m pip install pyserial",
              file=sys.stderr)
        return None, None
    return serial, list_ports


def describe_ports(list_ports):
    ports = list(list_ports.comports())
    if not ports:
        print("No serial ports found.")
        return []
    print("%-10s %-28s %-10s %s" % ("PORT", "DESCRIPTION", "VID:PID", "HWID"))
    for port in ports:
        vidpid = ""
        if port.vid is not None and port.pid is not None:
            vidpid = "%04X:%04X" % (port.vid, port.pid)
        print("%-10s %-28s %-10s %s" % (
            port.device, (port.description or "")[:28], vidpid, port.hwid or ""))
    return ports


def choose_port(ports):
    candidates = []
    for port in ports:
        text = " ".join([port.device or "", port.description or "", port.hwid or ""])
        if "BTHENUM" in text.upper() or "BLUETOOTH" in text.upper():
            continue
        candidates.append(port)
    if len(candidates) == 1:
        return candidates[0].device
    if not candidates:
        print("ERROR: no non-Bluetooth serial port found; connect the K230 USB-C "
              "data port and retry, or pass --port explicitly.", file=sys.stderr)
        return None
    print("ERROR: multiple candidate ports; pass --port explicitly.", file=sys.stderr)
    return None


def timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="serial port, e.g. COM7 or /dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200,
                        help="baud rate for a UART bridge; USB CDC ignores it (default 115200)")
    parser.add_argument("--out", default=None, help="log file (default logs/canmv_serial_<stamp>.log)")
    parser.add_argument("--duration", type=float, default=0,
                        help="stop after N seconds (0 = until Ctrl-C)")
    parser.add_argument("--list", action="store_true", help="list serial ports and exit")
    args = parser.parse_args(argv)

    serial, list_ports = load_serial()
    if serial is None:
        return 2

    ports = describe_ports(list_ports)
    if args.list:
        return 0
    if not ports:
        return 2

    port = args.port or choose_port(ports)
    if not port:
        return 2

    out_path = args.out
    if not out_path:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join("logs", "canmv_serial_" + stamp + ".log")
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    print("Opening %s @ %d 8N1, logging to %s" % (port, args.baud, out_path))
    started = time.monotonic()
    lines = 0
    try:
        ser = serial.Serial(port, args.baud, timeout=0.5)
    except Exception as exc:
        print("ERROR: cannot open %s: %r" % (port, exc), file=sys.stderr)
        return 2

    try:
        with open(out_path, "w", encoding="utf-8") as log:
            log.write("# port=%s baud=%d started=%s\n" % (port, args.baud, timestamp()))
            log.flush()
            while True:
                if args.duration and time.monotonic() - started >= args.duration:
                    print("Duration reached (%.1fs), stopping." % args.duration)
                    break
                raw = ser.readline()
                if not raw:
                    continue
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                stamped = "[%s] %s" % (timestamp(), line)
                print(stamped)
                log.write(stamped + "\n")
                log.flush()
                lines += 1
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        try:
            ser.close()
        except Exception:
            pass
    print("Wrote %d line(s) to %s" % (lines, out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())