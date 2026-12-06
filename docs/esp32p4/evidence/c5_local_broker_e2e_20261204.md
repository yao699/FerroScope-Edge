# C5 local broker end-to-end — 2026-12-04

## Result

K230 → P4 (COM18) → C5 (COM12) → local aedes (`192.168.0.106:1883`) → PC host: **valid=True**.

## Network

- PC WLAN: `205-1_5G_13F5_WiFi`, `192.168.0.106/24`
- C5 station: `205-1` 2.4G, `192.168.0.105`
- Broker: aedes listening on `0.0.0.0:1883`

## C5 firmware changes

- SSID: `205-1`
- MQTT URI: `mqtt://192.168.0.106:1883`
- UART1: TX GPIO5, RX GPIO4
- WPA2-Personal (current router); PMF not required
- Built with `idf.py --no-ccache` (IDF 5.5 ccache issue), flashed to COM12.

## Real frame

K230 T13 one software-trigger frame:

```text
T16_MESSAGE_ID k230-lp4-01:20250101_085401_3242145:1
T16_STATUS ok
T16_UPLOAD sent=true bytes=1284
T13_RESULT ok
T13_DET [{'score': 0.29395, 'label': 'crack', ...}]
```

PC host:

```text
MQTT_CONNECTED 127.0.0.1:1883 rc=Success
FRAME valid=True status=ok labels=crack score=0.29395
```

## Caveat

- One frame only; not a stability/latency claim.
- Board model is frozen v4; crack result is expected from the current baseline.
- Local broker runs in the user session, not a Windows service.