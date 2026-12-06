idf_component_register(
    SRCS "camera_capture.c"
    INCLUDE_DIRS "."
    REQUIRES
        esp_driver_cam
        esp_driver_i2c
        esp_driver_jpeg
        esp_driver_uart
        esp_mm
        esp_psram
        esp_timer
        esp_rom
        esp_hw_support
)