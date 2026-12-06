idf_component_register(SRCS "p4_uart_smoke.c"
                       INCLUDE_DIRS "."
                       REQUIRES esp_driver_uart esp_timer)