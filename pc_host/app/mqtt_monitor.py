"""Real MQTT monitor for K230 detection frames.

This is the PC-side receiver for the P4/C5 bridge. It deliberately does not
pretend to be a finished GUI: it validates and records real
``k230.detection.v1`` messages from MQTT, and prints one compact row per frame.

Usage:
    python -m pc_host.app.mqtt_monitor --duration 30
    python -m pc_host.app.mqtt_monitor --broker test.mosquitto.org --topic "industrial/k230/+/detection"

The output JSONL keeps the raw payload plus ``received_at`` so a later UI or
report can replay exactly what the hardware sent.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pc_host.protocol.k230_detection import validate_json  # noqa: E402

try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - dependency error is a CLI error
    mqtt = None


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def compact_row(msg: dict) -> str:
    result = msg.get("result") or {}
    dets = msg.get("detections") or []
    labels = ",".join(str(d.get("label")) for d in dets) or "-"
    scores = ",".join(f"{float(d.get('score', 0)):.3f}" for d in dets[:3]) or "-"
    return (
        f"{msg.get('message_id', '-')} | status={result.get('status')} "
        f"| count={result.get('count')} | labels={labels} | scores={scores}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Subscribe to real K230 MQTT detection frames")
    parser.add_argument("--broker", default="test.mosquitto.org")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--topic", default="industrial/k230/+/detection")
    parser.add_argument("--duration", type=float, default=30.0, help="seconds; 0 means forever")
    parser.add_argument("--out", default="pc_host/storage/live_mqtt.jsonl")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args(argv)

    if mqtt is None:
        print("ERROR: paho-mqtt is not installed; run: python -m pip install paho-mqtt", file=sys.stderr)
        return 2

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_file = out_path.open("a", encoding="utf-8")
    stats = {"frames": 0, "invalid": 0}
    started = time.monotonic()

    def on_connect(client, userdata, flags, reason_code, properties=None):
        print(f"MQTT_CONNECTED broker={args.broker}:{args.port} rc={reason_code}", flush=True)
        client.subscribe(args.topic, qos=0)

    def on_message(client, userdata, mqtt_msg):
        received_at = now_iso()
        raw = mqtt_msg.payload.decode("utf-8", errors="replace")
        try:
            msg = json.loads(raw)
            errs = validate_json(msg)
        except Exception as exc:  # noqa: BLE001 - record malformed frames, do not crash
            stats["invalid"] += 1
            print(f"MQTT_INVALID {exc}", flush=True)
            return
        if errs:
            stats["invalid"] += 1
            print(f"MQTT_INVALID {errs[:2]}", flush=True)
            return
        stats["frames"] += 1
        record = {"received_at": received_at, "topic": mqtt_msg.topic, "raw": raw, "message": msg}
        out_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        out_file.flush()
        if not args.headless:
            print(f"MQTT_FRAME {compact_row(msg)}", flush=True)

    def on_disconnect(client, userdata, flags, reason_code, properties=None):
        print(f"MQTT_DISCONNECTED rc={reason_code}", flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="k230-pc-monitor")
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(min_delay=1, max_delay=5)
    client.connect(args.broker, args.port, keepalive=30)
    client.loop_start()
    try:
        while args.duration <= 0 or time.monotonic() - started < args.duration:
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()
        out_file.close()

    print(f"MQTT_SUMMARY frames={stats['frames']} invalid={stats['invalid']} out={out_path}", flush=True)
    return 0 if stats["frames"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())