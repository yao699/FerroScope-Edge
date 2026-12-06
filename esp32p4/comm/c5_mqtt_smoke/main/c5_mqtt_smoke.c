/*
 * C5 side of the P4 <-> C5 UART / Wi-Fi / MQTT smoke test.
 *
 * Scope:
 *   - Receive fixed ASCII frames from P4 on UART1 (DRAFT pins).
 *   - Reply on the same UART so P4 can measure round-trip time.
 *   - Publish telemetry to MQTT and forward subscribed MQTT commands to P4.
 *   - No image data, no detection JSON, no credentials committed.
 *
 * UART pins are DRAFT and not electrically verified:
 *   C5 GPIO27 (J2-10) TX -> P4 GPIO11 (J2-30)
 *   C5 GPIO26 (J2-12) RX <- P4 GPIO10 (J2-37)
 *   C5 UART0 GPIO11/12 stays as the J7 debug/console port.
 *
 * Frame format (same as P4 side):
 *   P4C5,<seq>,<p4_uptime_ms>,<crc16_hex>\n
 *   C5P4,<seq>,<c5_uptime_ms>,<rssi_dbm>,<crc16_hex>\n
 *   CMD,<text>\n
 */

#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_mac.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "mqtt_client.h"

#define TAG "C5_SMOKE"

#define C5_UART_PORT            UART_NUM_1
#define C5_UART_RX_BUF          2048
#define LINE_BUF                192
#define MQTT_TOPIC_MAX          96
#define MQTT_DATA_MAX           160

static esp_mqtt_client_handle_t s_mqtt;
static bool s_mqtt_connected;
static bool s_mqtt_started;
static char s_client_id[40];

static uint32_t s_uart_rx;
static uint32_t s_uart_reply;
static uint32_t s_crc_err;
static uint32_t s_mqtt_pub_ok;
static uint32_t s_mqtt_pub_fail;
static uint32_t s_mqtt_rx;

static uint16_t crc16_ccitt(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

static int wifi_rssi(void)
{
    wifi_ap_record_t ap = {0};
    if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        return ap.rssi;
    }
    return 0;
}

static void publish_telemetry(uint32_t seq, unsigned long long p4_ms,
                              unsigned long long c5_ms, int rssi)
{
    if (!s_mqtt_started || !s_mqtt_connected) {
        s_mqtt_pub_fail++;
        return;
    }

    char topic[MQTT_TOPIC_MAX];
    char json[288];
    snprintf(topic, sizeof(topic), "%s/telemetry", CONFIG_COMM_C5_TOPIC_PREFIX);
    int len = snprintf(json, sizeof(json),
                       "{\"src\":\"c5\",\"seq\":%lu,\"p4_uptime_ms\":%llu,"
                       "\"c5_uptime_ms\":%llu,\"rssi\":%d,\"uart_rx\":%lu,"
                       "\"crc_err\":%lu,\"mqtt_pub_ok\":%lu,\"mqtt_pub_fail\":%lu}",
                       (unsigned long)seq, p4_ms, c5_ms, rssi,
                       (unsigned long)s_uart_rx, (unsigned long)s_crc_err,
                       (unsigned long)s_mqtt_pub_ok, (unsigned long)s_mqtt_pub_fail);
    if (len <= 0 || len >= (int)sizeof(json)) {
        s_mqtt_pub_fail++;
        return;
    }

    int msg_id = esp_mqtt_client_publish(s_mqtt, topic, json, len, 0, 0);
    if (msg_id >= 0) {
        s_mqtt_pub_ok++;
    } else {
        s_mqtt_pub_fail++;
        ESP_LOGW(TAG, "mqtt publish failed topic=%s", topic);
    }
}

static void reply_to_p4(uint32_t seq, unsigned long long p4_ms)
{
    char prefix[96];
    char frame[128];
    unsigned long long c5_ms = (unsigned long long)(esp_timer_get_time() / 1000);
    int rssi = wifi_rssi();

    int prefix_len = snprintf(prefix, sizeof(prefix), "C5P4,%lu,%llu,%d",
                              (unsigned long)seq, c5_ms, rssi);
    if (prefix_len <= 0 || prefix_len >= (int)sizeof(prefix)) {
        return;
    }
    uint16_t crc = crc16_ccitt((const uint8_t *)prefix, (size_t)prefix_len);
    int frame_len = snprintf(frame, sizeof(frame), "%s,%04X\n", prefix, crc);
    if (frame_len <= 0 || frame_len >= (int)sizeof(frame)) {
        return;
    }
    int written = uart_write_bytes(C5_UART_PORT, frame, (size_t)frame_len);
    if (written == frame_len) {
        s_uart_reply++;
    } else {
        ESP_LOGW(TAG, "uart reply short: %d/%d", written, frame_len);
    }

    publish_telemetry(seq, p4_ms, c5_ms, rssi);
    ESP_LOGI(TAG, "C5_RX seq=%lu p4_uptime_ms=%llu reply_crc=%04X rssi=%d",
             (unsigned long)seq, p4_ms, crc, rssi);
}

static void handle_line(char *line)
{
    if (strncmp(line, "P4C5,", 5) != 0) {
        return;
    }

    char *last = strrchr(line, ',');
    if (last == NULL || last[1] == '\0') {
        s_crc_err++;
        return;
    }
    unsigned long expected = strtoul(last + 1, NULL, 16);
    *last = '\0';
    uint16_t actual = crc16_ccitt((const uint8_t *)line, strlen(line));
    if (actual != (uint16_t)expected) {
        s_crc_err++;
        ESP_LOGW(TAG, "CRC mismatch got=%04lX want=%04X", expected, actual);
        return;
    }

    unsigned int seq = 0;
    unsigned long long p4_ms = 0;
    if (sscanf(line, "P4C5,%u,%llu", &seq, &p4_ms) != 2) {
        s_crc_err++;
        return;
    }
    s_uart_rx++;
    reply_to_p4(seq, p4_ms);
}

static void feed_bytes(const uint8_t *data, size_t len, char *line, size_t *line_len)
{
    for (size_t i = 0; i < len; ++i) {
        char c = (char)data[i];
        if (c == '\r') {
            continue;
        }
        if (c == '\n') {
            line[*line_len] = '\0';
            if (*line_len > 0) {
                handle_line(line);
            }
            *line_len = 0;
            continue;
        }
        if (*line_len < LINE_BUF - 1) {
            line[(*line_len)++] = c;
        } else {
            *line_len = 0;
        }
    }
}

static void uart_task(void *arg)
{
    (void)arg;
    uint8_t buf[256];
    char line[LINE_BUF];
    size_t line_len = 0;
    int64_t last_stats_us = 0;

    while (true) {
        int n = uart_read_bytes(C5_UART_PORT, buf, sizeof(buf), pdMS_TO_TICKS(50));
        if (n > 0) {
            feed_bytes(buf, (size_t)n, line, &line_len);
        }

        int64_t now = esp_timer_get_time();
        if (last_stats_us == 0 || now - last_stats_us >= 10000000) {
            ESP_LOGI(TAG,
                     "C5_SMOKE_STATS uart_rx=%lu uart_reply=%lu crc_err=%lu "
                     "mqtt_pub_ok=%lu mqtt_pub_fail=%lu mqtt_rx=%lu wifi_rssi=%d mqtt=%s",
                     (unsigned long)s_uart_rx, (unsigned long)s_uart_reply,
                     (unsigned long)s_crc_err, (unsigned long)s_mqtt_pub_ok,
                     (unsigned long)s_mqtt_pub_fail, (unsigned long)s_mqtt_rx,
                     wifi_rssi(), s_mqtt_connected ? "UP" : "DOWN");
            last_stats_us = now;
        }
    }
}

static void mqtt_event_handler(void *handler_args, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    (void)handler_args;
    (void)base;
    esp_mqtt_event_handle_t event = (esp_mqtt_event_handle_t)event_data;

    switch ((esp_mqtt_event_id_t)event_id) {
    case MQTT_EVENT_CONNECTED:
        s_mqtt_connected = true;
        ESP_LOGI(TAG, "C5_MQTT status=CONNECTED uri=%s", CONFIG_COMM_C5_MQTT_URI);
        {
            char topic[MQTT_TOPIC_MAX];
            snprintf(topic, sizeof(topic), "%s/cmd", CONFIG_COMM_C5_TOPIC_PREFIX);
            int id = esp_mqtt_client_subscribe(s_mqtt, topic, 0);
            ESP_LOGI(TAG, "C5_MQTT subscribe topic=%s msg_id=%d", topic, id);
            snprintf(topic, sizeof(topic), "%s/status", CONFIG_COMM_C5_TOPIC_PREFIX);
            esp_mqtt_client_publish(s_mqtt, topic, "{\"src\":\"c5\",\"status\":\"online\"}", 0, 0, 0);
        }
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_mqtt_connected = false;
        ESP_LOGW(TAG, "C5_MQTT status=DISCONNECTED");
        break;
    case MQTT_EVENT_DATA: {
        char topic[MQTT_TOPIC_MAX];
        size_t tlen = event->topic_len < (int)sizeof(topic) - 1 ? (size_t)event->topic_len : sizeof(topic) - 1;
        memcpy(topic, event->topic, tlen);
        topic[tlen] = '\0';

        char payload[MQTT_DATA_MAX + 1];
        size_t plen = event->data_len < MQTT_DATA_MAX ? (size_t)event->data_len : MQTT_DATA_MAX;
        memcpy(payload, event->data, plen);
        payload[plen] = '\0';
        for (size_t i = 0; i < plen; ++i) {
            if (payload[i] == '\r' || payload[i] == '\n') {
                payload[i] = ' ';
            }
        }
        s_mqtt_rx++;
        ESP_LOGI(TAG, "C5_MQTT_RX topic=%s payload=%s", topic, payload);

        char cmd[LINE_BUF];
        int n = snprintf(cmd, sizeof(cmd), "CMD,%s\n", payload);
        if (n > 0 && n < (int)sizeof(cmd)) {
            uart_write_bytes(C5_UART_PORT, cmd, (size_t)n);
        }
        break;
    }
    case MQTT_EVENT_ERROR:
        ESP_LOGW(TAG, "C5_MQTT status=ERROR");
        break;
    default:
        break;
    }
}

static void mqtt_start(void)
{
    if (s_mqtt_started || strlen(CONFIG_COMM_C5_MQTT_URI) == 0) {
        return;
    }

    uint8_t mac[6] = {0};
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    snprintf(s_client_id, sizeof(s_client_id), "c5-smoke-%02x%02x%02x", mac[3], mac[4], mac[5]);

    esp_mqtt_client_config_t cfg = {0};
    cfg.broker.address.uri = CONFIG_COMM_C5_MQTT_URI;
    cfg.credentials.client_id = s_client_id;
    cfg.session.keepalive = 30;

    s_mqtt = esp_mqtt_client_init(&cfg);
    if (s_mqtt == NULL) {
        ESP_LOGE(TAG, "C5_MQTT status=BLOCKED reason=client_init_failed");
        return;
    }
    esp_mqtt_client_register_event(s_mqtt, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL);
    esp_mqtt_client_start(s_mqtt);
    s_mqtt_started = true;
    ESP_LOGI(TAG, "C5_MQTT start client_id=%s uri=%s", s_client_id, CONFIG_COMM_C5_MQTT_URI);
}

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    (void)arg;
    if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        ESP_LOGI(TAG, "C5_WIFI status=STA_START ssid=%s", CONFIG_COMM_C5_WIFI_SSID);
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "C5_WIFI status=DISCONNECTED retry");
        esp_wifi_connect();
    } else if (base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *got = (ip_event_got_ip_t *)event_data;
        char ip[16];
        esp_ip4addr_ntoa(&got->ip_info.ip, ip, sizeof(ip));
        ESP_LOGI(TAG, "C5_WIFI status=CONNECTED ip=%s rssi=%d", ip, wifi_rssi());
        mqtt_start();
    }
}

static void wifi_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                                        wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                                        wifi_event_handler, NULL, NULL));

    wifi_config_t wifi_cfg = {0};
    snprintf((char *)wifi_cfg.sta.ssid, sizeof(wifi_cfg.sta.ssid), "%s", CONFIG_COMM_C5_WIFI_SSID);
    snprintf((char *)wifi_cfg.sta.password, sizeof(wifi_cfg.sta.password), "%s", CONFIG_COMM_C5_WIFI_PASSWORD);
    wifi_cfg.sta.threshold.authmode = WIFI_AUTH_OPEN;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
}

static void uart_start(void)
{
    const uart_config_t cfg = {
        .baud_rate = CONFIG_COMM_C5_UART_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(C5_UART_PORT, C5_UART_RX_BUF, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(C5_UART_PORT, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(C5_UART_PORT,
                                 CONFIG_COMM_C5_UART_TX_GPIO,
                                 CONFIG_COMM_C5_UART_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    ESP_LOGI(TAG, "C5_SMOKE config uart_tx_gpio=%d uart_rx_gpio=%d baud=%d "
                  "wifi_ssid=%s mqtt_uri=%s topic_prefix=%s",
             CONFIG_COMM_C5_UART_TX_GPIO, CONFIG_COMM_C5_UART_RX_GPIO,
             CONFIG_COMM_C5_UART_BAUD,
             strlen(CONFIG_COMM_C5_WIFI_SSID) ? CONFIG_COMM_C5_WIFI_SSID : "<unset>",
             CONFIG_COMM_C5_MQTT_URI, CONFIG_COMM_C5_TOPIC_PREFIX);
    ESP_LOGW(TAG, "UART1 pins are DRAFT; J2 wiring is not approved and not verified");

    uart_start();
    xTaskCreate(uart_task, "c5_uart_task", 4096, NULL, 5, NULL);

    if (strlen(CONFIG_COMM_C5_WIFI_SSID) == 0) {
        ESP_LOGE(TAG, "C5_MQTT status=BLOCKED reason=wifi_credentials_missing");
        ESP_LOGE(TAG, "set COMM_C5_WIFI_SSID/PASSWORD locally; UART loop still runs");
        return;
    }

    wifi_start();
}