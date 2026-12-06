/*
 * ESP32-P4 MIPI-CSI camera capture / JPEG-over-UART test.
 *
 * Target board: WTDKP4C5-S1 (WT01P4C5-S1, ESP32-P4 + ESP32-C5).
 * Camera: OV5645 MIPI-CSI module on J4 (22-pin FPC).
 *
 * IMPORTANT: at the time this file was written no P4 board and no camera
 * module were connected to the host.  The J4 pin order, MCLK source,
 * RESET/PWDN mapping and the ATK-MC5645 compatibility are UNVERIFIED (see
 * hardware/docs/baseline.md sections 4.3 and 6.2).  This firmware is a
 * buildable bring-up harness, not a hardware-verified result.  Do not claim
 * "10 images captured" or "5 minutes without frame loss" until the serial
 * log and saved JPEGs from a real board are attached.
 *
 * Output protocol (UART0, 921600 8N1, little endian):
 *
 *   struct camera_frame_header {
 *       uint32_t magic;       // 0x314D4143 == "CAM1"
 *       uint16_t version;     // 1
 *       uint16_t index;       // 0-based sample index
 *       uint16_t width;
 *       uint16_t height;
 *       uint32_t jpeg_size;
 *       uint32_t crc32;       // CRC-32 (zlib polynomial) of jpeg payload
 *       uint32_t rgb_size;    // source RGB565 size
 *       uint32_t timestamp_ms;
 *   } __attribute__((packed));
 *
 *   header, jpeg_size bytes of JPEG (SOI..EOI), uint32_t magic_end 0x31444E45.
 *
 * The matching host tool is tools/capture_serial.py.
 */

#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

#include "driver/i2c_master.h"
#include "driver/jpeg_encode.h"
#include "driver/uart.h"
#include "esp_cam_ctlr.h"
#include "esp_cam_ctlr_csi.h"
#include "esp_cam_sensor.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_ldo_regulator.h"
#include "esp_log.h"
#include "esp_rom_crc.h"
#include "esp_sccb_i2c.h"
#include "esp_sccb_intf.h"
#include "esp_timer.h"
#include "ov5645.h"

#define CAM_H_RES              1280
#define CAM_V_RES              960
#define CAM_RGB565_BYTES       (CAM_H_RES * CAM_V_RES * 2)
#define CAM_LANE_RATE_MBPS     896   /* OV5645 16-bit 1280x960@30fps, 2 lanes */
#define CAM_SCCB_ADDR          0x3C
#define CAM_LDO_CHAN_ID        3
#define CAM_LDO_VOLTAGE_MV     2500
#define CAM_JPEG_MAX_BYTES     (256 * 1024)
#define CAM_FRAME_MAGIC        0x314D4143u  /* "CAM1" */
#define CAM_FRAME_END_MAGIC    0x31444E45u  /* "END1" */
#define CAM_PROTOCOL_VERSION   1

static const char *TAG = "p4_camera";

typedef struct __attribute__((packed)) {
    uint32_t magic;
    uint16_t version;
    uint16_t index;
    uint16_t width;
    uint16_t height;
    uint32_t jpeg_size;
    uint32_t crc32;
    uint32_t rgb_size;
    uint32_t timestamp_ms;
} camera_frame_header_t;

static uint8_t *s_frame_buf[CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS];
static uint8_t *s_jpeg_buf;
static size_t s_jpeg_buf_size;
static QueueHandle_t s_free_q;
static QueueHandle_t s_done_q;
static volatile uint32_t s_no_free_buffer;
static jpeg_encoder_handle_t s_jpeg_encoder;

static IRAM_ATTR bool camera_get_new_trans(esp_cam_ctlr_handle_t handle, esp_cam_ctlr_trans_t *trans, void *user_data)
{
    (void)handle;
    (void)user_data;
    BaseType_t woken = pdFALSE;
    uint8_t index;

    if (xQueueReceiveFromISR(s_free_q, &index, &woken) == pdTRUE) {
        trans->buffer = s_frame_buf[index];
        trans->buflen = CAM_RGB565_BYTES;
    } else {
        /* Driver falls back to its internal backup buffer; that frame is lost
         * for the application.  Count it so the soak result is honest. */
        s_no_free_buffer++;
    }
    return woken == pdTRUE;
}

static IRAM_ATTR bool camera_trans_finished(esp_cam_ctlr_handle_t handle, esp_cam_ctlr_trans_t *trans, void *user_data)
{
    (void)handle;
    (void)user_data;
    BaseType_t woken = pdFALSE;

    for (int i = 0; i < CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS; i++) {
        if (trans->buffer == s_frame_buf[i]) {
            uint8_t index = (uint8_t)i;
            xQueueSendFromISR(s_done_q, &index, &woken);
            break;
        }
    }
    return woken == pdTRUE;
}

static esp_err_t uart_output_init(void)
{
    esp_err_t err = uart_driver_install(UART_NUM_0, 2048, 8192, 0, NULL, 0);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_LOGE(TAG, "uart_driver_install failed: %s", esp_err_to_name(err));
        return err;
    }

    uart_config_t cfg = {
        .baud_rate = 921600,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_RETURN_ON_ERROR(uart_param_config(UART_NUM_0, &cfg), TAG, "uart_param_config");
    ESP_RETURN_ON_ERROR(uart_set_baudrate(UART_NUM_0, 921600), TAG, "uart_set_baudrate");
    return ESP_OK;
}

static esp_err_t uart_write_all(const void *data, size_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    while (len > 0) {
        int written = uart_write_bytes(UART_NUM_0, (const char *)p, len);
        if (written <= 0) {
            return ESP_FAIL;
        }
        p += written;
        len -= (size_t)written;
    }
    return ESP_OK;
}

static esp_err_t camera_send_jpeg(uint16_t index, const uint8_t *jpeg, size_t jpeg_size)
{
    camera_frame_header_t header = {
        .magic = CAM_FRAME_MAGIC,
        .version = CAM_PROTOCOL_VERSION,
        .index = index,
        .width = CAM_H_RES,
        .height = CAM_V_RES,
        .jpeg_size = (uint32_t)jpeg_size,
        .crc32 = esp_rom_crc32_le(0, jpeg, (uint32_t)jpeg_size),
        .rgb_size = CAM_RGB565_BYTES,
        .timestamp_ms = (uint32_t)(esp_timer_get_time() / 1000),
    };
    uint32_t end = CAM_FRAME_END_MAGIC;

    ESP_RETURN_ON_ERROR(uart_write_all(&header, sizeof(header)), TAG, "write header");
    ESP_RETURN_ON_ERROR(uart_write_all(jpeg, jpeg_size), TAG, "write jpeg");
    ESP_RETURN_ON_ERROR(uart_write_all(&end, sizeof(end)), TAG, "write end marker");
    ESP_RETURN_ON_ERROR(uart_wait_tx_done(UART_NUM_0, pdMS_TO_TICKS(10000)), TAG, "wait tx");
    return ESP_OK;
}

static esp_err_t camera_encode_frame(const uint8_t *rgb, uint8_t *jpeg, size_t *jpeg_size)
{
    jpeg_encode_cfg_t cfg = {
        .height = CAM_V_RES,
        .width = CAM_H_RES,
        .src_type = JPEG_ENCODE_IN_FORMAT_RGB565,
        .sub_sample = JPEG_DOWN_SAMPLING_YUV422,
        .image_quality = CONFIG_CAMERA_CAPTURE_JPEG_QUALITY,
    };
    uint32_t out_size = 0;
    esp_err_t err = jpeg_encoder_process(s_jpeg_encoder, &cfg, rgb, CAM_RGB565_BYTES,
                                         jpeg, s_jpeg_buf_size, &out_size);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "jpeg_encoder_process failed: %s", esp_err_to_name(err));
        return err;
    }
    *jpeg_size = out_size;
    return ESP_OK;
}

static void i2c_scan_bus(i2c_master_bus_handle_t bus)
{
    /* Diagnostic only: list every 7-bit address that ACKs.  This separates
     * "camera module absent / not powered" from "OV5645 driver mismatch". */
    int found = 0;
    for (uint16_t addr = 0x08; addr < 0x78; addr++) {
        if (i2c_master_probe(bus, addr, 20) == ESP_OK) {
            ESP_LOGW(TAG, "I2C_SCAN addr=0x%02x", addr);
            found++;
        }
    }
    ESP_LOGI(TAG, "I2C_SCAN_DONE found=%d sda=%d scl=%d", found,
             CONFIG_CAMERA_CAPTURE_SCCB_SDA, CONFIG_CAMERA_CAPTURE_SCCB_SCL);
}

static esp_err_t camera_init(i2c_master_bus_handle_t *i2c_bus, esp_sccb_io_handle_t *sccb, esp_cam_ctlr_handle_t *cam_ctlr)
{
    esp_err_t err;

    esp_ldo_channel_handle_t ldo = NULL;
    esp_ldo_channel_config_t ldo_cfg = {
        .chan_id = CAM_LDO_CHAN_ID,
        .voltage_mv = CAM_LDO_VOLTAGE_MV,
    };
    err = esp_ldo_acquire_channel(&ldo_cfg, &ldo);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "MIPI PHY LDO acquire failed: %s", esp_err_to_name(err));
        return err;
    }

    i2c_master_bus_config_t bus_cfg = {
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .sda_io_num = CONFIG_CAMERA_CAPTURE_SCCB_SDA,
        .scl_io_num = CONFIG_CAMERA_CAPTURE_SCCB_SCL,
        .i2c_port = I2C_NUM_0,
        .flags.enable_internal_pullup = true,
    };
    err = i2c_new_master_bus(&bus_cfg, i2c_bus);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "i2c_new_master_bus failed: %s", esp_err_to_name(err));
        return err;
    }
    i2c_scan_bus(*i2c_bus);

    sccb_i2c_config_t sccb_cfg = {
        .scl_speed_hz = 100000,
        .device_address = CAM_SCCB_ADDR,
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
    };
    err = sccb_new_i2c_io(*i2c_bus, &sccb_cfg, sccb);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "sccb_new_i2c_io failed: %s", esp_err_to_name(err));
        return err;
    }

    #ifdef CONFIG_CAMERA_CAPTURE_CSI_BYTE_SWAP
    const bool byte_swap_en = true;
#else
    const bool byte_swap_en = false;
#endif
    esp_cam_ctlr_csi_config_t csi_cfg = {
        .ctlr_id = 0,
        .clk_src = MIPI_CSI_PHY_CLK_SRC_DEFAULT,
        .h_res = CAM_H_RES,
        .v_res = CAM_V_RES,
        .data_lane_num = 2,
        .lane_bit_rate_mbps = CAM_LANE_RATE_MBPS,
        .input_data_color_type = CAM_CTLR_COLOR_RGB565,
        .output_data_color_type = CAM_CTLR_COLOR_RGB565,
        .queue_items = CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS,
        .byte_swap_en = byte_swap_en,
        .bk_buffer_dis = false,
    };
    err = esp_cam_new_csi_ctlr(&csi_cfg, cam_ctlr);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cam_new_csi_ctlr failed: %s", esp_err_to_name(err));
        return err;
    }

    esp_cam_ctlr_evt_cbs_t cbs = {
        .on_get_new_trans = camera_get_new_trans,
        .on_trans_finished = camera_trans_finished,
    };
    err = esp_cam_ctlr_register_event_callbacks(*cam_ctlr, &cbs, NULL);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cam_ctlr_register_event_callbacks failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_cam_ctlr_enable(*cam_ctlr);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cam_ctlr_enable failed: %s", esp_err_to_name(err));
        return err;
    }
    return ESP_OK;
}

static esp_err_t camera_start_stream(esp_cam_ctlr_handle_t cam_ctlr, esp_sccb_io_handle_t sccb)
{
    esp_cam_sensor_config_t sensor_cfg = {
        .sccb_handle = sccb,
        /* J4 RESET/PWDN/MCLK mapping is UNVERIFIED.  Do not guess GPIO50/51:
         * hardware/docs/baseline.md 4.3 only says they are "reserved for
         * camera control/sync", not which signal is which.  A module with its
         * own 24 MHz oscillator and power-on reset is required for -1 here. */
        .reset_pin = -1,
        .pwdn_pin = -1,
        .xclk_pin = -1,
        .sensor_port = ESP_CAM_SENSOR_MIPI_CSI,
    };
    esp_cam_sensor_device_t *sensor = ov5645_detect(&sensor_cfg);
    if (sensor == NULL) {
        ESP_LOGE(TAG, "OV5645 detect failed (SCCB addr 0x%02x, SDA=%d, SCL=%d)",
                 CAM_SCCB_ADDR, CONFIG_CAMERA_CAPTURE_SCCB_SDA, CONFIG_CAMERA_CAPTURE_SCCB_SCL);
        return ESP_ERR_NOT_FOUND;
    }
    ESP_LOGI(TAG, "sensor=%s", esp_cam_sensor_get_name(sensor));

    esp_cam_sensor_format_array_t formats = {0};
    esp_err_t err = esp_cam_sensor_query_format(sensor, &formats);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "query_format failed: %s", esp_err_to_name(err));
        return err;
    }
    const esp_cam_sensor_format_t *selected = NULL;
    for (int i = 0; i < formats.count; i++) {
        ESP_LOGI(TAG, "format[%d]=%s", i, formats.format_array[i].name);
        if (strstr(formats.format_array[i].name, "RGB565") != NULL &&
                formats.format_array[i].width == CAM_H_RES &&
                formats.format_array[i].height == CAM_V_RES) {
            selected = &formats.format_array[i];
        }
    }
    if (selected == NULL) {
        ESP_LOGE(TAG, "no RGB565 %dx%d format reported by sensor", CAM_H_RES, CAM_V_RES);
        return ESP_ERR_NOT_SUPPORTED;
    }
    err = esp_cam_sensor_set_format(sensor, selected);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "set_format(%s) failed: %s", selected->name, esp_err_to_name(err));
        return err;
    }
    ESP_LOGI(TAG, "format selected: %s", selected->name);

    err = esp_cam_ctlr_start(cam_ctlr);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cam_ctlr_start failed: %s", esp_err_to_name(err));
        return err;
    }

    int enable = 1;
    err = esp_cam_sensor_ioctl(sensor, ESP_CAM_SENSOR_IOC_S_STREAM, &enable);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "stream on failed: %s", esp_err_to_name(err));
        return err;
    }
    return ESP_OK;
}

static void log_memory(const char *stage)
{
    ESP_LOGI(TAG,
             "CAMERA_MEMORY stage=%s frame_buffer_bytes=%d frame_buffers=%d "
             "jpeg_buffer_bytes=%d psram_free=%u psram_largest=%u internal_free=%u",
             stage, CAM_RGB565_BYTES, CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS, CAM_JPEG_MAX_BYTES,
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM),
             (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM),
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
}

void app_main(void)
{
    ESP_LOGI(TAG, "P4 camera capture harness: %dx%d RGB565, %d buffers, %d samples, %d s soak",
             CAM_H_RES, CAM_V_RES, CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS,
             CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT, CONFIG_CAMERA_CAPTURE_SOAK_SECONDS);

    esp_err_t err = uart_output_init();
    if (err != ESP_OK) {
        return;
    }

    s_free_q = xQueueCreate(CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS, sizeof(uint8_t));
    s_done_q = xQueueCreate(CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS, sizeof(uint8_t));
    if (s_free_q == NULL || s_done_q == NULL) {
        ESP_LOGE(TAG, "queue allocation failed");
        return;
    }

    for (int i = 0; i < CONFIG_CAMERA_CAPTURE_FRAME_BUFFERS; i++) {
        /* 128-byte alignment covers the P4 data-cache line (64 or 128 B) and
         * the CSI/DW-GDMA requirement; the frame size is a multiple of 128. */
        s_frame_buf[i] = heap_caps_aligned_alloc(128, CAM_RGB565_BYTES, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        if (s_frame_buf[i] == NULL) {
            ESP_LOGE(TAG, "frame buffer %d allocation failed (%d bytes)", i, CAM_RGB565_BYTES);
            log_memory("frame_alloc_failed");
            return;
        }
        uint8_t index = (uint8_t)i;
        xQueueSend(s_free_q, &index, 0);
    }

    /* The JPEG encoder checks that the output bit stream is aligned to the
     * external-memory cache line, so it must be allocated with this helper
     * (a plain heap_caps_malloc can return a non-aligned pointer). */
    jpeg_encode_memory_alloc_cfg_t mem_cfg = {
        .buffer_direction = JPEG_ENC_ALLOC_OUTPUT_BUFFER,
    };
    s_jpeg_buf = jpeg_alloc_encoder_mem(CAM_JPEG_MAX_BYTES, &mem_cfg, &s_jpeg_buf_size);
    if (s_jpeg_buf == NULL) {
        ESP_LOGE(TAG, "JPEG buffer allocation failed");
        return;
    }
    log_memory("allocated");

    jpeg_encode_engine_cfg_t jpeg_cfg = {
        .intr_priority = 0,
        .timeout_ms = 1000,
    };
    err = jpeg_new_encoder_engine(&jpeg_cfg, &s_jpeg_encoder);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "jpeg_new_encoder_engine failed: %s", esp_err_to_name(err));
        return;
    }

    i2c_master_bus_handle_t i2c_bus = NULL;
    esp_sccb_io_handle_t sccb = NULL;
    esp_cam_ctlr_handle_t cam_ctlr = NULL;
    err = camera_init(&i2c_bus, &sccb, &cam_ctlr);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "CAMERA_RESULT status=FAIL stage=controller_init");
        return;
    }

    err = camera_start_stream(cam_ctlr, sccb);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "CAMERA_RESULT status=FAIL stage=sensor_start err=%s", esp_err_to_name(err));
        return;
    }

    int samples_sent = 0;
    int total_frames = 0;
    int soak_frames = 0;
    int64_t soak_start_us = 0;
    int64_t last_progress_us = esp_timer_get_time();
    uint32_t dropped_at_soak_start = 0;
    int64_t capture_start_us = esp_timer_get_time();

    while (true) {
        uint8_t index;
        if (xQueueReceive(s_done_q, &index, pdMS_TO_TICKS(1000)) != pdTRUE) {
            int64_t elapsed_us = esp_timer_get_time() - capture_start_us;
            if (samples_sent < CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT && elapsed_us > 10000000) {
                ESP_LOGE(TAG, "CAMERA_RESULT status=FAIL reason=no_frames");
                return;
            }
            if (soak_start_us > 0) {
                int64_t soak_us = esp_timer_get_time() - soak_start_us;
                if (soak_us > ((int64_t)CONFIG_CAMERA_CAPTURE_SOAK_SECONDS + 10) * 1000000) {
                    ESP_LOGE(TAG, "CAMERA_RESULT status=FAIL reason=frame_timeout");
                    break;
                }
            }
            continue;
        }

        total_frames++;
        if (samples_sent < CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT) {
            size_t jpeg_size = 0;
            err = camera_encode_frame(s_frame_buf[index], s_jpeg_buf, &jpeg_size);
            if (err == ESP_OK && jpeg_size > 4 &&
                    s_jpeg_buf[0] == 0xFF && s_jpeg_buf[1] == 0xD8 &&
                    s_jpeg_buf[jpeg_size - 2] == 0xFF && s_jpeg_buf[jpeg_size - 1] == 0xD9) {
                err = camera_send_jpeg((uint16_t)samples_sent, s_jpeg_buf, jpeg_size);
                if (err == ESP_OK) {
                    ESP_LOGI(TAG, "CAMERA_SAMPLE index=%d jpeg_bytes=%u crc=0x%08" PRIx32,
                             samples_sent, (unsigned)jpeg_size,
                             esp_rom_crc32_le(0, s_jpeg_buf, (uint32_t)jpeg_size));
                    samples_sent++;
                } else {
                    ESP_LOGE(TAG, "UART send failed for sample %d: %s", samples_sent, esp_err_to_name(err));
                }
            } else {
                ESP_LOGE(TAG, "frame %d is not a valid JPEG (size=%u, err=%s)",
                         samples_sent, (unsigned)jpeg_size, esp_err_to_name(err));
            }
            if (samples_sent == CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT) {
                soak_start_us = esp_timer_get_time();
                dropped_at_soak_start = s_no_free_buffer;
                last_progress_us = soak_start_us;
                ESP_LOGI(TAG, "CAMERA_SOAK_START duration_s=%d dropped_so_far=%" PRIu32,
                         CONFIG_CAMERA_CAPTURE_SOAK_SECONDS, s_no_free_buffer);
            }
        } else {
            soak_frames++;
        }

        uint8_t free_index = index;
        xQueueSend(s_free_q, &free_index, 0);

        int64_t now_us = esp_timer_get_time();
        if (soak_start_us > 0 && now_us - last_progress_us >= 10000000) {
            int64_t soak_us = now_us - soak_start_us;
            ESP_LOGI(TAG, "CAMERA_SOAK_PROGRESS elapsed_s=%" PRId64 " frames=%d dropped=%" PRIu32,
                     soak_us / 1000000, soak_frames, s_no_free_buffer - dropped_at_soak_start);
            last_progress_us = now_us;
        }

        if (soak_start_us > 0 &&
                now_us - soak_start_us >= (int64_t)CONFIG_CAMERA_CAPTURE_SOAK_SECONDS * 1000000) {
            break;
        }
    }

    int64_t soak_us = esp_timer_get_time() - soak_start_us;
    double fps = (soak_us > 0) ? ((double)soak_frames * 1000000.0 / (double)soak_us) : 0.0;
    uint32_t dropped_soak = s_no_free_buffer - dropped_at_soak_start;

    ESP_LOGI(TAG, "CAMERA_SAMPLES sent=%d requested=%d", samples_sent, CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT);
    ESP_LOGI(TAG, "CAMERA_SOAK_DONE duration_s=%.1f frames=%d fps=%.2f dropped=%" PRIu32,
             (double)soak_us / 1000000.0, soak_frames, fps, dropped_soak);
    log_memory("after_soak");

    bool pass = (samples_sent == CONFIG_CAMERA_CAPTURE_SAMPLE_COUNT) &&
                (soak_us >= (int64_t)CONFIG_CAMERA_CAPTURE_SOAK_SECONDS * 1000000) &&
                (dropped_soak == 0) && (soak_frames > 0);
    ESP_LOGI(TAG, "CAMERA_RESULT status=%s samples=%d soak_frames=%d fps=%.2f dropped=%" PRIu32,
             pass ? "PASS" : "FAIL", samples_sent, soak_frames, fps, dropped_soak);

    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}