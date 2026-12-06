/*
 * P4 side of the T19 K230 -> P4 -> C5 bridge.
 *
 * Scope:
 *   - Receive one-line k230.detection.v1 JSON from K230 over UART2.
 *   - Validate framing (max 16384 B), schema name and device_id.
 *   - Forward the original JSON bytes unchanged to C5 over UART1.
 *   - Do NOT parse/re-write detection fields, do NOT touch camera/vision.
 *
 * Wiring is DRAFT and not approved or electrically verified:
 *   K230 GPIO44 (JP1-10, UART2_TXD) -> P4 GPIO23 (J2-38, UART2_RXD)
 *   P4   GPIO10 (J2-37, UART1_TXD)  -> C5 GPIO26 (J2-12, UART1_RXD)
 *   P4   GPIO11 (J2-30, UART1_RXD)  <- C5 GPIO27 (J2-10, UART1_TXD)
 *   Common GND; 3.3 V TTL only.  P4 GPIO23 is an alarm/status output
 *   candidate in the pin map and must not be wired before approval.
 *
 * C5 link frame (header line followed by exactly <len> raw JSON bytes):
 *   KDET <seq> <len> <crc32_hex> <device_id>\n
 *   <len bytes of the original JSON, no trailing newline>
 *
 * C5 acknowledgement (optional, advisory):
 *   KACK <seq> OK|NOMQTT|CRC|PUBFAIL\n
 *
 * CRC32 is ESP-ROM CRC32-LE (init 0), the same polynomial as zlib.crc32.
 */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cJSON.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_rom_crc.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define TAG "P4_BRIDGE"

#define K230_UART               UART_NUM_2
#define C5_UART                 UART_NUM_1
#define K230_RX_BUF             4096
#define C5_RX_BUF               4096
#define C5_TX_BUF               4096
#define ACK_LINE_BUF            96
#define MAX_JSON_BYTES          CONFIG_COMM_P4_MAX_JSON_BYTES
#define JSON_LINE_BUF           (MAX_JSON_BYTES + 1)

static char s_json_line[JSON_LINE_BUF];
static size_t s_json_len;
static bool s_dropping;
static uint32_t s_seq;

static uint32_t s_k230_frames;
static uint32_t s_forwarded;
static uint32_t s_dropped_oversize;
static uint32_t s_dropped_parse;
static uint32_t s_dropped_schema;
static uint32_t s_dropped_device;
static uint32_t s_c5_tx_errors;
static uint32_t s_ack_ok;
static uint32_t s_ack_nomqtt;
static uint32_t s_ack_other;
static uint32_t s_tx_frames;
static uint32_t s_retries;
static uint32_t s_ack_timeouts;
static uint32_t s_ack_dup;
static uint32_t s_failed;

typedef enum {
    ACK_RESULT_NONE = 0,
    ACK_RESULT_OK,
    ACK_RESULT_NOMQTT,
    ACK_RESULT_CRC,
    ACK_RESULT_PUBFAIL,
    ACK_RESULT_DUP,
} ack_result_t;

static portMUX_TYPE s_ack_lock = portMUX_INITIALIZER_UNLOCKED;
static uint32_t s_last_ack_seq;
static ack_result_t s_last_ack_result = ACK_RESULT_NONE;

static ack_result_t ack_result_from_str(const char *status)
{
    if (strcmp(status, "OK") == 0) {
        return ACK_RESULT_OK;
    }
    if (strcmp(status, "NOMQTT") == 0) {
        return ACK_RESULT_NOMQTT;
    }
    if (strcmp(status, "CRC") == 0) {
        return ACK_RESULT_CRC;
    }
    if (strcmp(status, "PUBFAIL") == 0) {
        return ACK_RESULT_PUBFAIL;
    }
    if (strcmp(status, "DUP") == 0) {
        return ACK_RESULT_DUP;
    }
    return ACK_RESULT_NONE;
}

static const char *ack_result_name(ack_result_t result)
{
    switch (result) {
    case ACK_RESULT_OK:
        return "OK";
    case ACK_RESULT_NOMQTT:
        return "NOMQTT";
    case ACK_RESULT_CRC:
        return "CRC";
    case ACK_RESULT_PUBFAIL:
        return "PUBFAIL";
    case ACK_RESULT_DUP:
        return "DUP";
    default:
        return "TIMEOUT";
    }
}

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

/*
 * Return true only for a JSON object with schema=k230.detection.v1 and a
 * valid top-level device.device_id.  The payload itself is never modified.
 */
static bool extract_metadata(const char *json, char *device_id, size_t device_id_size)
{
    cJSON *root = cJSON_Parse(json);
    if (root == NULL) {
        s_dropped_parse++;
        ESP_LOGW(TAG, "P4_BRIDGE_DROP reason=json_parse");
        return false;
    }

    bool ok = false;
    cJSON *schema = cJSON_GetObjectItemCaseSensitive(root, "schema");
    cJSON *device = cJSON_GetObjectItemCaseSensitive(root, "device");
    cJSON *id = cJSON_IsObject(device) ? cJSON_GetObjectItemCaseSensitive(device, "device_id") : NULL;

    if (!cJSON_IsString(schema) || strcmp(schema->valuestring, "k230.detection.v1") != 0) {
        s_dropped_schema++;
        ESP_LOGW(TAG, "P4_BRIDGE_DROP reason=schema");
    } else if (!cJSON_IsString(id) || !device_id_valid(id->valuestring)) {
        s_dropped_device++;
        ESP_LOGW(TAG, "P4_BRIDGE_DROP reason=device_id");
    } else {
        snprintf(device_id, device_id_size, "%s", id->valuestring);
        ok = true;
    }

    cJSON_Delete(root);
    return ok;
}

static bool send_frame(uint32_t seq, const char *json, size_t len,
                       const char *device_id, uint32_t attempt)
{
    char header[160];
    uint32_t crc = esp_rom_crc32_le(0, (const uint8_t *)json, (uint32_t)len);

    int header_len = snprintf(header, sizeof(header), "KDET %lu %u %08lX %s\n",
                              (unsigned long)seq, (unsigned int)len,
                              (unsigned long)crc, device_id);
    if (header_len <= 0 || header_len >= (int)sizeof(header)) {
        s_c5_tx_errors++;
        ESP_LOGE(TAG, "P4_BRIDGE_TX_ERROR reason=header_overflow");
        return false;
    }

    int wrote_header = uart_write_bytes(C5_UART, header, (size_t)header_len);
    int wrote_json = uart_write_bytes(C5_UART, json, len);
    if (wrote_header != header_len || wrote_json != (int)len) {
        s_c5_tx_errors++;
        ESP_LOGE(TAG, "P4_BRIDGE_TX_ERROR seq=%lu attempt=%lu header=%d/%d json=%d/%u",
                 (unsigned long)seq, (unsigned long)attempt,
                 wrote_header, header_len, wrote_json, (unsigned int)len);
        return false;
    }

    s_tx_frames++;
    ESP_LOGI(TAG, "P4_BRIDGE_TX seq=%lu attempt=%lu len=%u crc=%08lX device_id=%s",
             (unsigned long)seq, (unsigned long)attempt, (unsigned int)len,
             (unsigned long)crc, device_id);
    return true;
}

static ack_result_t wait_for_ack(uint32_t seq, uint32_t timeout_ms)
{
    TickType_t start = xTaskGetTickCount();
    while ((xTaskGetTickCount() - start) < pdMS_TO_TICKS(timeout_ms)) {
        ack_result_t result;
        uint32_t ack_seq;
        taskENTER_CRITICAL(&s_ack_lock);
        result = s_last_ack_result;
        ack_seq = s_last_ack_seq;
        taskEXIT_CRITICAL(&s_ack_lock);

        if (ack_seq == seq && result != ACK_RESULT_NONE) {
            return result;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    return ACK_RESULT_NONE;
}

static void handle_json_line(void)
{
    if (s_json_len == 0) {
        return;
    }
    s_json_line[s_json_len] = '\0';
    s_k230_frames++;

    char device_id[65];
    if (!extract_metadata(s_json_line, device_id, sizeof(device_id))) {
        return;
    }

    uint32_t seq = ++s_seq;
    ack_result_t result = ACK_RESULT_NONE;
    uint32_t attempts = (uint32_t)CONFIG_COMM_P4_RETRY_COUNT + 1;

    for (uint32_t attempt = 1; attempt <= attempts; ++attempt) {
        if (attempt > 1) {
            s_retries++;
            ESP_LOGW(TAG, "P4_BRIDGE_RETRY seq=%lu attempt=%lu last=%s",
                     (unsigned long)seq, (unsigned long)attempt,
                     ack_result_name(result));
        }
        if (!send_frame(seq, s_json_line, s_json_len, device_id, attempt)) {
            break;
        }

        result = wait_for_ack(seq, CONFIG_COMM_P4_ACK_TIMEOUT_MS);
        if (result == ACK_RESULT_OK || result == ACK_RESULT_DUP) {
            break;
        }
        if (result == ACK_RESULT_NONE) {
            s_ack_timeouts++;
        }
    }

    if (result == ACK_RESULT_OK || result == ACK_RESULT_DUP) {
        s_forwarded++;
        ESP_LOGI(TAG, "P4_BRIDGE_FWD seq=%lu result=%s",
                 (unsigned long)seq, ack_result_name(result));
    } else {
        s_failed++;
        ESP_LOGE(TAG, "P4_BRIDGE_FAIL seq=%lu result=%s",
                 (unsigned long)seq, ack_result_name(result));
    }
}

static void feed_k230_byte(char c)
{
    if (c == '\r') {
        return;
    }
    if (c == '\n') {
        if (s_dropping) {
            s_dropping = false;
            s_json_len = 0;
            return;
        }
        handle_json_line();
        s_json_len = 0;
        return;
    }

    if (s_dropping) {
        return;
    }
    if (s_json_len < MAX_JSON_BYTES) {
        s_json_line[s_json_len++] = c;
    } else {
        /* The line exceeded the protocol MAX_FRAME_BYTES.  Drop it and
         * resynchronise on the next newline. */
        s_dropping = true;
        s_json_len = 0;
        s_dropped_oversize++;
        ESP_LOGW(TAG, "P4_BRIDGE_DROP reason=oversize limit=%d", MAX_JSON_BYTES);
    }
}

static void k230_task(void *arg)
{
    (void)arg;
    uint8_t buf[512];

    while (true) {
        int n = uart_read_bytes(K230_UART, buf, sizeof(buf), pdMS_TO_TICKS(20));
        if (n <= 0) {
            continue;
        }
        for (int i = 0; i < n; ++i) {
            feed_k230_byte((char)buf[i]);
        }
    }
}

static void ack_task(void *arg)
{
    (void)arg;
    uint8_t buf[128];
    char line[ACK_LINE_BUF];
    size_t line_len = 0;

    while (true) {
        int n = uart_read_bytes(C5_UART, buf, sizeof(buf), pdMS_TO_TICKS(50));
        if (n <= 0) {
            continue;
        }
        for (int i = 0; i < n; ++i) {
            char c = (char)buf[i];
            if (c == '\r') {
                continue;
            }
            if (c == '\n') {
                line[line_len] = '\0';
                if (line_len > 0 && strncmp(line, "KACK ", 5) == 0) {
                    unsigned long seq = 0;
                    char status[16] = {0};
                    if (sscanf(line, "KACK %lu %15s", &seq, status) == 2) {
                        ack_result_t result = ack_result_from_str(status);
                        if (result == ACK_RESULT_OK) {
                            s_ack_ok++;
                        } else if (result == ACK_RESULT_NOMQTT) {
                            s_ack_nomqtt++;
                        } else if (result == ACK_RESULT_DUP) {
                            s_ack_dup++;
                        } else {
                            s_ack_other++;
                        }
                        taskENTER_CRITICAL(&s_ack_lock);
                        s_last_ack_seq = (uint32_t)seq;
                        s_last_ack_result = result;
                        taskEXIT_CRITICAL(&s_ack_lock);
                        ESP_LOGI(TAG, "P4_BRIDGE_ACK seq=%lu status=%s",
                                 seq, status);
                    }
                }
                line_len = 0;
                continue;
            }
            if (line_len < sizeof(line) - 1) {
                line[line_len++] = c;
            } else {
                line_len = 0;
            }
        }
    }
}

static void stats_task(void *arg)
{
    (void)arg;
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(CONFIG_COMM_P4_STATS_PERIOD_MS));
        ESP_LOGI(TAG,
                 "P4_BRIDGE_STATS k230=%lu tx=%lu fwd=%lu failed=%lu retries=%lu "
                 "ack_timeout=%lu ack_ok=%lu ack_nomqtt=%lu ack_dup=%lu ack_other=%lu "
                 "oversize=%lu parse=%lu schema=%lu device=%lu tx_err=%lu",
                 (unsigned long)s_k230_frames, (unsigned long)s_tx_frames,
                 (unsigned long)s_forwarded, (unsigned long)s_failed,
                 (unsigned long)s_retries, (unsigned long)s_ack_timeouts,
                 (unsigned long)s_ack_ok, (unsigned long)s_ack_nomqtt,
                 (unsigned long)s_ack_dup, (unsigned long)s_ack_other,
                 (unsigned long)s_dropped_oversize, (unsigned long)s_dropped_parse,
                 (unsigned long)s_dropped_schema, (unsigned long)s_dropped_device,
                 (unsigned long)s_c5_tx_errors);
    }
}

void app_main(void)
{
    const uart_config_t k230_cfg = {
        .baud_rate = CONFIG_COMM_P4_K230_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    const uart_config_t c5_cfg = {
        .baud_rate = CONFIG_COMM_P4_C5_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    ESP_LOGI(TAG, "P4_BRIDGE_READY version=2");
    ESP_LOGI(TAG, "P4_BRIDGE_CONFIG k230_uart=%d k230_rx_gpio=%d k230_baud=%d "
                  "c5_uart=%d c5_tx_gpio=%d c5_rx_gpio=%d c5_baud=%d max_json=%d "
                  "retry=%d ack_timeout_ms=%d",
             K230_UART, CONFIG_COMM_P4_K230_RX_GPIO, CONFIG_COMM_P4_K230_BAUD,
             C5_UART, CONFIG_COMM_P4_C5_TX_GPIO, CONFIG_COMM_P4_C5_RX_GPIO,
             CONFIG_COMM_P4_C5_BAUD, MAX_JSON_BYTES,
             CONFIG_COMM_P4_RETRY_COUNT, CONFIG_COMM_P4_ACK_TIMEOUT_MS);
    ESP_LOGW(TAG, "P4_BRIDGE_WIRING status=DRAFT_NOT_APPROVED "
                  "k230_gpio44_jp1_10_to_p4_gpio23_j2_38, p4_c5_uart1_gpio10_11");

    ESP_ERROR_CHECK(uart_driver_install(K230_UART, K230_RX_BUF, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(K230_UART, &k230_cfg));
    ESP_ERROR_CHECK(uart_set_pin(K230_UART, UART_PIN_NO_CHANGE,
                                 CONFIG_COMM_P4_K230_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    ESP_ERROR_CHECK(uart_driver_install(C5_UART, C5_RX_BUF, C5_TX_BUF, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(C5_UART, &c5_cfg));
    ESP_ERROR_CHECK(uart_set_pin(C5_UART,
                                 CONFIG_COMM_P4_C5_TX_GPIO,
                                 CONFIG_COMM_P4_C5_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    xTaskCreate(k230_task, "p4_k230_rx", 4096, NULL, 6, NULL);
    xTaskCreate(ack_task, "p4_c5_ack", 3072, NULL, 4, NULL);
    xTaskCreate(stats_task, "p4_stats", 3072, NULL, 3, NULL);
}