#!/usr/bin/env python3
"""Capture JPEG frames streamed by esp32p4/camera over UART0.

Protocol (little endian, see main/camera_capture.c):

    uint32 magic       = 0x314D4143 ("CAM1")
    uint16 version     = 1
    uint16 index
    uint16 width
    uint16 height
    uint32 jpeg_size
    uint32 crc32       CRC-32 (zlib) of the JPEG payload
    uint32 rgb_size
    uint32 timestamp_ms
    <jpeg_size bytes JPEG, SOI..EOI>
    uint32 end_magic   = 0x31444E45 ("END1")

Example:
    python capture_serial.py --port COM7 --out samples --count 10 --timeout 120

Exit codes: 0 = requested samples saved and CRC valid; 2 = device reported
CAMERA_RESULT status=FAIL; 3 = timeout/incomplete; 4 = serial error.
"""

from __future__ import annotations

import argparse
import struct
import sys
import time
import zlib
from pathlib import Path

try:
    import serial
except ImportError:
    print("ERROR: pyserial is not installed. Run: python -m pip install pyserial", file=sys.stderr)
    raise SystemExit(4)

HEADER = struct.Struct("<IHHHHIIII")
HEADER_SIZE = HEADER.size
MAGIC = 0x314D4143
END_MAGIC = 0x31444E45


def u32(data: bytes) -> int:
    return struct.unpack("<I", data)[0]


def wait_for(ser: serial.Serial, want: int, deadline: float, buf: bytearray) -> bytes | None:
    """Read until buf holds at least `want` bytes or the deadline passes."""
    while len(buf) < want:
        timeout = min(0.2, max(0.0, deadline - time.monotonic()))
        chunk = ser.read(max(1, want - len(buf))) if timeout > 0 else b""
        if not chunk:
            if time.monotonic() > deadline:
                return None
            continue
        buf.extend(chunk)
    out = bytes(buf[:want])
    del buf[:want]
    return out


def read_frame(ser: serial.Serial, buf: bytearray, deadline: float) -> dict | None:
    # Skip device text logs until the binary magic appears.  Do not use
    # wait_for() here: it consumes the bytes it returns, which would drop the
    # magic (and every other byte) one at a time while scanning.
    magic_bytes = struct.pack("<I", MAGIC)
    while True:
        pos = buf.find(magic_bytes)
        if pos >= 0:
            del buf[:pos]
            break
        if time.monotonic() > deadline:
            return None
        chunk = ser.read(256)
        if chunk:
            buf.extend(chunk)
        else:
            # Keep a tail shorter than the magic so a split magic is still seen.
            if len(buf) > len(magic_bytes) - 1:
                del buf[:-(len(magic_bytes) - 1)]

    header = wait_for(ser, HEADER_SIZE, deadline, buf)
    if header is None:
        return None
    (magic, version, index, width, height, jpeg_size, crc, rgb_size, ts_ms) = HEADER.unpack(header)
    if magic != MAGIC or version != 1:
        return None
    if jpeg_size == 0 or jpeg_size > 4 * 1024 * 1024:
        raise ValueError(f"implausible jpeg_size={jpeg_size}")

    frame_deadline = time.monotonic() + max(10.0, jpeg_size / 90000.0 * 3.0)
    jpeg = wait_for(ser, jpeg_size, frame_deadline, buf)
    if jpeg is None:
        return None
    end = wait_for(ser, 4, frame_deadline, buf)
    if end is None or u32(end) != END_MAGIC:
        raise ValueError("bad end marker")

    return {
        "index": index,
        "width": width,
        "height": height,
        "jpeg": jpeg,
        "crc": crc,
        "rgb_size": rgb_size,
        "timestamp_ms": ts_ms,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True, help="serial port, e.g. COM7 or /dev/ttyACM0")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--out", default="samples", help="output directory for JPEG samples")
    ap.add_argument("--count", type=int, default=10, help="number of frames to save")
    ap.add_argument("--timeout", type=float, default=120.0, help="overall capture timeout in seconds")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        ser = serial.Serial(args.port, args.baud, bytesize=8, parity="N", stopbits=1, timeout=0.2)
    except serial.SerialException as exc:
        print(f"ERROR: cannot open {args.port}: {exc}", file=sys.stderr)
        return 4

    buf = bytearray()
    saved = 0
    text = bytearray()
    deadline = time.monotonic() + args.timeout
    result_fail = False

    print(f"listening on {args.port} @ {args.baud}, saving {args.count} frames to {out_dir}")
    try:
        while saved < args.count and time.monotonic() < deadline:
            frame = read_frame(ser, buf, min(deadline, time.monotonic() + 5.0))
            if frame is None:
                # Print any text the firmware emitted (CAMERA_* result lines).
                chunk = bytes(buf)
                if chunk:
                    text.extend(chunk)
                    del buf[:]
                while b"\n" in text:
                    line, _, rest = text.partition(b"\n")
                    text = bytearray(rest)
                    decoded = line.decode("utf-8", errors="replace").strip()
                    if decoded:
                        print(f"[device] {decoded}")
                    if "CAMERA_RESULT status=FAIL" in decoded:
                        result_fail = True
                continue

            jpeg = frame["jpeg"]
            actual_crc = zlib.crc32(jpeg) & 0xFFFFFFFF
            if actual_crc != frame["crc"]:
                print(f"ERROR: CRC mismatch on frame {frame['index']}: 0x{actual_crc:08X} != 0x{frame['crc']:08X}",
                      file=sys.stderr)
                continue
            if not (jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9")):
                print(f"ERROR: frame {frame['index']} is not a JPEG (SOI/EOI missing)", file=sys.stderr)
                continue

            path = out_dir / f"sample_{saved:02d}.jpg"
            path.write_bytes(jpeg)
            saved += 1
            print(f"saved {path} ({len(jpeg)} bytes, {frame['width']}x{frame['height']}, "
                  f"index={frame['index']}, ts={frame['timestamp_ms']} ms, crc=0x{actual_crc:08X})")
    except (serial.SerialException, ValueError) as exc:
        print(f"ERROR: capture failed: {exc}", file=sys.stderr)
        return 4
    finally:
        ser.close()

    if saved < args.count:
        print(f"INCOMPLETE: saved {saved}/{args.count} frames", file=sys.stderr)
        return 3
    if result_fail:
        return 2
    print(f"OK: saved {saved} frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())