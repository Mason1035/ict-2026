#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TAG "sim"
#define ESP_LOGE(...) test_log(__VA_ARGS__)
#define ESP_LOGD(...) test_log(__VA_ARGS__)
#define SOC_SDMMC_PSRAM_DMA_CAPABLE 0

typedef int esp_err_t;
enum {
    ESP_OK, ESP_ERR_NO_MEM = 0x101, ESP_ERR_INVALID_STATE = 0x103,
    ESP_ERR_INVALID_SIZE = 0x104, ESP_ERR_TIMEOUT = 0x107,
    ESP_ERR_INVALID_RESPONSE = 0x108,
};
enum {
    SECTOR_BYTES = 512, SCF_CMD_ADTC = 1, SCF_RSP_R1 = 2, MALLOC_CAP_DMA = 1,
    SD_OCR_SDHC_CAP = 1U << 30, SD_SPI_R2_CARD_LOCKED = 1,
    SDMMC_WRITE_CMD_TIMEOUT_MS = 5000,
    MMC_WRITE_BLOCK_SINGLE = 24, MMC_WRITE_BLOCK_MULTIPLE = 25,
};
typedef struct {
    struct { size_t sector_size, capacity; } csd;
    struct { int slot; bool (*check_buffer_alignment)(int, const void *, size_t); } host;
    uint32_t ocr;
    bool spi;
} sdmmc_card_t;
typedef struct {
    uint32_t opcode, arg;
    size_t flags, blklen, datalen, buflen;
    int timeout_ms;
    void *data;
} sdmmc_command_t;

static struct {
    bool aligned, external, no_mem;
    size_t alignment_bytes;
    unsigned allocations, writes, status_reads, fail_write, fail_status;
    sdmmc_command_t cmds[3];
    uint8_t first_byte[3];
    uint32_t status;
} card;

static void test_log(const char *tag, const char *format, ...) { (void)tag; (void)format; }
static bool host_is_spi(const sdmmc_card_t *dev) { return dev->spi; }
static bool esp_ptr_external_ram(const void *src) { (void)src; return card.external; }
static bool check_alignment(int slot, const void *src, size_t bytes)
{
    (void)slot;
    assert(src);
    card.alignment_bytes = bytes;
    return card.aligned;
}
static void *heap_caps_malloc(size_t bytes, int caps)
{
    assert(caps == MALLOC_CAP_DMA && bytes == SECTOR_BYTES);
    ++card.allocations;
    return card.no_mem ? NULL : malloc(bytes);
}
static size_t heap_caps_get_allocated_size(void *buffer) { assert(buffer); return SECTOR_BYTES; }
static esp_err_t sdmmc_send_cmd(sdmmc_card_t *dev, sdmmc_command_t *cmd)
{
    (void)dev;
    assert(card.writes == card.status_reads && card.writes < 3);
    card.cmds[card.writes] = *cmd;
    card.first_byte[card.writes] = *(const uint8_t *)cmd->data;
    return ++card.writes == card.fail_write ? ESP_ERR_TIMEOUT : ESP_OK;
}
static esp_err_t sdmmc_send_cmd_send_status(sdmmc_card_t *dev, uint32_t *status)
{
    (void)dev;
    assert(card.writes == card.status_reads + 1);
    *status = card.status;
    return ++card.status_reads == card.fail_status ? ESP_ERR_TIMEOUT : ESP_OK;
}
static esp_err_t sdmmc_wait_for_idle(sdmmc_card_t *dev, uint32_t status)
{
    (void)dev;
    (void)status;
    return ESP_OK;
}
static esp_err_t sdmmc_send_cmd_num_of_written_blocks(sdmmc_card_t *dev, size_t *count)
{
    (void)dev;
    *count = 0;
    return ESP_OK;
}
static void vTaskDelay(int ticks) { (void)ticks; }

#include "write.inc"

static void reset_card(void)
{
    memset(&card, 0, sizeof(card));
    card.aligned = true;
}
static void check_sectors(const uint8_t *data, unsigned stride, bool direct)
{
    assert(card.writes == 3 && card.status_reads == 3);
    assert(card.alignment_bytes == 3 * SECTOR_BYTES && card.allocations == (direct ? 0 : 1));
    for (unsigned i = 0; i < 3; ++i) {
        const sdmmc_command_t *cmd = &card.cmds[i];
        assert(cmd->opcode == 24 && cmd->arg == (7 + i) * stride);
        assert(cmd->datalen == SECTOR_BYTES && cmd->buflen == SECTOR_BYTES);
        assert(cmd->timeout_ms == SDMMC_WRITE_CMD_TIMEOUT_MS);
        assert(card.first_byte[i] == 10 + i);
        if (direct) assert(cmd->data == data + i * SECTOR_BYTES);
    }
}

int main(void)
{
    sdmmc_card_t dev = {
        .csd = {SECTOR_BYTES, 10}, .host = {.check_buffer_alignment = check_alignment},
        .ocr = SD_OCR_SDHC_CAP, .spi = true,
    };
    uint8_t data[3 * SECTOR_BYTES] = {0};
    for (unsigned i = 0; i < 3; ++i) data[i * SECTOR_BYTES] = 10 + i;

    reset_card();
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_OK);
    check_sectors(data, 1, true);
    puts("PASS aligned SPI request becomes CMD24 per sector, with CMD13 per sector");

    reset_card();
    card.external = true;
    dev.ocr = 0;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_OK);
    check_sectors(data, SECTOR_BYTES, false);
    puts("PASS PSRAM fallback copies each sector and keeps byte addressing");

    reset_card();
    card.aligned = false;
    dev.ocr = SD_OCR_SDHC_CAP;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_OK);
    check_sectors(data, 1, false);
    puts("PASS unaligned request retains single-sector DMA buffer");

    reset_card();
    card.fail_write = 2;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_ERR_TIMEOUT);
    assert(card.writes == 2 && card.status_reads == 2);
    puts("PASS first write error ends the split without replaying or sending sector 3");

    reset_card();
    card.fail_status = 2;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_ERR_TIMEOUT);
    assert(card.writes == 2 && card.status_reads == 2);
    reset_card();
    card.status = SD_SPI_R2_CARD_LOCKED;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_ERR_INVALID_STATE && card.writes == 1);
    puts("PASS failed CMD13 and locked card remain hard errors");

    reset_card();
    assert(sdmmc_write_sectors(&dev, data, 8, 3) == ESP_ERR_INVALID_SIZE);
    assert(sdmmc_write_sectors(&dev, data, SIZE_MAX, 3) == ESP_ERR_INVALID_SIZE);
    assert(sdmmc_write_sectors(&dev, NULL, 0, 0) == ESP_OK);
    assert(card.writes == 0 && card.alignment_bytes == 0);
    puts("PASS out-of-range and empty requests issue no command");

    reset_card();
    card.aligned = false;
    card.no_mem = true;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_ERR_NO_MEM);
    assert(card.allocations == 1 && card.writes == 0);
    puts("PASS DMA allocation failure issues no command");

    reset_card();
    assert(sdmmc_write_sectors(&dev, data, 9, 1) == ESP_OK);
    assert(card.writes == 1 && card.cmds[0].opcode == 24 && card.allocations == 0);
    reset_card();
    dev.spi = false;
    assert(sdmmc_write_sectors(&dev, data, 7, 3) == ESP_OK);
    assert(card.writes == 1 && card.cmds[0].opcode == 25 && card.cmds[0].datalen == sizeof(data));
    puts("PASS SPI single-sector and native SDMMC multi-sector paths are preserved");
    return 0;
}
