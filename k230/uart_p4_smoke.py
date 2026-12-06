"""K230 UART2 synthetic k230.detection.v1 sender.

Wiring (D-017):
  K230 JP1-10 GPIO44 / UART2_TXD -> P4 J2-38 GPIO23 / UART2_RX
  K230 JP1-2 GND                 -> P4 J2-6 GND

This script is a link smoke test only; it does not run the camera or KPU.
Run from CanMV IDE or:
  python -m mpremote connect COM16 run k230/uart_p4_smoke.py
"""

import time
from machine import UART, Pin

JSON = (
    '{"schema":"k230.detection.v1",'
    '"device":{"device_id":"k230-test-01"},'
    '"trigger":{"trigger_id":"syn-0001",'
    '"trigger_timestamp":"2026-12-02T13:55:00+08:00"},'
    '"image":{"image_sha256":"0000000000000000000000000000000000000000000000000000000000000000",'
    '"image_bytes":1},'
    '"detections":[],"timing":{"capture_latency_ms":1}}'
)


def main():
    uart = UART(2, baudrate=115200, tx=Pin(44), rx=Pin(45))
    print("K230_UART_READY uart=2 tx=44 rx=45 baud=115200")
    for i in range(1, 6):
        n = uart.write((JSON + "\n").encode())
        print("K230_UART_SENT seq=%d bytes=%s" % (i, n))
        time.sleep(2)
    print("K230_UART_DONE")


main()