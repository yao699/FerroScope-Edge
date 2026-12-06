idf_component_register(SRCS "c5_mqtt_smoke.c"
                       INCLUDE_DIRS "."
                       REQUIRES esp_driver_uart esp_wifi esp_event esp_netif mqtt nvs_flash esp_timer esp_hw_support)