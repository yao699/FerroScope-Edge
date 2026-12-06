"""Serial upload with bounded retry for k230.detection.v1 (T16).

Two transports:
- ``stdout``: USB CDC / REPL stdout.  This is the only transport that works
  without extra wiring; it is also the one used by the T13/T16 runner.  Other
  log lines may be interleaved, so the host should keep only lines beginning
  with ``{`` and validate them with pc_host.protocol.k230_detection.
- ``uart``: a dedicated UART.  Pins are configurable because the K230 UART
  pinmux depends on the carrier board and is not verified for this build.
  Do not claim UART wiring PASS without a scope/loopback test.

There is no application-level ACK in the v1 line protocol.  Retries therefore
cover write exceptions/short writes only; a host that needs exactly-once
delivery must deduplicate by ``message_id``.
"""

try:
    import utime as time
except ImportError:  # CPython host tests
    import time

import protocol_v1


class StdoutTransport(object):
    def __init__(self, stream=None):
        if stream is None:
            import sys
            stream = sys.stdout
        self.stream = stream

    def write(self, data):
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        self.stream.write(data)
        flush = getattr(self.stream, "flush", None)
        if flush is not None:
            flush()
        return len(data.encode("utf-8"))


class UartTransport(object):
    def __init__(self, uart_id=1, baudrate=115200, tx=None, rx=None):
        from machine import UART, Pin
        kwargs = {"baudrate": baudrate}
        if tx is not None:
            kwargs["tx"] = Pin(int(tx))
        if rx is not None:
            kwargs["rx"] = Pin(int(rx))
        self.uart = UART(int(uart_id), **kwargs)

    def write(self, data):
        if not isinstance(data, bytes):
            data = data.encode("utf-8")
        written = self.uart.write(data)
        return written if written is not None else 0


def make_transport(kind="stdout", **kwargs):
    kind = (kind or "stdout").lower()
    if kind == "stdout":
        return StdoutTransport(kwargs.get("stream"))
    if kind == "uart":
        return UartTransport(
            uart_id=kwargs.get("uart_id", 1),
            baudrate=kwargs.get("baudrate", 115200),
            tx=kwargs.get("tx"),
            rx=kwargs.get("rx"),
        )
    raise ValueError("transport must be stdout or uart")


class Uploader(object):
    def __init__(self, transport, retries=3, retry_delay_ms=100):
        self.transport = transport
        self.retries = max(0, int(retries))
        self.retry_delay_ms = max(0, int(retry_delay_ms))

    def send(self, message):
        if not protocol_v1.is_uploadable(message):
            return {
                "sent": False,
                "reason": "no_trigger",
                "attempts": 0,
                "message_id": (message or {}).get("message_id"),
            }
        # F-01: is_uploadable() is tolerant (it normalizes raw values).  A
        # message mutated after build_v1 must be rejected against the raw
        # schema before anything is written.  This is the board-side
        # equivalent of pc_host.protocol.k230_detection.validate_message().
        verdict = protocol_v1.validate_upload_message(message, strict=True)
        if not verdict["ok"]:
            return {
                "sent": False,
                "reason": "schema_invalid",
                "attempts": 0,
                "message_id": (message or {}).get("message_id"),
                "validation_code": verdict["code"],
                "validation_path": verdict["path"],
            }
        line = protocol_v1.to_line(message) + "\n"
        if len(line.encode("utf-8")) > protocol_v1.MAX_LINE_BYTES:
            return {
                "sent": False,
                "reason": "schema_invalid",
                "attempts": 0,
                "message_id": (message or {}).get("message_id"),
                "validation_code": "V017_STREAM_LINE_INVALID",
                "validation_path": "$",
            }
        payload = line.encode("utf-8")
        errors = []
        attempts = 0
        offset = 0
        for index in range(self.retries + 1):
            attempts = index + 1
            try:
                # Only resend the unwritten suffix.  Re-sending the complete
                # frame after a short write would leave "half frame + full
                # frame" in the stream: one invalid JSON line.
                chunk = payload[offset:]
                written = self.transport.write(chunk)
                if written is None:
                    written = 0
                written = int(written)
                if written < 0:
                    written = 0
                if written > len(chunk):
                    written = len(chunk)
                offset += written
                if offset == len(payload):
                    return {
                        "sent": True,
                        "reason": "ok",
                        "attempts": attempts,
                        "message_id": message.get("message_id"),
                        "bytes": offset,
                    }
                errors.append("short write %r/%d" % (offset, len(payload)))
            except Exception as exc:
                errors.append(repr(exc))
            if index < self.retries and self.retry_delay_ms:
                time.sleep_ms(self.retry_delay_ms)
        return {
            "sent": False,
            "reason": "write_failed",
            "attempts": attempts,
            "message_id": message.get("message_id"),
            "errors": errors[-3:],
        }