idf_component_register(
    SRCS "c5_mqtt_bridge.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_driver_uart esp_timer esp_rom esp_wifi esp_event esp_netif mqtt nvs_flash
)