"""Minimal serial file transfer for CanMV K230 normal REPL.

mpremote 1.29 raw-paste fails on this board (`unexpected read during raw
paste: b''`), but the normal REPL accepts short exec lines.  This tool writes a
file in base64 chunks and verifies its size.  It does not fake any board data.

Usage:
    python k230/datasets/raw/_tools/serial_put.py COM16 local.py /sdcard/local.py
"""

import base64
import os
import sys
import time

import serial


def _read_until(ser, marker=b">>> ", timeout=15.0):
    deadline = time.time() + timeout
    data = b""
    while time.time() < deadline:
        chunk = ser.read(4096)
        if chunk:
            data += chunk
            if marker in data:
                return data
        else:
            time.sleep(0.02)
    return data


def _cmd(ser, line, timeout=15.0):
    ser.write(line.encode("utf-8") + b"\r")
    ser.flush()
    data = _read_until(ser, timeout=timeout)
    text = data.decode("utf-8", "replace")
    if "Traceback" in text or "Error" in text:
        raise RuntimeError("board command failed:\n%s" % text)
    return text


def put(port, local, remote, chunk=120):
    data = open(local, "rb").read()
    b64 = base64.b64encode(data).decode("ascii")
    ser = serial.Serial(port, 115200, timeout=0.2)
    try:
        ser.write(b"\r\x03\r")
        ser.flush()
        time.sleep(0.3)
        ser.read(4096)
        _cmd(ser, "import ubinascii, os")
        _cmd(ser, "f=open(%r,'wb')" % remote)
        for i in range(0, len(b64), chunk):
            part = b64[i:i + chunk]
            _cmd(ser, "_=f.write(ubinascii.a2b_base64('%s'))" % part)
        _cmd(ser, "f.close()")
        out = _cmd(ser, "print('PUT_SIZE', os.stat(%r)[6])" % remote)
        if ("PUT_SIZE %d" % len(data)) not in out:
            raise RuntimeError("size mismatch; expected %d; output=%r" % (len(data), out))
        print("PUT_OK %s %s bytes" % (remote, len(data)))
    finally:
        ser.close()


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    put(sys.argv[1], sys.argv[2], sys.argv[3])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())