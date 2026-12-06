/*
 * ESP32-P4 PSRAM bring-up and validation firmware (T03)
 *
 * Target board : WTDKP4C5-S1 (WT01P4C5-S1-N16R16 or -N16R32)
 * PSRAM        : in-package 16-line HEX PSRAM, no external pins
 * Console      : UART0, GPIO37 TX / GPIO38 RX, 115200 8N1
 *
 * The firmware reports chip / flash / PSRAM facts and then runs:
 *   1. capacity check against the two documented core-board variants
 *   2. full-range page-address uniqueness test
 *   3. six data patterns over a 1 MiB buffer (cache writeback + invalidate)
 *   4. walking-one-bit test over a 64 KiB window
 *   5. memset / read / memcpy bandwidth over two large buffers
 *   6. continuous stability test (default 600 s) with zero-error criterion
 *
 * Every test that must touch physical PSRAM is bracketed by esp_cache_msync()
 * so that stale cache contents cannot hide a memory error.
 */

#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "esp_cache.h"
#include "esp_chip_info.h"
#include "esp_flash.h"
#include "esp_heap_caps.h"
#include "esp_idf_version.h"
#include "esp_log.h"
#include "esp_psram.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#define TAG "psram_test"

#define KIB             1024U
#define MIB             (1024U * KIB)
#define PAGE_SIZE       4096U
#define CACHE_ALIGN     128U
#define MAX_MISMATCH_LOG 8

/* Keep the checksum observable so the optimizer cannot drop the read pass. */
static volatile uint32_t s_checksum_sink;

static const char *chip_model_name(esp_chip_model_t model)
{
    switch (model) {
    case CHIP_ESP32:   return "ESP32";
    case CHIP_ESP32S2: return "ESP32-S2";
    case CHIP_ESP32S3: return "ESP32-S3";
    case CHIP_ESP32C3: return "ESP32-C3";
    case CHIP_ESP32C2: return "ESP32-C2";
    case CHIP_ESP32C6: return "ESP32-C6";
    case CHIP_ESP32H2: return "ESP32-H2";
    case CHIP_ESP32P4: return "ESP32-P4";
    default:           return "UNKNOWN";
    }
}

static void log_environment(void)
{
    esp_chip_info_t chip;
    esp_chip_info(&chip);

    uint32_t flash_size = 0;
    esp_err_t err = esp_flash_get_size(NULL, &flash_size);

    ESP_LOGI(TAG, "================================================================");
    ESP_LOGI(TAG, " ESP32-P4 PSRAM validation firmware");
    ESP_LOGI(TAG, " build        : %s %s", __DATE__, __TIME__);
    ESP_LOGI(TAG, " IDF version  : %s", esp_get_idf_version());
    ESP_LOGI(TAG, " chip         : %s (model=%d, rev=%u, cores=%u, features=0x%08" PRIx32 ")",
             chip_model_name(chip.model), (int)chip.model,
             (unsigned)chip.revision, (unsigned)chip.cores,
             (uint32_t)chip.features);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, " flash        : %" PRIu32 " bytes (%" PRIu32 " MiB)",
                 flash_size, flash_size / MIB);
    } else {
        ESP_LOGE(TAG, " flash        : esp_flash_get_size failed (%s)", esp_err_to_name(err));
    }

#if CONFIG_SPIRAM
    bool psram_init = esp_psram_is_initialized();
    size_t psram_phys = esp_psram_get_size();
    size_t psram_heap_total = heap_caps_get_total_size(MALLOC_CAP_SPIRAM);
    size_t psram_heap_free = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
    size_t psram_largest = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);

    ESP_LOGI(TAG, " psram init   : %s", psram_init ? "yes" : "NO");
    ESP_LOGI(TAG, " psram size   : %u bytes (%u MiB) [physical, from bootloader]",
             (unsigned)psram_phys, (unsigned)(psram_phys / MIB));
    ESP_LOGI(TAG, " psram heap   : total=%u bytes (%u MiB), free=%u bytes, largest=%u bytes",
             (unsigned)psram_heap_total, (unsigned)(psram_heap_total / MIB),
             (unsigned)psram_heap_free, (unsigned)psram_largest);
    ESP_LOGI(TAG, " psram config : mode=HEX speed=%d MHz memtest=%d",
             CONFIG_SPIRAM_SPEED, CONFIG_SPIRAM_MEMTEST);

    if (psram_phys == 16 * MIB) {
        ESP_LOGI(TAG, " board match  : 16 MiB PSRAM -> WT01P4C5-S1-N16R16");
    } else if (psram_phys == 32 * MIB) {
        ESP_LOGI(TAG, " board match  : 32 MiB PSRAM -> WT01P4C5-S1-N16R32");
    } else {
        ESP_LOGW(TAG, " board match  : unexpected PSRAM size %u MiB "
                      "(documented variants are 16 MiB and 32 MiB)",
                 (unsigned)(psram_phys / MIB));
    }

    ESP_LOGI(TAG, "PSRAM_INFO:initialized=%d;physical_bytes=%u;heap_total=%u;heap_free=%u;"
                  "largest_block=%u;flash_bytes=%" PRIu32 ";idf=%s",
             psram_init ? 1 : 0, (unsigned)psram_phys, (unsigned)psram_heap_total,
             (unsigned)psram_heap_free, (unsigned)psram_largest, flash_size,
             esp_get_idf_version());
#else
    ESP_LOGE(TAG, "CONFIG_SPIRAM is disabled: this firmware requires PSRAM");
    ESP_LOGI(TAG, "PSRAM_INFO:initialized=0;physical_bytes=0;heap_total=0;heap_free=0;"
                  "largest_block=0;flash_bytes=%" PRIu32 ";idf=%s",
             flash_size, esp_get_idf_version());
#endif
}

#if CONFIG_SPIRAM
static bool cache_writeback(void *addr, size_t size)
{
    esp_err_t err = esp_cache_msync(addr, size,
                                    ESP_CACHE_MSYNC_FLAG_DIR_C2M |
                                    ESP_CACHE_MSYNC_FLAG_INVALIDATE);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cache_msync(C2M) failed at %p size %u: %s",
                 addr, (unsigned)size, esp_err_to_name(err));
        return false;
    }
    return true;
}

static bool cache_invalidate(void *addr, size_t size)
{
    esp_err_t err = esp_cache_msync(addr, size, ESP_CACHE_MSYNC_FLAG_DIR_M2C);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_cache_msync(M2C) failed at %p size %u: %s",
                 addr, (unsigned)size, esp_err_to_name(err));
        return false;
    }
    return true;
}

static void *psram_alloc(size_t size)
{
    void *p = heap_caps_aligned_alloc(CACHE_ALIGN, size, MALLOC_CAP_SPIRAM);
    if (p == NULL) {
        ESP_LOGE(TAG, "PSRAM allocation failed: %u bytes", (unsigned)size);
    }
    return p;
}

static void fill_pattern(uint32_t *buf, size_t words, unsigned pattern, uint32_t seed)
{
    for (size_t i = 0; i < words; i++) {
        switch (pattern) {
        case 0:  buf[i] = 0x00000000U; break;
        case 1:  buf[i] = 0xFFFFFFFFU; break;
        case 2:  buf[i] = 0x55555555U; break;
        case 3:  buf[i] = 0xAAAAAAAAU; break;
        case 4:  buf[i] = (uint32_t)((i & 0xFFU) * 0x01010101U); break;
        case 5:  buf[i] = 0xA5A50000U ^ (uint32_t)(i * 2654435761U) ^ seed; break;
        default: buf[i] = 0xDEADBEEFU; break;
        }
    }
}

static size_t verify_pattern(const uint32_t *buf, size_t words, unsigned pattern,
                             uint32_t seed, const char *label)
{
    size_t errors = 0;
    for (size_t i = 0; i < words; i++) {
        uint32_t expected;
        switch (pattern) {
        case 0:  expected = 0x00000000U; break;
        case 1:  expected = 0xFFFFFFFFU; break;
        case 2:  expected = 0x55555555U; break;
        case 3:  expected = 0xAAAAAAAAU; break;
        case 4:  expected = (uint32_t)((i & 0xFFU) * 0x01010101U); break;
        case 5:  expected = 0xA5A50000U ^ (uint32_t)(i * 2654435761U) ^ seed; break;
        default: expected = 0xDEADBEEFU; break;
        }
        if (buf[i] != expected) {
            if (errors < MAX_MISMATCH_LOG) {
                ESP_LOGE(TAG, "%s: mismatch at word %u: got 0x%08" PRIx32
                              " expected 0x%08" PRIx32,
                         label, (unsigned)i, buf[i], expected);
            }
            errors++;
        }
    }
    return errors;
}

/*
 * Write one word into the first word of every 4 KiB page of the largest
 * contiguous PSRAM block, flush + invalidate the cache, then read the words
 * back.  Duplicate physical addresses (aliasing) show up as wrong page tags.
 */
static bool test_capacity_and_addressing(size_t psram_phys)
{
    size_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);
    /*
     * Leave 64 KiB of headroom: heap_caps_aligned_alloc() needs allocator
     * metadata and cache-line alignment, so allocating the exact largest
     * free block can fail even when the block is genuinely free.
     */
    const size_t capacity_margin = 64 * 1024;
    size_t test_size = 0;
    if (largest > capacity_margin) {
        test_size = (largest - capacity_margin) & ~(size_t)(PAGE_SIZE - 1);
    }
    if (test_size > psram_phys) {
        test_size = psram_phys & ~(size_t)(PAGE_SIZE - 1);
    }
    if (test_size < 1 * MIB) {
        ESP_LOGE(TAG, "capacity: only %u bytes contiguous PSRAM, need >= 1 MiB",
                 (unsigned)test_size);
        return false;
    }

    uint8_t *buf = psram_alloc(test_size);
    if (buf == NULL) {
        return false;
    }
    size_t pages = test_size / PAGE_SIZE;

    ESP_LOGI(TAG, "capacity: probing %u pages (%u bytes, %.2f MiB)",
             (unsigned)pages, (unsigned)test_size, (double)test_size / MIB);

    for (size_t i = 0; i < pages; i++) {
        *(volatile uint32_t *)(buf + i * PAGE_SIZE) = 0x5A5A0000U ^ (uint32_t)i;
    }
    bool ok = cache_writeback(buf, test_size);
    if (ok) {
        ok = cache_invalidate(buf, test_size);
    }

    size_t errors = 0;
    for (size_t i = 0; ok && i < pages; i++) {
        uint32_t expected = 0x5A5A0000U ^ (uint32_t)i;
        uint32_t got = *(volatile uint32_t *)(buf + i * PAGE_SIZE);
        if (got != expected) {
            if (errors < MAX_MISMATCH_LOG) {
                ESP_LOGE(TAG, "capacity: page %u tag mismatch: got 0x%08" PRIx32
                              " expected 0x%08" PRIx32,
                         (unsigned)i, got, expected);
            }
            errors++;
        }
    }

    heap_caps_free(buf);

    bool pass = ok && (errors == 0);
    ESP_LOGI(TAG, "PSRAM_TEST:capacity;pages=%u;bytes=%u;errors=%u;status=%s",
             (unsigned)pages, (unsigned)test_size, (unsigned)errors,
             pass ? "PASS" : "FAIL");
    return pass;
}

static bool test_data_patterns(size_t psram_phys)
{
    size_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);
    size_t test_size = 1 * MIB;
    if (test_size > largest / 2) {
        test_size = (largest / 2) & ~(size_t)(PAGE_SIZE - 1);
    }
    if (test_size < 256 * KIB) {
        ESP_LOGE(TAG, "patterns: not enough PSRAM (%u bytes free)",
                 (unsigned)largest);
        return false;
    }
    if (test_size > psram_phys) {
        test_size = psram_phys & ~(size_t)(PAGE_SIZE - 1);
    }

    uint32_t *buf = psram_alloc(test_size);
    if (buf == NULL) {
        return false;
    }
    size_t words = test_size / sizeof(uint32_t);

    ESP_LOGI(TAG, "patterns: %u bytes, 6 data patterns + walking-one", (unsigned)test_size);

    bool ok = true;
    size_t total_errors = 0;
    for (unsigned pattern = 0; pattern < 6; pattern++) {
        fill_pattern(buf, words, pattern, 0);
        if (!cache_writeback(buf, test_size) || !cache_invalidate(buf, test_size)) {
            ok = false;
            break;
        }
        size_t errors = verify_pattern(buf, words, pattern, 0, "patterns");
        total_errors += errors;
        ESP_LOGI(TAG, "patterns: pattern %u (%s) errors=%u",
                 pattern, pattern == 0 ? "0x00" : pattern == 1 ? "0xFF" :
                 pattern == 2 ? "0x55" : pattern == 3 ? "0xAA" :
                 pattern == 4 ? "increment" : "address-xor",
                 (unsigned)errors);
        if (errors != 0) {
            ok = false;
        }
    }

    /* Walking-one over a 64 KiB window: each of the 32 data bits once. */
    size_t walk_size = 64 * KIB;
    if (walk_size > test_size) {
        walk_size = test_size;
    }
    size_t walk_words = walk_size / sizeof(uint32_t);
    for (unsigned bit = 0; ok && bit < 32; bit++) {
        uint32_t value = 1U << bit;
        for (size_t i = 0; i < walk_words; i++) {
            buf[i] = value;
        }
        if (!cache_writeback(buf, walk_size) || !cache_invalidate(buf, walk_size)) {
            ok = false;
            break;
        }
        size_t errors = 0;
        for (size_t i = 0; i < walk_words; i++) {
            if (buf[i] != value) {
                if (errors < MAX_MISMATCH_LOG) {
                    ESP_LOGE(TAG, "walking-one: bit %u word %u got 0x%08" PRIx32
                                  " expected 0x%08" PRIx32,
                             bit, (unsigned)i, buf[i], value);
                }
                errors++;
            }
        }
        total_errors += errors;
        if (errors != 0) {
            ok = false;
        }
    }

    heap_caps_free(buf);
    ESP_LOGI(TAG, "PSRAM_TEST:patterns;bytes=%u;errors=%u;status=%s",
             (unsigned)test_size, (unsigned)total_errors, ok ? "PASS" : "FAIL");
    return ok;
}

static uint32_t checksum_words(const uint32_t *buf, size_t words)
{
    uint32_t sum = 0x811C9DC5U;
    for (size_t i = 0; i < words; i++) {
        sum = (sum ^ buf[i]) * 16777619U;
    }
    return sum;
}

static bool test_bandwidth(void)
{
    size_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);
    size_t margin = 512 * KIB;
    size_t per = (size_t)CONFIG_PSRAM_TEST_BANDWIDTH_KB * KIB;

    if (largest < 2 * 256 * KIB + margin) {
        ESP_LOGW(TAG, "bandwidth: not enough PSRAM (largest=%u), skipped",
                 (unsigned)largest);
        return false;
    }
    size_t max_per = ((largest - margin) / 2) & ~(size_t)(CACHE_ALIGN - 1);
    if (per > max_per) {
        per = max_per;
    }
    per &= ~(size_t)(CACHE_ALIGN - 1);
    if (per < 256 * KIB) {
        ESP_LOGW(TAG, "bandwidth: effective buffer %u bytes too small, skipped",
                 (unsigned)per);
        return false;
    }

    uint8_t *src = psram_alloc(per);
    uint8_t *dst = psram_alloc(per);
    if (src == NULL || dst == NULL) {
        if (src) heap_caps_free(src);
        if (dst) heap_caps_free(dst);
        return false;
    }

    ESP_LOGI(TAG, "bandwidth: buffer=%u bytes per direction, 3 rounds, "
                  "cache writeback/invalidate included", (unsigned)per);

    double best_write = 0, best_read = 0, best_copy = 0;
    double sum_write = 0, sum_read = 0, sum_copy = 0;
    bool ok = true;

    for (int round = 0; round < 3; round++) {
        int64_t t0, t1;

        t0 = esp_timer_get_time();
        memset(dst, 0xA5, per);
        if (!cache_writeback(dst, per)) {
            ok = false;
            break;
        }
        t1 = esp_timer_get_time();
        double write_mbs = (double)per / (double)(t1 - t0);

        if (!cache_invalidate(src, per)) {
            ok = false;
            break;
        }
        t0 = esp_timer_get_time();
        s_checksum_sink = checksum_words((const uint32_t *)src, per / sizeof(uint32_t));
        t1 = esp_timer_get_time();
        double read_mbs = (double)per / (double)(t1 - t0);

        t0 = esp_timer_get_time();
        memcpy(dst, src, per);
        if (!cache_writeback(dst, per)) {
            ok = false;
            break;
        }
        t1 = esp_timer_get_time();
        double copy_mbs = (double)per / (double)(t1 - t0);

        sum_write += write_mbs;
        sum_read += read_mbs;
        sum_copy += copy_mbs;
        if (write_mbs > best_write) best_write = write_mbs;
        if (read_mbs > best_read) best_read = read_mbs;
        if (copy_mbs > best_copy) best_copy = copy_mbs;

        ESP_LOGI(TAG, "bandwidth: round %d write=%.2f MB/s read=%.2f MB/s "
                      "memcpy=%.2f MB/s checksum=0x%08" PRIx32,
                 round + 1, write_mbs, read_mbs, copy_mbs, s_checksum_sink);
    }

    if (ok) {
        ESP_LOGI(TAG, "PSRAM_TEST:bandwidth;bytes=%u;write_avg=%.2f;write_best=%.2f;"
                      "read_avg=%.2f;read_best=%.2f;copy_avg=%.2f;copy_best=%.2f;status=PASS",
                 (unsigned)per, sum_write / 3.0, best_write, sum_read / 3.0,
                 best_read, sum_copy / 3.0, best_copy);
    } else {
        ESP_LOGE(TAG, "PSRAM_TEST:bandwidth;bytes=%u;status=FAIL", (unsigned)per);
    }

    heap_caps_free(src);
    heap_caps_free(dst);
    return ok;
}

static bool test_stability(size_t psram_phys)
{
    size_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);
    size_t block = (size_t)CONFIG_PSRAM_TEST_BLOCK_KB * KIB;
    if (block > largest) {
        block = largest & ~(size_t)(CACHE_ALIGN - 1);
    }
    block &= ~(size_t)(CACHE_ALIGN - 1);
    if (block < 16 * KIB) {
        ESP_LOGE(TAG, "stability: block size %u too small", (unsigned)block);
        return false;
    }
    if (block > psram_phys) {
        block = psram_phys & ~(size_t)(CACHE_ALIGN - 1);
    }

    uint32_t *buf = psram_alloc(block);
    if (buf == NULL) {
        return false;
    }
    size_t words = block / sizeof(uint32_t);
    uint32_t seed = 0x12345678U;
    size_t total_errors = 0;
    size_t cache_errors = 0;
    uint64_t iterations = 0;
    uint64_t verified_bytes = 0;

    const int64_t duration_us = (int64_t)CONFIG_PSRAM_TEST_STRESS_SECONDS * 1000000LL;
    const int64_t start_us = esp_timer_get_time();
    int64_t next_report_us = start_us + 10 * 1000000LL;

    ESP_LOGI(TAG, "stability: block=%u bytes, duration=%d s, error criterion = 0",
             (unsigned)block, CONFIG_PSRAM_TEST_STRESS_SECONDS);

    for (;;) {
        int64_t now = esp_timer_get_time();
        if (now - start_us >= duration_us) {
            break;
        }

        seed = seed * 1664525U + 1013904223U;
        fill_pattern(buf, words, 5, seed);
        if (!cache_writeback(buf, block)) {
            cache_errors++;
        }
        if (!cache_invalidate(buf, block)) {
            cache_errors++;
        }
        size_t errors = verify_pattern(buf, words, 5, seed, "stability");
        total_errors += errors;
        iterations++;
        verified_bytes += block;

        if (now >= next_report_us) {
            int64_t elapsed_s = (now - start_us) / 1000000LL;
            ESP_LOGI(TAG, "stability: elapsed=%d s iterations=%" PRIu64
                          " verified=%.2f MiB errors=%u cache_errors=%u",
                     (int)elapsed_s, iterations,
                     (double)verified_bytes / MIB, (unsigned)total_errors,
                     (unsigned)cache_errors);
            next_report_us += 10 * 1000000LL;
        }

        /* Feed the idle task frequently enough to avoid the 5 s task WDT.
         * One tick also creates a short retention gap. */
        if ((iterations & 0x1FU) == 0) {
            vTaskDelay(1);
        }
    }

    /* Retention check: last pattern must survive a 100 ms pause. */
    vTaskDelay(pdMS_TO_TICKS(100));
    if (!cache_invalidate(buf, block)) {
        cache_errors++;
    }
    size_t retention_errors = verify_pattern(buf, words, 5, seed, "retention");
    total_errors += retention_errors;

    heap_caps_free(buf);

    bool pass = (total_errors == 0) && (cache_errors == 0);
    ESP_LOGI(TAG, "PSRAM_STRESS_RESULT:block_bytes=%u;duration_s=%d;iterations=%" PRIu64
                  ";verified_bytes=%" PRIu64 ";errors=%u;cache_errors=%u;"
                  "retention_errors=%u;status=%s",
             (unsigned)block, CONFIG_PSRAM_TEST_STRESS_SECONDS, iterations,
             verified_bytes, (unsigned)total_errors, (unsigned)cache_errors,
             (unsigned)retention_errors, pass ? "PASS" : "FAIL");
    return pass;
}
#endif /* CONFIG_SPIRAM */

void app_main(void)
{
    log_environment();

#if CONFIG_SPIRAM
    bool psram_ready = esp_psram_is_initialized() && esp_psram_get_size() > 0;
    size_t psram_phys = esp_psram_get_size();

    bool capacity_ok = false;
    bool patterns_ok = false;
    bool bandwidth_ok = false;
    bool stability_ok = false;

    if (!psram_ready) {
        ESP_LOGE(TAG, "PSRAM is not initialized: aborting tests");
    } else {
        capacity_ok = test_capacity_and_addressing(psram_phys);
        patterns_ok = test_data_patterns(psram_phys);
        bandwidth_ok = test_bandwidth();
        if (capacity_ok && patterns_ok) {
            stability_ok = test_stability(psram_phys);
        } else {
            ESP_LOGE(TAG, "stability: skipped because capacity/patterns failed");
        }
    }

    bool pass = psram_ready && capacity_ok && patterns_ok && bandwidth_ok && stability_ok;
    ESP_LOGI(TAG, "PSRAM_SUMMARY:capacity_ok=%d;patterns_ok=%d;bandwidth_ok=%d;"
                  "stability_ok=%d;status=%s",
             capacity_ok, patterns_ok, bandwidth_ok, stability_ok,
             pass ? "PASS" : "FAIL");
    ESP_LOGI(TAG, "PSRAM_TEST_DONE status=%s", pass ? "PASS" : "FAIL");

    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
#else
    ESP_LOGE(TAG, "PSRAM_TEST_DONE status=FAIL (CONFIG_SPIRAM=n)");
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
#endif
}