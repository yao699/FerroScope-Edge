"""Publish one real K230 v1 JSON to a public/local MQTT broker for host testing.

This is a test fixture, not the production bridge. It lets the PC host's MQTT
path be verified without P4/C5 hardware.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import paho.mqtt.client as mqtt


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--broker", default="test.mosquitto.org")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--topic", default="industrial/k230/host-test/detection")
    p.add_argument("--payload", required=True)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--interval", type=float, default=1.0)
    args = p.parse_args()

    payload = Path(args.payload).read_bytes()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.broker, args.port, 30)
    client.loop_start()
    for i in range(args.repeat):
        info = client.publish(args.topic, payload, qos=0)
        info.wait_for_publish(timeout=10)
        print(f"PUBLISHED {args.topic} bytes={len(payload)} mid={info.mid}", flush=True)
        if i + 1 < args.repeat:
            time.sleep(args.interval)
    client.loop_stop()
    client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())