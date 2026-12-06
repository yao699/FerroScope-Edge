"""Reference codec for the T19 P4 -> C5 detection frame.

The P4 firmware sends:

    KDET <seq> <len> <crc32_hex> <device_id>\\n
    <len bytes of the original UTF-8 JSON, unchanged>

The C5 firmware reads exactly <len> bytes, checks CRC32 (ESP-ROM CRC32-LE,
init 0, same polynomial as zlib.crc32) and publishes the bytes unchanged.
This module mirrors that framing on the host so the bridge can be tested
without either board, and so captured frames can be verified offline.

It is not a second protocol: the payload remains k230.detection.v1.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass
from typing import Callable, Iterable

MAGIC = b"KDET"
MAX_JSON_BYTES = 16384
MAX_HEADER_BYTES = 192
DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
ACK_STATUSES = frozenset({"OK", "NOMQTT", "CRC", "PUBFAIL", "DUP"})
TERMINAL_ACK_STATUSES = frozenset({"OK", "DUP"})
ACK_TIMEOUT = "TIMEOUT"


class FrameError(ValueError):
    """A malformed or unsupported bridge frame."""


@dataclass(frozen=True)
class Frame:
    seq: int
    device_id: str
    payload: bytes
    crc32: int


def crc32(data: bytes) -> int:
    """Return the same CRC32 value as esp_rom_crc32_le(0, data, len)."""
    return zlib.crc32(data) & 0xFFFFFFFF


def validate_device_id(device_id: str) -> None:
    if not DEVICE_ID_RE.fullmatch(device_id):
        raise FrameError(f"invalid device_id: {device_id!r}")


def detection_topic(device_id: str, prefix: str = "industrial/k230") -> str:
    """Return the protocol topic for one K230 device."""
    validate_device_id(device_id)
    return f"{prefix}/{device_id}/detection"


@dataclass(frozen=True)
class Ack:
    seq: int
    status: str


@dataclass(frozen=True)
class SendAttempt:
    seq: int
    attempt: int
    status: str

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_ACK_STATUSES


def encode_ack(seq: int, status: str) -> bytes:
    """Encode one C5 acknowledgment line."""
    if status not in ACK_STATUSES:
        raise FrameError(f"invalid ack status: {status!r}")
    if seq < 1 or seq > 0xFFFFFFFF:
        raise FrameError(f"seq out of range: {seq}")
    return f"KACK {seq} {status}\n".encode("ascii")


def decode_ack(line: bytes | str) -> Ack:
    """Parse ``KACK <seq> <status>`` (a trailing CR/LF is optional)."""
    text = line.decode("ascii") if isinstance(line, (bytes, bytearray)) else line
    parts = text.strip().split()
    if len(parts) != 3 or parts[0] != "KACK":
        raise FrameError(f"bad ack line: {text!r}")
    try:
        seq = int(parts[1])
    except ValueError as exc:
        raise FrameError(f"bad ack seq: {text!r}") from exc
    status = parts[2]
    if status not in ACK_STATUSES:
        raise FrameError(f"bad ack status: {status!r}")
    if seq < 1 or seq > 0xFFFFFFFF:
        raise FrameError(f"ack seq out of range: {seq}")
    return Ack(seq=seq, status=status)


class C5Deduplicator:
    """Mirror the C5 duplicate rule for host-side link tests.

    The C5 publishes a sequence once and answers a repeat with ``DUP``.  Only
    the most recent published sequence is remembered; sequence numbers are
    monotonic on the P4, so this is sufficient for a retry of the last frame.
    """

    def __init__(self) -> None:
        self.last_seq: int | None = None

    def accept(self, seq: int) -> bool:
        if self.last_seq == seq:
            return False
        self.last_seq = seq
        return True


def retry_until_acked(
    seq: int,
    payload: bytes,
    device_id: str,
    ack_for_attempt: Callable[[bytes, int], Ack | None],
    retries: int = 2,
) -> tuple[bool, list[SendAttempt]]:
    """Model the P4 retry loop.

    ``ack_for_attempt`` receives the exact frame bytes and the 1-based attempt
    number, and returns an :class:`Ack`, or ``None`` for a lost/timed-out
    response.  The same sequence number is reused for every retry.
    """
    if retries < 0 or retries > 5:
        raise ValueError("retries must be between 0 and 5")

    attempts: list[SendAttempt] = []
    for attempt in range(1, retries + 2):
        frame = encode_frame(seq, payload, device_id)
        ack = ack_for_attempt(frame, attempt)
        status = ACK_TIMEOUT if ack is None else ack.status
        attempts.append(SendAttempt(seq=seq, attempt=attempt, status=status))
        if status in TERMINAL_ACK_STATUSES:
            return True, attempts
    return False, attempts


def encode_frame(seq: int, payload: bytes, device_id: str) -> bytes:
    """Encode one frame, preserving payload bytes exactly."""
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError("payload must be bytes")
    if seq < 1 or seq > 0xFFFFFFFF:
        raise FrameError(f"seq out of range: {seq}")
    if not payload:
        raise FrameError("empty payload")
    if len(payload) > MAX_JSON_BYTES:
        raise FrameError(f"payload exceeds {MAX_JSON_BYTES} bytes")
    validate_device_id(device_id)

    crc = crc32(payload)
    header = f"KDET {seq} {len(payload)} {crc:08X} {device_id}\n".encode("ascii")
    if len(header) > MAX_HEADER_BYTES:
        raise FrameError("header too long")
    return header + bytes(payload)


def decode_frames(data: bytes) -> list[Frame]:
    """Decode zero or more frames from one contiguous byte stream."""
    frames: list[Frame] = []
    pos = 0
    while pos < len(data):
        nl = data.find(b"\n", pos)
        if nl < 0:
            raise FrameError("truncated header: no newline")
        header = data[pos:nl]
        if len(header) > MAX_HEADER_BYTES:
            raise FrameError("header too long")
        parts = header.split(b" ")
        if len(parts) != 5 or parts[0] != MAGIC:
            raise FrameError(f"bad header: {header!r}")
        try:
            seq = int(parts[1])
            length = int(parts[2])
            expected_crc = int(parts[3], 16)
            device_id = parts[4].decode("ascii")
        except (ValueError, UnicodeDecodeError) as exc:
            raise FrameError(f"bad header fields: {header!r}") from exc
        validate_device_id(device_id)
        if length < 1 or length > MAX_JSON_BYTES:
            raise FrameError(f"bad payload length: {length}")

        body_start = nl + 1
        body_end = body_start + length
        if body_end > len(data):
            raise FrameError("truncated payload")
        payload = data[body_start:body_end]

        actual_crc = crc32(payload)
        if actual_crc != expected_crc:
            raise FrameError(
                f"crc mismatch: got {actual_crc:08X}, want {expected_crc:08X}"
            )

        frames.append(Frame(seq=seq, device_id=device_id, payload=payload,
                            crc32=actual_crc))
        pos = body_end
    return frames


def iter_frames(chunks: Iterable[bytes]) -> Iterable[Frame]:
    """Decode frames from a stream split at arbitrary byte boundaries."""
    buffer = b""
    for chunk in chunks:
        buffer += chunk
        while True:
            nl = buffer.find(b"\n")
            if nl < 0:
                break
            header = buffer[:nl]
            try:
                parts = header.split(b" ")
                if len(parts) != 5 or parts[0] != MAGIC:
                    raise FrameError(f"bad header: {header!r}")
                length = int(parts[2])
                if length < 1 or length > MAX_JSON_BYTES:
                    raise FrameError(f"bad payload length: {length}")
            except (ValueError, FrameError):
                # Drop the bad header and resynchronise on the next newline.
                buffer = buffer[nl + 1:]
                continue
            end = nl + 1 + length
            if len(buffer) < end:
                break
            frame_bytes = buffer[:end]
            buffer = buffer[end:]
            yield decode_frames(frame_bytes)[0]