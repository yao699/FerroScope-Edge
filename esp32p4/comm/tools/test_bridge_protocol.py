"""Host-side tests for the T19 P4 -> C5 bridge framing.

Run from the repository root:

    python -m unittest esp32p4.comm.tools.test_bridge_protocol -v

No board, broker or serial port is required.  These tests prove the frame
codec preserves the original detection JSON bytes, rejects corruption and
oversize input, and that the fixture is a valid k230.detection.v1 message.
They do not prove the P4/C5 UART link or MQTT delivery.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parents[2]
FIXTURE = TOOLS_DIR / "fixtures" / "detection_ok.json"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from esp32p4.comm.tools.bridge_protocol import (  # noqa: E402
    ACK_TIMEOUT,
    MAX_JSON_BYTES,
    Ack,
    C5Deduplicator,
    FrameError,
    decode_ack,
    decode_frames,
    detection_topic,
    encode_ack,
    encode_frame,
    iter_frames,
    retry_until_acked,
)


class BridgeFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = FIXTURE.read_bytes()
        cls.document = json.loads(cls.payload.decode("utf-8"))

    def test_round_trip_preserves_bytes(self) -> None:
        frame = encode_frame(1, self.payload, self.document["device"]["device_id"])
        decoded = decode_frames(frame)
        self.assertEqual(len(decoded), 1)
        self.assertEqual(decoded[0].seq, 1)
        self.assertEqual(decoded[0].device_id, "k230-lp4-01")
        self.assertEqual(decoded[0].payload, self.payload)

    def test_stream_split_at_every_boundary(self) -> None:
        encoded = encode_frame(42, self.payload, "k230-lp4-01")
        chunks = [encoded[i:i + 1] for i in range(len(encoded))]
        frames = list(iter_frames(chunks))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].payload, self.payload)

    def test_crc_mismatch_is_rejected(self) -> None:
        encoded = bytearray(encode_frame(2, self.payload, "k230-lp4-01"))
        encoded[-1] ^= 0x01
        with self.assertRaises(FrameError):
            decode_frames(bytes(encoded))

    def test_oversize_payload_is_rejected(self) -> None:
        with self.assertRaises(FrameError):
            encode_frame(3, b"x" * (MAX_JSON_BYTES + 1), "k230-lp4-01")

    def test_invalid_device_id_is_rejected(self) -> None:
        for bad in ("", "a" * 65, "bad/id", "bad id", "k230,01"):
            with self.assertRaises(FrameError):
                encode_frame(4, self.payload, bad)

    def test_topic_matches_protocol(self) -> None:
        self.assertEqual(
            detection_topic("k230-lp4-01"),
            "industrial/k230/k230-lp4-01/detection",
        )
        with self.assertRaises(FrameError):
            detection_topic("bad/id")

    def test_fixture_is_valid_v1(self) -> None:
        from pc_host.protocol.k230_detection import validate_file

        result = validate_file(str(FIXTURE))
        self.assertTrue(result.ok, getattr(result, "issues", result))


class AckAndRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = FIXTURE.read_bytes()

    def test_ack_round_trip(self) -> None:
        for status in ("OK", "NOMQTT", "CRC", "PUBFAIL", "DUP"):
            ack = decode_ack(encode_ack(7, status))
            self.assertEqual(ack, Ack(seq=7, status=status))
        self.assertEqual(decode_ack("KACK 9 OK\r\n"), Ack(seq=9, status="OK"))

    def test_bad_ack_is_rejected(self) -> None:
        for bad in (b"KACK 1 WAT\n", b"KACK x OK\n", b"KACK 1\n", b"NOACK 1 OK\n"):
            with self.assertRaises(FrameError):
                decode_ack(bad)
        with self.assertRaises(FrameError):
            encode_ack(1, "WAT")

    def test_ack_ok_on_first_attempt(self) -> None:
        ok, attempts = retry_until_acked(
            1, self.payload, "k230-lp4-01",
            lambda frame, attempt: Ack(seq=1, status="OK"),
        )
        self.assertTrue(ok)
        self.assertEqual([a.status for a in attempts], ["OK"])
        self.assertEqual([a.attempt for a in attempts], [1])

    def test_lost_ack_is_retried_same_seq(self) -> None:
        seen: list[bytes] = []

        def ack(frame: bytes, attempt: int) -> Ack | None:
            seen.append(frame)
            return None if attempt == 1 else Ack(seq=5, status="OK")

        ok, attempts = retry_until_acked(5, self.payload, "k230-lp4-01", ack, retries=2)
        self.assertTrue(ok)
        self.assertEqual([a.status for a in attempts], [ACK_TIMEOUT, "OK"])
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0], seen[1])  # exact same frame is retransmitted

    def test_duplicate_publish_is_acknowledged_without_republish(self) -> None:
        dedupe = C5Deduplicator()
        self.assertTrue(dedupe.accept(11))
        self.assertFalse(dedupe.accept(11))
        self.assertTrue(dedupe.accept(12))

        ok, attempts = retry_until_acked(
            11, self.payload, "k230-lp4-01",
            lambda frame, attempt: Ack(seq=11, status="DUP"),
        )
        self.assertTrue(ok)
        self.assertEqual([a.status for a in attempts], ["DUP"])

    def test_retry_budget_exhausted(self) -> None:
        ok, attempts = retry_until_acked(
            3, self.payload, "k230-lp4-01",
            lambda frame, attempt: None, retries=2,
        )
        self.assertFalse(ok)
        self.assertEqual([a.status for a in attempts], [ACK_TIMEOUT] * 3)
        self.assertEqual({a.seq for a in attempts}, {3})


if __name__ == "__main__":
    unittest.main()