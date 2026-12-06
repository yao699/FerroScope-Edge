# C5 J7 flashing and commissioning runbook (T56)

Status: **DRAFT / bring-up only**. The C5 is reachable on the shared CH343
downloader at COM12 when that cable is plugged into the C5 J7 header, not the
P4. Always identify the chip before flashing; the same COM port may be a P4 on
the previous cable position.

## 1. Safety and wiring

| J7 pin | Signal | Direction / use |
|---|---|---|
| 1 | GND | Common ground with the 3.3 V USB-TTL adapter |
| 2 | C5_IO28_BOOT | Hold low at reset to enter download mode |
| 3 | C5_EN | Pull low briefly to reset; release to run |
| 4 | C5_U0RXD | C5 receive; adapter TX → this pin |
| 5 | C5_U0TXD | C5 transmit; adapter RX ← this pin |
| 6 | NC | Do not connect |
| 7 | VCC_5V | **Do not connect to a USB-TTL adapter** |

- Use a **3.3 V TTL** adapter only. Cross TX/RX (adapter TX → J7-4, adapter
  RX ← J7-5) and connect GND. Do not connect J7-7 (5 V) to the adapter.
- The CH343 downloader already used for the P4 has an auto-reset circuit and
  works on J7; a manual adapter needs the BOOT/EN sequence in section 3.
- C5 UART0 (GPIO11/12) is the console and download UART. The bridge application
  uses UART1 on GPIO27 (TX) / GPIO26 (RX), so P4↔C5 traffic does not share the
  console pins.

## 2. Identify the target (never assume COM12 is a P4)

Use the IDF 5.4.4 Python environment (esptool 4.14.0):

```powershell
$py = 'D:\espidf\Espressif5.4\python_env\idf5.4_py3.11_env\Scripts\python.exe'
& $py -m esptool --chip esp32c5 -p COM12 -b 460800 chip_id
& $py -m esptool --chip esp32c5 -p COM12 -b 460800 flash_id
```

Expected for the current C5:

```text
Chip is ESP32-C5HF4 (revision v1.0)
MAC: d0:cf:13:ff:fe:e1:f3:50
Detected flash size: 4MB
```

If the chip is an ESP32-P4 instead, stop: this runbook does not apply.

## 3. Manual download-mode sequence (only if auto-reset fails)

1. Connect J7-2 (BOOT) to GND.
2. Briefly connect J7-3 (EN) to GND, then release EN while BOOT stays low.
3. Release J7-2 (BOOT).
4. Run `esptool chip_id`; it should connect. If not, repeat.

After flashing, a hard reset (release EN or `--after hard_reset`) starts the
application.

## 4. Build and flash the C5 bridge

Build with ESP-IDF 5.4.4, preview target `esp32c5`, ASCII home path:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File esp32p4/comm/tools/idf_build_capture.ps1 `
  -ProjectPath esp32p4/comm/c5_mqtt_bridge `
  -IdfPath D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4 `
  -Target esp32c5 -Preview -Clean `
  -LogPath esp32p4/comm/docs/evidence/09_c5_bridge_rebuild.txt
```

Offsets come from `esp32p4/comm/c5_mqtt_bridge/build/flash_args`; do not guess:

```text
--flash_mode dio --flash_freq 80m --flash_size 4MB
0x2000 bootloader/bootloader.bin
0x8000 partition_table/partition-table.bin
0x10000 c5_mqtt_bridge.bin
```

Flash from the build directory with those exact offsets:

```powershell
Push-Location esp32p4/comm/c5_mqtt_bridge/build
& $py -m esptool --chip esp32c5 -p COM12 -b 460800 `
  --before default_reset --after hard_reset write_flash `
  --flash_mode dio --flash_freq 80m --flash_size 4MB `
  0x2000 bootloader/bootloader.bin `
  0x8000 partition_table/partition-table.bin `
  0x10000 c5_mqtt_bridge.bin
Pop-Location
```

## 5. C5 rev v1.0 caveat on IDF 5.4.4

IDF 5.4.4 advertises a maximum C5 revision of v0.99. The board reports v1.0,
so a normal flash is refused:

```text
bootloader/bootloader.bin requires chip revision v0.99 or lower
(this chip is revision v1.0). Use --force to flash anyway.
```

`--force` writes the image, but the bootloader then rejects it at boot. The
T56 bring-up used a **local, documented IDF patch** (not a repository change):

```text
D:\espidf\Espressif5.4\frameworks\esp-idf-v5.4\components\esp_hw_support\port\esp32c5\Kconfig.hw_support
  config ESP32C5_REV_MAX_FULL
      default 99   ->   default 100
```

After the patch, rebuild cleanly; `sdkconfig` must show
`CONFIG_ESP32C5_REV_MAX_FULL=100` and `CONFIG_ESP_REV_MAX_FULL=100`. With a
newer IDF that supports C5 rev v1.0 this patch should not be needed. The patch
only changes the image's max-revision metadata; it does not add silicon
support, which is why the app still must be validated on hardware.

The patch only gets the bootloader to load the image. In the T56 test the app
then reset with `TG1_WDT_HPSYS` at about 268 ms, before `app_main`; an
unmodified ESP-IDF `hello_world` built with the same IDF reset identically.
This means the blocker is in the IDF 5.4.4 C5 preview runtime, not in the
bridge application. See `docs/esp32p4/evidence/05_c5_boot_patched_com12.txt`
and `docs/esp32p4/evidence/09_c5_hello_control.txt`.

## 6. Capture 115200 boot log

```powershell
$py -m serial.tools.miniterm COM12 115200
```

Or use `esp32p4/comm/tools/capture_serial.py`. The C5 console is 115200 8N1.
Do not expect `C5_BRIDGE_READY` until the app runtime issue is resolved.

## 7. Acceptance checklist

- [ ] `chip_id` shows ESP32-C5HF4 rev v1.0 and MAC `d0:cf:13:ff:fe:e1:f3:50`.
- [ ] `flash_id` shows 4 MB.
- [ ] `flash_args` offsets match section 4.
- [ ] `write_flash` exits 0 and verifies hashes.
- [ ] Boot log shows bootloader loading the app from `0x10000`.
- [ ] Boot log shows `C5_BRIDGE_READY` and `C5_BRIDGE_CONFIG`.
- [ ] With no SSID, log shows `C5_WIFI status=BLOCKED reason=wifi_credentials_missing`.
- [ ] With a real SSID locally, Wi-Fi connects and MQTT publishes; never commit credentials.
- [ ] P4↔C5 UART frame and `KACK` observed only after the P4 bridge is running.

Current T56 result: the first five items passed; the last five are
**UNVERIFIED** (the app resets with a TG1 watchdog before `C5_BRIDGE_READY`,
including the unmodified `hello_world` control). Do not mark Wi-Fi, MQTT, or
end-to-end UART as passed until these are observed.

## 8. Evidence index

- `docs/esp32p4/evidence/01_c5_probe_com12.txt` — chip/flash identification.
- `docs/esp32p4/evidence/02_c5_flash_com12.txt` — normal flash refusal.
- `docs/esp32p4/evidence/03_c5_flash_force.txt` — `--force` write (diagnostic only).
- `docs/esp32p4/evidence/04_c5_boot_com12.txt` — bootloader revision rejection.
- `docs/esp32p4/evidence/05_c5_flash_patched.txt` — patched image flash, exit 0.
- `docs/esp32p4/evidence/05_c5_boot_patched_com12.txt` — 12 s boot capture.
- `docs/esp32p4/evidence/06_c5_boot_long_com12.txt` — 30 s capture / reset loop.
- `docs/esp32p4/evidence/07_c5_boot_after_nvs_erase.txt` — NVS erased, same reset.
- `docs/esp32p4/evidence/08_host_bridge_tests.txt` — 13/13 host tests.
- `docs/esp32p4/evidence/09_c5_hello_control.txt` — unmodified `hello_world`
  control, also resets with `TG1_WDT_HPSYS` before printing.
- `docs/esp32p4/evidence/11_build_metadata.txt` — bin/SHA/offsets/IDF patch.