/*
 * C5 side of the K230 -> P4 -> C5 -> MQTT bridge.
 *
 * Scope:
 *   - Receive KDET frames from P4 on UART1 (DRAFT pins).
 *   - Verify length and CRC32, then publish the original JSON bytes
 *     unchanged to industrial/k230/<device_id>/detection (QoS 1, no retain).
 *   - Reconnect Wi-Fi with exponential backoff and let the MQTT client
 *     reconnect; never modify detection semantics and never publish
 *     synthetic detections.
 *
 * UART pins are DRAFT and not electrically verified:
 *   C5 GPIO27 (J2-10) TX -> P4 GPIO11 (J2-30)
 *   C5 GPIO26 (J2-12) RX <- P4 GPIO10 (J2-37)
 *   C5 UART0 GPIO11/12 remains the J7 debug/console port.
 *
 * No credentials are committed.  An empty SSID is a hard "not configured"
 * state: the firmware logs C5_WIFI status=BLOCKED and keeps the UART
 * receiver alive instead of pretending to be connected.
 */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/uart.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_rom_crc.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mqtt_client.h"
#include "nvs_flash.h"

#define TAG "C5_BRIDGE"

#define C5_UART                 UART_NUM_1
#define C5_RX_BUF               4096
#define C5_TX_BUF               2048
#define RX_CHUNK                512
#define HDR_BUF                 192
#define TOPIC_BUF               192
#define MAX_JSON_BYTES          CONFIG_COMM_C5_MAX_JSON_BYTES

static uint8_t s_rx[RX_CHUNK];
static size_t s_rx_len;
static size_t s_rx_pos;

static char s_payload[MAX_JSON_BYTES + 1];
static esp_mqtt_client_handle_t s_mqtt;
static char s_client_id[48];
static bool s_mqtt_started;
static bool s_mqtt_connected;

static TaskHandle_t s_wifi_reconnect_task;
static uint32_t s_wifi_retry;

static uint32_t s_frames;
static uint32_t s_pub_ok;
static uint32_t s_pub_fail;
static uint32_t s_dropped_offline;
static uint32_t s_crc_err;
static uint32_t s_bad_header;
static uint32_t s_oversize;
static uint32_t s_timeouts;
static uint32_t s_acks;
static uint32_t s_wifi_reconnects;
static uint32_t s_duplicates;
static uint32_t s_last_seq;
static bool s_have_last_seq;

static bool device_id_valid(const char *id)
{
    size_t n = strlen(id);
    if (n < 1 || n > 64) {
        return false;
    }
    for (size_t i = 0; i < n; ++i) {
        char c = id[i];
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                  (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!ok) {
            return false;
        }
    }
    return true;
}

static void flush_input(void)
{
    uart_flush_input(C5_UART);
    s_rx_len = 0;
    s_rx_pos = 0;
}

static bool stream_read(uint8_t *dst, size_t len, uint32_t timeout_ms)
{
    TickType_t start = xTaskGetTickCount();
    size_t got = 0;

    while (got < len) {
        if (s_rx_pos < s_rx_len) {
            size_t avail = s_rx_len - s_rx_pos;
            size_t take = (len - got < avail) ? (len - got) : avail;
            memcpy(dst + got, s_rx + s_rx_pos, take);
            s_rx_pos += take;
            got += take;
            continue;
        }

        int n = uart_read_bytes(C5_UART, s_rx, sizeof(s_rx), pdMS_TO_TICKS(100));
        if (n > 0) {
            s_rx_len = (size_t)n;
            s_rx_pos = 0;
            continue;
        }

        if ((xTaskGetTickCount() - start) >= pdMS_TO_TICKS(timeout_ms)) {
            return false;
        }
    }
    return true;
}

/*
 * Return 0 on a complete line, -1 on a partial-line timeout, -2 on an
 * oversized line, and -3 when the link was simply idle (no byte at all).
 * The -3 case is not a frame timeout and must not inflate the statistics.
 */
static int read_header(char *hdr, size_t cap, uint32_t timeout_ms)
{
    TickType_t start = xTaskGetTickCount();
    size_t n = 0;
    bool saw_byte = false;

    while (n < cap - 1) {
        uint8_t c;
        if (!stream_read(&c, 1, 100)) {
            if ((xTaskGetTickCount() - start) >= pdMS_TO_TICKS(timeout_ms)) {
                return saw_byte ? -1 : -3;
            }
            continue;
        }
        saw_byte = true;
        if (c == '\r') {
            continue;
        }
        if (c == '\n') {
            hdr[n] = '\0';
            return 0;
        }
        hdr[n++] = (char)c;
    }
    hdr[cap - 1] = '\0';
    return -2;
}

static void send_ack(unsigned long seq, const char *status)
{
    char ack[96];
    int n = snprintf(ack, sizeof(ack), "KACK %lu %s\n", seq, status);
    if (n > 0 && n < (int)sizeof(ack)) {
        int wrote = uart_write_bytes(C5_UART, ack, (size_t)n);
        if (wrote == n) {
            s_acks++;
        } else {
            ESP_LOGW(TAG, "C5_BRIDGE_ACK_TX short %d/%d", wrote, n);
        }
    }
}

/* Return true only when the broker client accepted the publish. */
static bool publish_json(unsigned long seq, const char *device_id, size_t len)
{
    if (!s_mqtt_connected) {
        s_dropped_offline++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP seq=%lu reason=mqtt_down", seq);
        send_ack(seq, "NOMQTT");
        return false;
    }

    char topic[TOPIC_BUF];
    int topic_len = snprintf(topic, sizeof(topic), "%s/%s/detection",
                             CONFIG_COMM_C5_TOPIC_PREFIX, device_id);
    if (topic_len <= 0 || topic_len >= (int)sizeof(topic)) {
        s_pub_fail++;
        ESP_LOGE(TAG, "C5_BRIDGE_PUB_FAIL seq=%lu reason=topic_overflow", seq);
        send_ack(seq, "PUBFAIL");
        return false;
    }

    int msg_id = esp_mqtt_client_publish(s_mqtt, topic, s_payload, (int)len, 1, 0);
    if (msg_id < 0) {
        s_pub_fail++;
        ESP_LOGE(TAG, "C5_BRIDGE_PUB_FAIL seq=%lu topic=%s", seq, topic);
        send_ack(seq, "PUBFAIL");
        return false;
    }

    s_pub_ok++;
    ESP_LOGI(TAG, "C5_BRIDGE_PUB seq=%lu topic=%s len=%u qos=1 retain=0 msg_id=%d",
             seq, topic, (unsigned int)len, msg_id);
    send_ack(seq, "OK");
    return true;
}

static void process_frame(void)
{
    char hdr[HDR_BUF];
    int hdr_result = read_header(hdr, sizeof(hdr), 1500);
    if (hdr_result == -3) {
        return;
    }
    if (hdr_result == -1) {
        s_timeouts++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=header_timeout");
        flush_input();
        return;
    }
    if (hdr_result == -2) {
        s_bad_header++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=header_oversize");
        flush_input();
        return;
    }

    unsigned long seq = 0;
    unsigned int len = 0;
    char crc_hex[16] = {0};
    char device_id[65] = {0};
    if (sscanf(hdr, "KDET %lu %u %15s %64s", &seq, &len, crc_hex, device_id) != 4) {
        s_bad_header++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=header_parse hdr=%s", hdr);
        flush_input();
        return;
    }
    if (len == 0 || len > MAX_JSON_BYTES) {
        s_oversize++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=length len=%u limit=%d", len, MAX_JSON_BYTES);
        flush_input();
        return;
    }
    if (!device_id_valid(device_id)) {
        s_bad_header++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=device_id");
        flush_input();
        return;
    }

    if (!stream_read((uint8_t *)s_payload, len, 2000)) {
        s_timeouts++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=payload_timeout len=%u", len);
        flush_input();
        return;
    }
    s_payload[len] = '\0';

    uint32_t expected = (uint32_t)strtoul(crc_hex, NULL, 16);
    uint32_t actual = esp_rom_crc32_le(0, (const uint8_t *)s_payload, len);
    if (actual != expected) {
        s_crc_err++;
        ESP_LOGW(TAG, "C5_BRIDGE_DROP reason=crc got=%08lX want=%08lX",
                 (unsigned long)actual, (unsigned long)expected);
        send_ack(seq, "CRC");
        flush_input();
        return;
    }

    /*
     * The P4 retries the same sequence number on timeout/PUBFAIL.  Once a
     * frame was published, acknowledge a repeat as DUP without publishing
     * the detection twice.
     */
    if (s_have_last_seq && (uint32_t)seq == s_last_seq) {
        s_duplicates++;
        ESP_LOGW(TAG, "C5_BRIDGE_DUP seq=%lu action=ack_only", seq);
        send_ack(seq, "DUP");
        return;
    }

    s_frames++;
    if (publish_json(seq, device_id, len)) {
        s_last_seq = (uint32_t)seq;
        s_have_last_seq = true;
    }
}

static void uart_task(void *arg)
{
    (void)arg;
    while (true) {
        process_frame();
    }
}

static void stats_task(void *arg)
{
    (void)arg;
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(CONFIG_COMM_C5_STATS_PERIOD_MS));
        ESP_LOGI(TAG,
                 "C5_BRIDGE_STATS frames=%lu pub_ok=%lu pub_fail=%lu offline=%lu "
                 "crc=%lu bad_hdr=%lu oversize=%lu timeout=%lu dup=%lu acks=%lu "
                 "wifi_retry=%lu",
                 (unsigned long)s_frames, (unsigned long)s_pub_ok,
                 (unsigned long)s_pub_fail, (unsigned long)s_dropped_offline,
                 (unsigned long)s_crc_err, (unsigned long)s_bad_header,
                 (unsigned long)s_oversize, (unsigned long)s_timeouts,
                 (unsigned long)s_duplicates, (unsigned long)s_acks,
                 (unsigned long)s_wifi_reconnects);
    }
}

static void mqtt_event_handler(void *handler_args, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    (void)handler_args;
    (void)base;
    (void)event_data;

    switch ((esp_mqtt_event_id_t)event_id) {
    case MQTT_EVENT_CONNECTED:
        s_mqtt_connected = true;
        ESP_LOGI(TAG, "C5_MQTT status=CONNECTED uri=%s port=%d client_id=%s",
                 CONFIG_COMM_C5_MQTT_URI, CONFIG_COMM_C5_MQTT_PORT, s_client_id);
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_mqtt_connected = false;
        ESP_LOGW(TAG, "C5_MQTT status=DISCONNECTED auto_reconnect=1");
        break;
    case MQTT_EVENT_ERROR:
        ESP_LOGW(TAG, "C5_MQTT status=ERROR");
        break;
    default:
        break;
    }
}

static void mqtt_start(void)
{
    if (s_mqtt_started) {
        return;
    }
    if (strlen(CONFIG_COMM_C5_MQTT_URI) == 0) {
        ESP_LOGE(TAG, "C5_MQTT status=BLOCKED reason=mqtt_uri_missing");
        return;
    }

    if (strlen(CONFIG_COMM_C5_MQTT_CLIENT_ID) > 0) {
        snprintf(s_client_id, sizeof(s_client_id), "%s", CONFIG_COMM_C5_MQTT_CLIENT_ID);
    } else {
        uint8_t mac[6] = {0};
        esp_read_mac(mac, ESP_MAC_WIFI_STA);
        snprintf(s_client_id, sizeof(s_client_id), "c5-bridge-%02x%02x%02x",
                 mac[3], mac[4], mac[5]);
    }

    esp_mqtt_client_config_t cfg = {0};
    cfg.broker.address.uri = CONFIG_COMM_C5_MQTT_URI;
    if (CONFIG_COMM_C5_MQTT_PORT > 0) {
        cfg.broker.address.port = CONFIG_COMM_C5_MQTT_PORT;
    }
    cfg.credentials.client_id = s_client_id;
    if (strlen(CONFIG_COMM_C5_MQTT_USERNAME) > 0) {
        cfg.credentials.username = CONFIG_COMM_C5_MQTT_USERNAME;
    }
    if (strlen(CONFIG_COMM_C5_MQTT_PASSWORD) > 0) {
        cfg.credentials.authentication.password = CONFIG_COMM_C5_MQTT_PASSWORD;
    }
    cfg.session.keepalive = 30;
    cfg.network.reconnect_timeout_ms = 3000;
    cfg.network.disable_auto_reconnect = false;

    s_mqtt = esp_mqtt_client_init(&cfg);
    if (s_mqtt == NULL) {
        ESP_LOGE(TAG, "C5_MQTT status=BLOCKED reason=client_init_failed");
        return;
    }
    esp_mqtt_client_register_event(s_mqtt, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL);
    esp_err_t err = esp_mqtt_client_start(s_mqtt);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "C5_MQTT status=BLOCKED reason=start_failed err=%s", esp_err_to_name(err));
        return;
    }
    s_mqtt_started = true;
    ESP_LOGI(TAG, "C5_MQTT start client_id=%s uri=%s port=%d username=%s",
             s_client_id, CONFIG_COMM_C5_MQTT_URI, CONFIG_COMM_C5_MQTT_PORT,
             strlen(CONFIG_COMM_C5_MQTT_USERNAME) > 0
                 ? CONFIG_COMM_C5_MQTT_USERNAME : "(anonymous)");
}

static void wifi_reconnect_task(void *arg)
{
    (void)arg;
    while (true) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        uint32_t shift = s_wifi_retry > 0 ? s_wifi_retry - 1 : 0;
        if (shift > 5) {
            shift = 5;
        }
        uint32_t delay_ms = (uint32_t)CONFIG_COMM_C5_WIFI_RETRY_MIN_MS << shift;
        if (delay_ms > (uint32_t)CONFIG_COMM_C5_WIFI_RETRY_MAX_MS) {
            delay_ms = CONFIG_COMM_C5_WIFI_RETRY_MAX_MS;
        }
        ESP_LOGW(TAG, "C5_WIFI retry_in_ms=%lu attempt=%lu",
                 (unsigned long)delay_ms, (unsigned long)s_wifi_retry);
        vTaskDelay(pdMS_TO_TICKS(delay_ms));
        esp_wifi_connect();
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    (void)arg;
    if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        ESP_LOGI(TAG, "C5_WIFI status=STA_START ssid=%s", CONFIG_COMM_C5_WIFI_SSID);
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        s_wifi_reconnects++;
        wifi_event_sta_disconnected_t *disc =
            (wifi_event_sta_disconnected_t *)event_data;
        ESP_LOGW(TAG, "C5_WIFI status=DISCONNECTED retry=%lu reason=%d",
                 (unsigned long)s_wifi_reconnects, disc ? disc->reason : -1);
        if (s_wifi_reconnect_task != NULL) {
            xTaskNotifyGive(s_wifi_reconnect_task);
        }
    } else if (base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *got = (ip_event_got_ip_t *)event_data;
        char ip[16];
        esp_ip4addr_ntoa(&got->ip_info.ip, ip, sizeof(ip));
        s_wifi_retry = 0;
        ESP_LOGI(TAG, "C5_WIFI status=CONNECTED ip=%s", ip);
        mqtt_start();
    }
}

static void wifi_start(void)
{
    if (strlen(CONFIG_COMM_C5_WIFI_SSID) == 0 ||
        strcmp(CONFIG_COMM_C5_WIFI_SSID, "CHANGE_ME") == 0) {
        ESP_LOGE(TAG, "C5_WIFI status=BLOCKED reason=wifi_credentials_missing "
                      "ssid=%s", CONFIG_COMM_C5_WIFI_SSID);
        return;
    }

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    xTaskCreate(wifi_reconnect_task, "c5_wifi_reconnect", 3072, NULL, 4,
                &s_wifi_reconnect_task);

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                                        wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                                        wifi_event_handler, NULL, NULL));

    wifi_config_t wifi_cfg = {0};
    snprintf((char *)wifi_cfg.sta.ssid, sizeof(wifi_cfg.sta.ssid), "%s",
             CONFIG_COMM_C5_WIFI_SSID);
    snprintf((char *)wifi_cfg.sta.password, sizeof(wifi_cfg.sta.password), "%s",
             CONFIG_COMM_C5_WIFI_PASSWORD);
    wifi_cfg.sta.threshold.authmode = strlen(CONFIG_COMM_C5_WIFI_PASSWORD) > 0
                                          ? WIFI_AUTH_WPA2_PSK
                                          : WIFI_AUTH_OPEN;
    /* The current router 205-1 is WPA2-Personal; PMF is not required. */
    wifi_cfg.sta.pmf_cfg.capable = false;
    wifi_cfg.sta.pmf_cfg.required = false;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_LOGI(TAG, "C5_WIFI band_mode=AUTO");
    ESP_ERROR_CHECK(esp_wifi_set_band_mode(WIFI_BAND_MODE_AUTO));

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
    ESP_ERROR_CHECK(uart_driver_install(C5_UART, C5_RX_BUF, C5_TX_BUF, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(C5_UART, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(C5_UART,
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

    ESP_LOGI(TAG, "C5_BRIDGE_READY version=2");
    ESP_LOGI(TAG, "C5_BRIDGE_CONFIG uart=%d tx_gpio=%d rx_gpio=%d baud=%d "
                  "ssid=%s mqtt_uri=%s mqtt_port=%d topic_prefix=%s "
                  "max_json=%d",
             C5_UART, CONFIG_COMM_C5_UART_TX_GPIO, CONFIG_COMM_C5_UART_RX_GPIO,
             CONFIG_COMM_C5_UART_BAUD, CONFIG_COMM_C5_WIFI_SSID,
             CONFIG_COMM_C5_MQTT_URI, CONFIG_COMM_C5_MQTT_PORT,
             CONFIG_COMM_C5_TOPIC_PREFIX, MAX_JSON_BYTES);
    ESP_LOGW(TAG, "C5_BRIDGE_WIRING status=DRAFT_NOT_APPROVED uart1_gpio27_26");

    uart_start();
    xTaskCreate(uart_task, "c5_bridge_rx", 6144, NULL, 6, NULL);
    xTaskCreate(stats_task, "c5_bridge_stats", 3072, NULL, 3, NULL);
    wifi_start();
}
