#!/usr/bin/env python3
"""Offline protocol tests for capture_serial.py (no board required).

Run with an interpreter that has pyserial installed (the ESP-IDF Python env
does, because esptool depends on it):

    python test_capture_serial.py
"""

from __future__ import annotations

import struct
import unittest
import zlib

import capture_serial as cs

JPEG = b"\xff\xd8" + b"\x11" * 64 + b"\xff\xd9"


def make_frame(index: int = 0, end_magic: int = cs.END_MAGIC) -> bytes:
    header = cs.HEADER.pack(
        cs.MAGIC, 1, index, 1280, 960, len(JPEG), zlib.crc32(JPEG) & 0xFFFFFFFF, 1280 * 960 * 2, 1234
    )
    return header + JPEG + struct.pack("<I", end_magic)


class FakeSerial:
    def __init__(self, data: bytes):
        self.data = bytearray(data)

    def read(self, size: int) -> bytes:
        out = bytes(self.data[:size])
        del self.data[:size]
        return out


class ProtocolTest(unittest.TestCase):
    def test_reads_frame_after_text_logs(self) -> None:
        stream = b"I (123) p4_camera: CAMERA_MEMORY stage=allocated\r\n" + make_frame(3)
        frame = cs.read_frame(FakeSerial(stream), bytearray(), 10_000_000_000.0)
        self.assertIsNotNone(frame)
        assert frame is not None
        self.assertEqual(frame["index"], 3)
        self.assertEqual(frame["width"], 1280)
        self.assertEqual(frame["height"], 960)
        self.assertEqual(frame["jpeg"], JPEG)
        self.assertEqual(frame["crc"], zlib.crc32(JPEG) & 0xFFFFFFFF)

    def test_rejects_bad_end_marker(self) -> None:
        stream = make_frame(0, end_magic=0xDEADBEEF)
        with self.assertRaises(ValueError):
            cs.read_frame(FakeSerial(stream), bytearray(), 10_000_000_000.0)

    def test_incomplete_stream_returns_none(self) -> None:
        stream = make_frame(0)[:-2]
        self.assertIsNone(cs.read_frame(FakeSerial(stream), bytearray(), 0.01))


if __name__ == "__main__":
    unittest.main(verbosity=2)