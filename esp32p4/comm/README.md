# ESP32-P4 / ESP32-C5 communication bridge

Status: **BUILD_PASSED, C5 FLASHED, APP RUNTIME BLOCKED (UNVERIFIED)**.
Both firmware projects build with ESP-IDF 5.4.4 (`esp32c5` is a preview
target). On 2026-12-02 the shared CH343 downloader was moved from the P4 to
the C5 J7 header, so COM12 was the C5 during this test. The C5
(ESP32-C5HF4, rev v1.0, 4 MB flash, no PSRAM) accepted the patched image and
the bootloader loaded the app, but the app resets with a TG1 watchdog at about
268 ms, before `C5_BRIDGE_READY`; see `docs/esp32p4/evidence/05`–`07`. No
C5 Wi-Fi association, MQTT publish, app-level UART frame, or end-to-end
P4↔C5 frame has been observed. The P4 serial port was not available during
this test. This directory does **not** capture images and does **not** run
inference (D-006: only the K230 produces vision results).

| Path | Purpose |
|---|---|
| `p4_k230_bridge/` | P4: receive one-line `k230.detection.v1` JSON on UART2, validate schema/device_id, forward unchanged to C5 on UART1, wait for `KACK`, retry on timeout. |
| `c5_mqtt_bridge/` | C5: receive `KDET` frames on UART1, verify length/CRC32, de-duplicate, publish the original JSON to `industrial/k230/<device_id>/detection` (QoS 1, retain 0), ACK, and reconnect Wi-Fi/MQTT. |
| `p4_uart_smoke/`, `c5_mqtt_smoke/` | T46 bring-up firmware; retained as history. |
| `tools/idf_build_capture.ps1` | ASCII-HOME/ccache workaround + UTF-8 build log + bin SHA/exit code. |
| `tools/capture_serial.py` | Timestamped UTF-8 serial capture. |
| `tools/bridge_protocol.py` | Host codec, ACK parser, deduplicator, retry model. |
| `tools/test_bridge_protocol.py` | 13 host tests: normal frame, bad CRC, lost ACK/retry, duplicate, oversize, device_id, topic. |
| `tools/run_host_tests.py` | Runs the tests and writes evidence `docs/evidence/08_host_bridge_tests.txt`. |
| `docs/evidence/` | Historical build/flash logs from the offline phase. Current hardware evidence is under `docs/esp32p4/evidence/` (repository root). |

## P4 → C5 frame

```
KDET <seq> <len> <crc32_hex> <device_id>\n
<len bytes of the original UTF-8 JSON, no trailing newline>
```

- `seq`: starts at 1, increments once per K230 line; retries reuse it.
- `len`: 1..16384; payload is byte-for-byte the input JSON.
- `crc32`: ESP-ROM CRC32-LE, init 0 (identical to `zlib.crc32`).
- `device_id`: `^[A-Za-z0-9._-]{1,64}$` from top-level `device.device_id`.

C5 replies on the same UART:

```
KACK <seq> OK|NOMQTT|CRC|PUBFAIL|DUP\n
```

`OK` and `DUP` are terminal success. A missing ACK or `NOMQTT`/`CRC`/
`PUBFAIL` causes another attempt of the **same** seq, up to
`COMM_P4_RETRY_COUNT` retries (`COMM_P4_ACK_TIMEOUT_MS` each). C5 remembers
the last successfully published seq; a retry after a lost ACK is answered
`DUP` and is **not** published twice. After a successful publish, C5 sets
the topic from the prefix and device_id and publishes the original bytes
unchanged.

## MQTT configuration (C5)

Set locally, never commit real credentials:

| Kconfig | Default | Meaning |
|---|---|---|
| `COMM_C5_WIFI_SSID` | `""` | Empty or `CHANGE_ME` ⇒ `C5_WIFI status=BLOCKED reason=wifi_credentials_missing`; UART receiver still runs. |
| `COMM_C5_WIFI_PASSWORD` | `""` | Empty = open network. |
| `COMM_C5_WIFI_RETRY_MIN_MS` / `MAX_MS` | `1000` / `30000` | Exponential reconnect backoff (capped). |
| `COMM_C5_MQTT_URI` | `mqtt://test.mosquitto.org:1883` | Public broker for a smoke run only. |
| `COMM_C5_MQTT_PORT` | `0` | `0` = port from URI; >0 overrides. |
| `COMM_C5_MQTT_USERNAME` / `PASSWORD` | `""` | Anonymous when empty. |
| `COMM_C5_MQTT_CLIENT_ID` | `""` | Empty ⇒ `c5-bridge-<last 3 MAC bytes>`. |
| `COMM_C5_TOPIC_PREFIX` | `industrial/k230` | Final topic `<prefix>/<device_id>/detection`. |

The MQTT client runs with keepalive 30 s, `reconnect_timeout_ms=3000`, and
automatic reconnect enabled; Wi-Fi disconnects are reconnected by a task with
backoff. Logs never print the password.

## Pins (DRAFT — not approved, not wired)

| Link | P4 | C5 |
|---|---|---|
| P4←K230 JSON | GPIO23 = UART2_RX (J2-38) ← K230 GPIO44 (JP1-10) | — |
| UART TX | GPIO10 = U1TXD (J2-37) → | GPIO26 = U1RXD (J2-12) |
| UART RX | GPIO11 = U1RXD (J2-30) ← | GPIO27 = U1TXD (J2-10) |
| GND | J2 GND | J2 GND |

3.3 V TTL only. P4 UART0 (GPIO37/38) and C5 UART0 (GPIO11/12, J7) stay
reserved for console/flashing. P4 GPIO23 is also an alarm-output candidate in
the pin map; **do not wire until hardware/Lead approves D-004 use.**

## Build

Known-good checkout on this host:
`D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4` (ESP-IDF 5.4.4).

```powershell
# P4
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
  -ProjectPath esp32p4/comm/p4_k230_bridge `
  -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
  -Target esp32p4 -Clean `
  -LogPath esp32p4/comm/docs/evidence/10_p4_bridge_rebuild.txt

# C5 (preview target)
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
  -ProjectPath esp32p4/comm/c5_mqtt_bridge `
  -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
  -Target esp32c5 -Preview -Clean `
  -LogPath esp32p4/comm/docs/evidence/09_c5_bridge_rebuild.txt
```

The default C5 build has an empty SSID. Because that path returns before
starting Wi-Fi/MQTT, the linker drops those functions and the image is small
(~185 KiB). The source still compiles the full Wi-Fi/MQTT configuration path;
set a real SSID locally and rebuild to exercise it at runtime.

### C5 rev v1.0 and IDF 5.4.4

IDF 5.4.4's preview C5 support advertises `ESP32C5_REV_MAX_FULL=99`, while the
board reports **rev v1.0**. A normal `esptool write_flash` refuses the image
with `bootloader.bin requires chip revision v0.99 or lower`. For this bring-up
only, the local IDF file
`components/esp_hw_support/port/esp32c5/Kconfig.hw_support` was changed from
`default 99` to `default 100` (backup kept in `%TEMP%`), then the project was
rebuilt. `--force` alone is not sufficient: the bootloader still rejects the
image at boot. This is an **environment patch**, not a project change; the
official fix is a newer IDF release that supports C5 rev v1.0. The patched
bootloader now accepts and loads the app, but the app resets as described at
the top of this file, so C5 runtime remains BLOCKED.

## Host tests

```powershell
python esp32p4/comm/tools/run_host_tests.py
```

Expected: 13 tests, `FAILURES=0`, `ERRORS=0`, `EXIT_CODE=0`; current log is
`docs/esp32p4/evidence/08_host_bridge_tests.txt` (repository root).

## C5 J7 flashing / commissioning

See [`../../docs/esp32p4/runbook_c5_j7_flash.md`](../../docs/esp32p4/runbook_c5_j7_flash.md).
It covers the 3.3 V USB-TTL adapter, crossed TX/RX, GND, BOOT/EN timing,
`esptool --chip esp32c5`, and the prohibition on connecting J7-7 (5 V) to a
USB-TTL adapter.

## Limitations

- P4↔C5 UART, ACK/retry, Wi-Fi association and MQTT publish/subscribe are
  **UNVERIFIED** on hardware. The P4 serial port was unavailable; the C5 app
  resets in early startup before its bridge task or UART1 setup can run.
- The C5 image is a preview-target build of IDF 5.4.4 with a local max-chip-rev
  patch. It is flashed and the bootloader loads it, but app runtime is BLOCKED.
- P4 GPIO23 / C5 GPIO26/27 / K230 GPIO44 allocations remain DRAFT and require
  hardware/Lead approval before wiring.
- No Wi-Fi credentials or private broker were used; the public broker in the
  defaults is a smoke-test placeholder only.