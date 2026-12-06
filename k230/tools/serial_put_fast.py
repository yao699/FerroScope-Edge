"""Push a file to the K230 over the normal REPL, in large base64 chunks.

`mpremote fs cp` writes 0-byte files on this board and `mpremote exec` rejects
payloads longer than ~300 chars, so the only reliable channel is the plain
REPL: base64 the file, then feed `f.write(a2b_base64(...))` lines inside one
session.  The older serial_put.py proved the idea at 120 chars/chunk, which is
far too slow for a 3 MB kmodel.

Measured limits on this board: a single line above ~2 KB is silently truncated
(4096 gave a 31-byte file), and pasting several lines back to back drops bytes.
So the safe mode is one 2048-char line per turn waiting for the prompt, or
`--delay` pacing between lines.  The final size check is what makes an upload
trustworthy; never treat "no error" as success here.

Usage:
    python k230/tools/serial_put_fast.py COM16 local.kmodel /sdcard/x.kmodel
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import time

import serial


def read_until(ser: serial.Serial, marker: bytes = b">>> ", timeout: float = 15.0) -> bytes:
    deadline = time.time() + timeout
    data = b""
    while time.time() < deadline:
        chunk = ser.read(8192)
        if chunk:
            data += chunk
            if marker in data:
                return data
        else:
            time.sleep(0.001)
    return data


def cmd(ser: serial.Serial, line: str, timeout: float = 20.0) -> str:
    ser.write(line.encode() + b"\r")
    ser.flush()
    text = read_until(ser, timeout=timeout).decode("utf-8", "replace")
    if "Traceback" in text:
        raise RuntimeError("board command failed:\n%s\nline=%r" % (text, line[:120]))
    return text


def put(port: str, local: str, remote: str, chunk: int = 2048, paced: float = 0.0) -> dict:
    raw = open(local, "rb").read()
    want = hashlib.sha256(raw).hexdigest()
    b64 = base64.b64encode(raw).decode("ascii")
    lines = [
        "_=f.write(ubinascii.a2b_base64('%s'))" % b64[i:i + chunk]
        for i in range(0, len(b64), chunk)
    ]
    ser = serial.Serial(port, 115200, timeout=0.02)
    t0 = time.time()
    out = ""
    try:
        ser.write(b"\r\x03\r")
        ser.flush()
        time.sleep(0.3)
        ser.read(8192)
        cmd(ser, "import ubinascii, os")
        cmd(ser, "f=open(%r,'wb')" % remote)
        for idx, line in enumerate(lines):
            if paced > 0:
                ser.write((line + "\r").encode())
                ser.flush()
                time.sleep(paced)
            else:
                cmd(ser, line)
            if idx % 200 == 0:
                done = min((idx + 1) * chunk, len(b64))
                rate = done / max(time.time() - t0, 1e-6)
                print("PROGRESS %d/%d b64chars %.0f B/s" % (done, len(b64), rate), flush=True)
        out = cmd(ser, "print('PUT_SIZE', os.stat(%r)[6])" % remote, timeout=30.0)
        cmd(ser, "f.close()")
    finally:
        ser.close()
    elapsed = time.time() - t0
    ok = ("PUT_SIZE %d" % len(raw)) in out
    return {
        "local": local,
        "remote": remote,
        "bytes": len(raw),
        "sha256": want,
        "size_ok": ok,
        "board_size": out.strip().split("PUT_SIZE")[-1].strip().splitlines()[0] if "PUT_SIZE" in out else None,
        "chunk": chunk,
        "paced": paced,
        "elapsed_s": round(elapsed, 1),
        "rate_Bps": round(len(raw) / max(elapsed, 1e-6), 0),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("local")
    ap.add_argument("remote")
    ap.add_argument("--chunk", type=int, default=2048)
    ap.add_argument("--paced", type=float, default=0.0)
    args = ap.parse_args()
    info = put(args.port, args.local, args.remote, args.chunk, args.paced)
    print(info)
    return 0 if info["size_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())