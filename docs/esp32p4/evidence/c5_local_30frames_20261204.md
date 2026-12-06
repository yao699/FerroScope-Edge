# C5 local broker 30-frame run — 2026-12-04

## Result

- K230 → P4 → C5 → local aedes (`192.168.0.106:1883`) → PC host.
- PC host DB: **31 rows, 31 valid, 0 invalid**.
- Status: `ok` 15 (crack), `no_detection` 16.
- One extra row is a residual/boundary frame; the loop sent 30 frames.
- PC host MQTT subscription QoS was changed from 0 to 1 before this run.

## Network

```text
PC:  192.168.0.106  (205-1_5G_13F5_WiFi)
C5:  192.168.0.105  (205-1, 2.4G)
Broker: aedes 0.0.0.0:1883
```

## Caveats

- Model is frozen v4; crack detections are expected baseline behavior, not a final accuracy claim.
- The host process used a 420 s headless window and was stopped after the run.
- The local broker is a user-session aedes process, not a Windows service.