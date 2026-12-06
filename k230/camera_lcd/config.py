# Defaults for T04: CanMV-K230-LP4-V3.0 + onboard OV5647 + 3.5" ST7701S LCD.
#
# Every value can be overridden on the CanMV command line, e.g.
#   python capture_samples.py --count 30 --interval 2 --sample-dir /sdcard/camera_lcd/samples
#
# The 800x480 RGB565 mode is deliberately equal to the ST7701 panel mode so that
# Display.show_image() never has to scale a frame (the API rejects frames that
# exceed the panel).

BOARD = "01Studio CanMV-K230-LP4-V3.0"
SENSOR_EXPECTED = ("OV5647 (onboard, CSI2/I2C4; verified 2026-11-26: "
                   "find sensor ov5647_csi2, Sensor(id=2))")
LCD_EXPECTED = "3.5in 800x480 ST7701S, 2-lane MIPI-DSI, J1 31P"
FIRMWARE_TARGET = ("CanMV MicroPython v1.0 image (SDK v1.6, nncase v2.8.3); "
                   "board observed running v1.8-85 on 2026-11-26")
FIRMWARE_ASSET = "k230_canmv_micropython_sdcard_v1.6_nncase_v2.8.3.img.gz"

DEFAULTS = {
    # camera / display
    # OV5647 on this board is CSI2, which enumerates as Sensor(id=2), not 0.
    "camera_id": 2,
    "width": 800,
    "height": 480,
    "display": True,
    "overlay": True,
    "to_ide": False,
    "hmirror": False,
    "vflip": False,
    # exposure: None keeps auto exposure; a number forces manual exposure (us)
    "manual_exposure_us": None,
    "manual_gain_db": None,
    # preview_lcd.py
    "preview_seconds": 300.0,
    # capture_samples.py
    "count": 10,
    "interval": 2.0,
    "warmup_seconds": 2.0,
    "quality": 95,
    # storage (override in offline tests / when the SD card layout differs)
    "sample_dir": "/sdcard/camera_lcd/samples",
    "log_dir": "/sdcard/camera_lcd/logs",
}