idf_component_register(
    SRCS "p4_k230_bridge.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_driver_uart esp_timer esp_rom json
)