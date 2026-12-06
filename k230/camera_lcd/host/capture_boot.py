"""Capture K230 UART0/UART3 boot output from the on-board CH342K.

Usage (Windows, pyserial installed):
    python capture_boot.py --seconds 90 --out k230/docs/evidence/uart_boot.log

This only *reads* both CH342 ports; it never writes to the board. Start it, then
press RESET or replug the Type-C data cable so the boot ROM / CanMV log is
captured. COM15/COM13 are the CH342 A/B channels observed on this host; pass
--ports to override after checking `Get-PnpDevice -Class Ports`.
"""

import argparse
import datetime
import threading
import time

import serial


def reader(port, baud, deadline, out_path, lock, stop):
    try:
        ser = serial.Serial(port, baud, bytesize=8, parity="N", stopbits=1,
                            timeout=0.2)
    except Exception as exc:  # noqa: BLE001 - report the real OS error
        with lock:
            with open(out_path, "a", encoding="utf-8") as fh:
                fh.write("\n[%s] OPEN FAILED %s: %r\n" % (port, port, exc))
        return
    with lock:
        with open(out_path, "a", encoding="utf-8") as fh:
            fh.write("\n=== %s @ %d 8N1 capture start %s ===\n" % (
                port, baud, datetime.datetime.now().isoformat(timespec="seconds")))
    try:
        while time.time() < deadline and not stop.is_set():
            chunk = ser.read(4096)
            if chunk:
                text = chunk.decode("utf-8", "replace")
                with lock:
                    with open(out_path, "a", encoding="utf-8") as fh:
                        fh.write(text)
                        fh.flush()
    finally:
        with lock:
            with open(out_path, "a", encoding="utf-8") as fh:
                fh.write("\n=== %s capture end %s ===\n" % (
                    port, datetime.datetime.now().isoformat(timespec="seconds")))
        ser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports", default="COM15,COM13")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("# K230 UART boot capture\n# started=%s\n# ports=%s baud=%d\n" % (
            datetime.datetime.now().isoformat(timespec="seconds"),
            args.ports, args.baud))
    deadline = time.time() + args.seconds
    lock = threading.Lock()
    stop = threading.Event()
    threads = [threading.Thread(target=reader,
                                args=(p.strip(), args.baud, deadline, args.out,
                                      lock, stop), daemon=True)
               for p in args.ports.split(",") if p.strip()]
    for t in threads:
        t.start()
    try:
        for t in threads:
            t.join(timeout=max(0, deadline - time.time()) + 2)
    except KeyboardInterrupt:
        stop.set()
    print("capture written to %s" % args.out)


if __name__ == "__main__":
    main()