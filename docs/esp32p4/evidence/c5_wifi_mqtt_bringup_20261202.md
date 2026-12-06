# C5 Wi-Fi / MQTT Bring-up — 2026-12-02

Status: PARTIAL — Wi-Fi 与 MQTT 连接已实测；KDET→publish 尚未实测（无 P4/K230 UART 输入）。

## 设备

- Port: COM12
- Chip: ESP32-C5HF4 (revision v1.0), 4 MB flash
- MAC: d0:cf:13:ff:e1:f3:50
- IDF: v5.5 (commit 8c750b088c7cd857d079c0eeb495da199b359461)
- Firmware: c5_mqtt_bridge, build_55, bin 1,065,024 B

## 配置

- SSID: configured via local untracked sdkconfig (not recorded here)
- Broker: `mqtt://test.mosquitto.org:1883`
- Topic prefix: `industrial/k230`
- Client ID: `c5-bridge-e1f350`

## 实测日志（节选）

```text
I (1361) C5_BRIDGE: C5_WIFI status=STA_START ssid=<redacted>
I (15173) wifi:connected with <redacted>, aid = 12, channel 149, BW20
I (15226) wifi:security: WPA2-PSK, phy:ac, rssi:-87
I (19027) esp_netif_handlers: sta ip: 192.168.43.118, mask: 255.255.255.0, gw: 192.168.43.1
I (19027) C5_BRIDGE: C5_WIFI status=CONNECTED ip=192.168.43.118
I (19030) C5_BRIDGE: C5_MQTT start client_id=c5-bridge-e1f350 uri=mqtt://test.mosquitto.org:1883 port=0 username=(anonymous)
I (20881) C5_BRIDGE: C5_MQTT status=CONNECTED uri=mqtt://test.mosquitto.org:1883 port=0 client_id=c5-bridge-e1f350
```

## 判定

- Wi-Fi: PASS (2.4/5 GHz AP, WPA2-PSK, IP 192.168.43.118)
- MQTT TCP/TLS: PASS for `mqtt://test.mosquitto.org:1883` (anonymous)
- KDET frame → publish: UNVERIFIED — no P4/K230 UART source connected
- Credentials: stored only in local untracked `sdkconfig`; do not commit
- `header_oversize` / `bad_hdr` logs: floating RX noise, not link success

## 后续

1. Connect P4 UART TX/RX ↔ C5 UART1 RX/TX with common GND; or K230 UART TX → C5 UART1 RX.
2. Send a valid `KDET <seq> <len> <crc32> <device_id>` frame and verify `C5_BRIDGE_PUB` + broker receive.
3. For demo, replace public broker with local Mosquitto; record broker IP/port and firewall rule.