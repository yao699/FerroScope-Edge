/*
 * P4 side of the P4 <-> C5 UART smoke test.
 *
 * Scope:
 *   - Fixed ASCII telemetry frames only (no image, no detection JSON).
 *   - UART1 on the DRAFT pins from hardware/wtdk/IO_PIN_MAP_WTDKP4C5-S1.md:
 *       P4 GPIO10 (J2-37) -> C5 GPIO26 (J2-12)
 *       P4 GPIO11 (J2-30) <- C5 GPIO27 (J2-10)
 *   - The link is NOT electrically verified. Wiring requires
 *     hardware/Lead approval before power is applied.
 *
 * Frame format (one line, CRC16-CCITT-FALSE over the text before the last comma):
 *   P4C5,<seq>,<p4_uptime_ms>,<crc16_hex>\n
 *   C5P4,<seq>,<c5_uptime_ms>,<rssi_dbm>,<crc16_hex>\n
 *   CMD,<text>\n                      (C5 -> P4, MQTT command)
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

#define TAG "P4_UART"

#define P4_UART_PORT            UART_NUM_1
#define P4_UART_RX_BUF          2048
#define LINE_BUF                192
#define RTT_SLOTS               32

static uint32_t s_tx_seq;
static uint32_t s_tx_count;
static uint32_t s_rx_count;
static uint32_t s_crc_err;
static uint32_t s_timeout_count;
static uint32_t s_cmd_count;
static int64_t  s_last_rx_us;
static int64_t  s_last_rtt_ms = -1;
static int64_t  s_min_rtt_ms = -1;
static int64_t  s_max_rtt_ms = -1;
static bool     s_pending;
static int64_t  s_pending_at_us;
static uint32_t s_pending_seq;
static int64_t  s_tx_at_us[RTT_SLOTS];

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

static void note_rtt(uint32_t seq, int64_t now_us)
{
    int64_t rtt_ms = (now_us - s_tx_at_us[seq % RTT_SLOTS]) / 1000;
    if (rtt_ms < 0) {
        return;
    }
    s_last_rtt_ms = rtt_ms;
    if (s_min_rtt_ms < 0 || rtt_ms < s_min_rtt_ms) {
        s_min_rtt_ms = rtt_ms;
    }
    if (rtt_ms > s_max_rtt_ms) {
        s_max_rtt_ms = rtt_ms;
    }
}

static void handle_line(char *line)
{
    if (strncmp(line, "CMD,", 4) == 0) {
        s_cmd_count++;
        ESP_LOGI(TAG, "P4_CMD payload=%s", line + 4);
        return;
    }

    if (strncmp(line, "C5P4,", 5) != 0) {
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
    unsigned long long c5_ms = 0;
    int rssi = 0;
    if (sscanf(line, "C5P4,%u,%llu,%d", &seq, &c5_ms, &rssi) != 3) {
        s_crc_err++;
        return;
    }

    int64_t now = esp_timer_get_time();
    s_rx_count++;
    s_last_rx_us = now;
    s_pending = false;
    note_rtt(seq, now);

    ESP_LOGI(TAG, "P4_RX seq=%u c5_uptime_ms=%llu rssi=%d rtt_ms=%lld",
             seq, c5_ms, rssi, (long long)s_last_rtt_ms);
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
            /* Drop an oversized line and resynchronise at the next newline. */
            *line_len = 0;
        }
    }
}

static void send_frame(void)
{
    char prefix[96];
    char frame[128];
    uint32_t seq = ++s_tx_seq;
    int64_t now_us = esp_timer_get_time();
    unsigned long long uptime_ms = (unsigned long long)(now_us / 1000);

    int prefix_len = snprintf(prefix, sizeof(prefix), "P4C5,%lu,%llu", (unsigned long)seq, uptime_ms);
    if (prefix_len <= 0 || prefix_len >= (int)sizeof(prefix)) {
        return;
    }
    uint16_t crc = crc16_ccitt((const uint8_t *)prefix, (size_t)prefix_len);
    int frame_len = snprintf(frame, sizeof(frame), "%s,%04X\n", prefix, crc);
    if (frame_len <= 0 || frame_len >= (int)sizeof(frame)) {
        return;
    }

    s_tx_at_us[seq % RTT_SLOTS] = now_us;
    s_pending = true;
    s_pending_at_us = now_us;
    s_pending_seq = seq;

    int written = uart_write_bytes(P4_UART_PORT, frame, (size_t)frame_len);
    if (written != frame_len) {
        ESP_LOGW(TAG, "uart_write_bytes short: %d/%d", written, frame_len);
    } else {
        s_tx_count++;
        ESP_LOGI(TAG, "P4_TX seq=%lu uptime_ms=%llu crc=%04X", (unsigned long)seq, uptime_ms, crc);
    }
}

static void uart_task(void *arg)
{
    (void)arg;
    uint8_t buf[256];
    char line[LINE_BUF];
    size_t line_len = 0;
    int64_t last_send_us = 0;
    int64_t last_stats_us = 0;
    bool link_up = false;

    while (true) {
        int n = uart_read_bytes(P4_UART_PORT, buf, sizeof(buf), pdMS_TO_TICKS(20));
        if (n > 0) {
            feed_bytes(buf, (size_t)n, line, &line_len);
        }

        int64_t now = esp_timer_get_time();
        if (last_send_us == 0 || now - last_send_us >= (int64_t)CONFIG_COMM_P4_SEND_PERIOD_MS * 1000) {
            send_frame();
            last_send_us = now;
        }

        if (s_pending && now - s_pending_at_us >= (int64_t)CONFIG_COMM_P4_LINK_TIMEOUT_MS * 1000) {
            s_timeout_count++;
            s_pending = false;
            ESP_LOGW(TAG, "P4_TIMEOUT seq=%lu no reply within %d ms",
                     (unsigned long)s_pending_seq, CONFIG_COMM_P4_LINK_TIMEOUT_MS);
        }

        bool now_up = (s_last_rx_us != 0) && (now - s_last_rx_us < 3000000);
        if (now_up != link_up) {
            link_up = now_up;
            ESP_LOGW(TAG, "P4_UART_LINK status=%s", link_up ? "UP" : "NO_RESPONSE");
        }

        if (last_stats_us == 0 || now - last_stats_us >= 5000000) {
            ESP_LOGI(TAG,
                     "P4_UART_STATS tx=%lu rx=%lu cmd=%lu crc_err=%lu timeout=%lu "
                     "last_rtt_ms=%lld min_rtt_ms=%lld max_rtt_ms=%lld link=%s",
                     (unsigned long)s_tx_count, (unsigned long)s_rx_count,
                     (unsigned long)s_cmd_count, (unsigned long)s_crc_err,
                     (unsigned long)s_timeout_count,
                     (long long)s_last_rtt_ms, (long long)s_min_rtt_ms,
                     (long long)s_max_rtt_ms, link_up ? "UP" : "NO_RESPONSE");
            last_stats_us = now;
        }
    }
}

void app_main(void)
{
    const uart_config_t cfg = {
        .baud_rate = CONFIG_COMM_P4_UART_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    ESP_LOGI(TAG, "P4_UART_SMOKE config tx_gpio=%d rx_gpio=%d baud=%d period_ms=%d timeout_ms=%d",
             CONFIG_COMM_P4_UART_TX_GPIO, CONFIG_COMM_P4_UART_RX_GPIO,
             CONFIG_COMM_P4_UART_BAUD, CONFIG_COMM_P4_SEND_PERIOD_MS,
             CONFIG_COMM_P4_LINK_TIMEOUT_MS);
    ESP_LOGW(TAG, "pins are DRAFT; J2 wiring is not approved and not verified");

    ESP_ERROR_CHECK(uart_driver_install(P4_UART_PORT, P4_UART_RX_BUF, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(P4_UART_PORT, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(P4_UART_PORT,
                                 CONFIG_COMM_P4_UART_TX_GPIO,
                                 CONFIG_COMM_P4_UART_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    xTaskCreate(uart_task, "p4_uart_task", 4096, NULL, 5, NULL);
}
