#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int esp_err_t;
typedef int spi_device_handle_t;
enum {
    ESP_OK = 0,
    ESP_FAIL = -1,
    ESP_ERR_NO_MEM = 0x101,
    ESP_ERR_INVALID_ARG = 0x102,
    ESP_ERR_INVALID_STATE = 0x103,
    ESP_ERR_INVALID_SIZE = 0x104,
    ESP_ERR_NOT_FOUND = 0x105,
    ESP_ERR_NOT_SUPPORTED = 0x106,
    ESP_ERR_TIMEOUT = 0x107,
    ESP_ERR_INVALID_RESPONSE = 0x108,
    ESP_ERR_INVALID_CRC = 0x109,
};
enum {
    SPI_TRANS_USE_TXDATA = 1,
    SPI_TRANS_USE_RXDATA = 2,
    SDSPI_MAX_DATA_LEN = 512,
    SDSPI_RESPONSE_MAX_DELAY = 8,
    SDSPI_MOSI_IDLE_VAL = 0xff,
    SDSPI_POLL_FAST_SPIN_US = 2000,
    MMC_WRITE_BLOCK_SINGLE = 24,
    MMC_WRITE_BLOCK_MULTIPLE = 25,
    SD_IO_RW_EXTENDED = 53,
    SD_SPI_R1_NO_RESPONSE = 1 << 7,
    SD_SPI_R1_PARAM_ERR = 1 << 6,
    SD_SPI_R1_ADDR_ERR = 1 << 5,
    SD_SPI_R1_ERASE_SEQ_ERR = 1 << 4,
    SD_SPI_R1_CMD_CRC_ERR = 1 << 3,
    SD_SPI_R1_ILLEGAL_CMD = 1 << 2,
    SD_SPI_R1_ERASE_RST = 1 << 1,
    SD_SPI_R1_IDLE_STATE = 1 << 0,
    SD_SPI_DATA_ACCEPTED = 2,
    SD_SPI_DATA_CRC_ERROR = 5,
    SD_SPI_DATA_WR_ERROR = 6,
};
#define BIT(n) (1U << (n))
#define SD_SPI_DATA_RSP_VALID(x) (((x) & 0x11) == 0x01)
#define SD_SPI_DATA_RSP(x)       (((x) >> 1) & 0x07)
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define WORD_ALIGNED_ATTR __attribute__((aligned(4)))
#define portENTER_CRITICAL(x) ((void)(x))
#define portEXIT_CRITICAL(x) ((void)(x))
#define TAG "sim"
#define ESP_LOGD(...) ((void)0)
#define ESP_LOGW(...) ((void)0)
#define ESP_LOGE(...) ((void)0)
#define ESP_LOGV(...) ((void)0)

typedef struct {
    uint32_t flags;
    size_t length;
    const void *tx_buffer;
    void *rx_buffer;
    uint8_t tx_data[4];
    uint8_t rx_data[4];
} spi_transaction_t;

#include "wire.inc"

typedef struct {
    spi_device_handle_t spi_handle;
    uint8_t data_crc_enabled;
} slot_info_t;

typedef struct {
    uint32_t write_busy_zeros_last, write_busy_last_us, write_busy_max_us;
    uint32_t last_write_arg;
    uint8_t last_write_cmd, last_write_r1, last_write_data_rsp;
    uint8_t last_write_first_rx, last_write_last_rx;
    char last_fail_stage[24];
    esp_err_t last_fail_rc;
} sdspi_diag_stats_t;

static sdspi_diag_stats_t s_diag;
static int s_diag_lock;
static const bool use_polling = true;
static const bool no_use_polling = true;
static uint8_t sim_rx[256];
static size_t sim_len, sim_pos;
static int64_t sim_clock_us;
static unsigned bounce_count, crc_calls, tx_data_calls;
static unsigned start_token_count, stop_token_count;
static uint8_t last_start_token, last_stop_tokens[2];
static bool fail_alloc;
__attribute__((aligned(4))) static uint8_t dma_bounce_buf[516];

static int64_t esp_timer_get_time(void) { sim_clock_us += 10; return sim_clock_us; }
static void vTaskDelay(int ticks) { (void)ticks; sim_clock_us += 10000; }
static bool card_write_protected(slot_info_t *slot) { (void)slot; return false; }
static bool esp_ptr_in_dram(const void *p) { (void)p; return true; }
static esp_err_t get_block_buf(slot_info_t *slot, uint8_t **out)
{
    (void)slot;
    ++bounce_count;
    if (fail_alloc) {
        *out = NULL;
        return ESP_ERR_NO_MEM;
    }
    *out = dma_bounce_buf;
    return ESP_OK;
}
static uint16_t sdspi_crc16(const uint8_t *data, size_t len)
{
    (void)data;
    (void)len;
    ++crc_calls;
    return 0x1234;
}
static uint8_t sdspi_msg_crc7(sdspi_hw_cmd_t *cmd) { (void)cmd; return 0x01; }
static void record_read_fail(int cmd, uint32_t arg, uint32_t blocks, uint32_t blk_idx,
                             const char *stage, uint8_t r1, const uint8_t *rx, size_t rx_len,
                             int64_t read_start_us, esp_err_t rc)
{
    (void)cmd; (void)arg; (void)blocks; (void)blk_idx; (void)r1; (void)rx; (void)rx_len; (void)read_start_us;
    snprintf(s_diag.last_fail_stage, sizeof(s_diag.last_fail_stage), "%s", stage);
    s_diag.last_fail_rc = rc;
}

static esp_err_t spi_device_polling_transmit(spi_device_handle_t h, spi_transaction_t *t)
{
    (void)h;
    size_t n = t->length / 8;
    if (n == 1 && !(t->flags & SPI_TRANS_USE_RXDATA)) {
        assert((t->flags & SPI_TRANS_USE_TXDATA) != 0);
        assert(t->tx_buffer == NULL);
        assert(crc_calls > start_token_count);
        last_start_token = t->tx_data[0];
        ++start_token_count;
    } else if (n == 2 && !(t->flags & SPI_TRANS_USE_RXDATA)) {
        assert((t->flags & SPI_TRANS_USE_TXDATA) != 0);
        assert(t->tx_buffer == NULL);
        last_stop_tokens[0] = t->tx_data[0];
        last_stop_tokens[1] = t->tx_data[1];
        ++stop_token_count;
    }
    if (t->flags & SPI_TRANS_USE_RXDATA) {
        assert((t->flags & SPI_TRANS_USE_TXDATA) != 0);
        assert(t->tx_buffer == NULL);
        if (n == 1) {
            /* poll_busy_detail or t_rsp_poll sends a single 0xff clock */
            assert(t->tx_data[0] == 0xff);
        } else {
            /* t_crc_rsp uses 3 bytes (2 CRC bytes + 1 RX byte) matching upstream wire framing */
            assert(n == 3);
            assert(t->tx_data[2] == 0xff);
        }
    }
    uint8_t *dst = (t->flags & SPI_TRANS_USE_RXDATA) ? t->rx_data : (uint8_t *)t->rx_buffer;
    if (!dst) return ESP_OK;
    for (size_t i = 0; i < n; ++i) {
        dst[i] = (sim_pos < sim_len) ? sim_rx[sim_pos++] : 0xff;
    }
    return ESP_OK;
}
static esp_err_t spi_device_transmit(spi_device_handle_t h, spi_transaction_t *t)
{
    if (t->tx_buffer != NULL && !(t->flags & SPI_TRANS_USE_RXDATA)) {
        assert(crc_calls > tx_data_calls);
        assert(((uintptr_t)t->tx_buffer & 3U) == 0);
        if ((t->length / 8) == SDSPI_MAX_DATA_LEN) {
            assert(((t->length / 8) & 3U) == 0);
        }
        ++tx_data_calls;
    }
    return spi_device_polling_transmit(h, t);
}

#include "write_rsp.inc"

static void run_write_case_len(const char *name, const uint8_t *post_crc_rx, size_t post_crc_len,
                               uint32_t tx_length, bool multi_block, bool stop_trans,
                               size_t unaligned_offset, bool simulate_oom,
                               esp_err_t expected_rc, const char *expected_stage)
{
    memset(&s_diag, 0, sizeof(s_diag));
    memset(sim_rx, 0xff, sizeof(sim_rx));
    memset(dma_bounce_buf, 0x11, sizeof(dma_bounce_buf));
    sim_pos = 0;
    sim_clock_us = 0;
    bounce_count = crc_calls = tx_data_calls = start_token_count = stop_token_count = 0;
    last_start_token = 0;
    memset(last_stop_tokens, 0, sizeof(last_stop_tokens));
    fail_alloc = simulate_oom;

    size_t k = 0;
    for (int i = 0; i < 7; ++i) sim_rx[k++] = 0xff;
    sim_rx[k++] = 0x00; // R1 = OK
    for (int i = 0; i < 8; ++i) sim_rx[k++] = 0xff;
    sim_rx[k++] = 0xff;
    sim_rx[k++] = 0xff;
    for (size_t i = 0; i < post_crc_len; ++i) sim_rx[k++] = post_crc_rx[i];
    sim_len = k;

    slot_info_t slot = {.spi_handle = 1, .data_crc_enabled = 1};
    WORD_ALIGNED_ATTR sdspi_hw_cmd_t cmd;
    make_hw_cmd(multi_block ? MMC_WRITE_BLOCK_MULTIPLE : MMC_WRITE_BLOCK_SINGLE, 42, 5000, &cmd);
    WORD_ALIGNED_ATTR uint8_t raw_payload[516];
    memset(raw_payload, 0x5a, sizeof(raw_payload));
    const uint8_t *payload = raw_payload + unaligned_offset;
    esp_err_t rc = start_command_write_blocks(&slot, &cmd, payload, tx_length, multi_block, stop_trans);
    assert(rc == expected_rc);
    if (expected_stage) {
        assert(strcmp(s_diag.last_fail_stage, expected_stage) == 0);
    }
    printf("PASS %s\n", name);
}

static void run_write_case_ex(const char *name, const uint8_t *post_crc_rx, size_t post_crc_len,
                              bool multi_block, bool stop_trans, size_t unaligned_offset,
                              esp_err_t expected_rc, const char *expected_stage)
{
    run_write_case_len(name, post_crc_rx, post_crc_len, 512, multi_block, stop_trans,
                       unaligned_offset, false, expected_rc, expected_stage);
}

static void run_write_case(const char *name, const uint8_t *post_crc_rx, size_t post_crc_len,
                           esp_err_t expected_rc, const char *expected_stage)
{
    run_write_case_ex(name, post_crc_rx, post_crc_len, false, false, 0, expected_rc, expected_stage);
}

int main(void)
{
    run_write_case("immediate 0xE5 data response accepted",
                   (uint8_t[]){0xe5, 0x00, 0x00, 0xff, 0xff}, 5, ESP_OK, NULL);
    run_write_case("delayed 0xE5 after 1 0xFF byte accepted",
                   (uint8_t[]){0xff, 0xe5, 0x00, 0xff, 0xff}, 5, ESP_OK, NULL);
    run_write_case("delayed 0xE5 after 4 0xFF bytes accepted",
                   (uint8_t[]){0xff, 0xff, 0xff, 0xff, 0xe5, 0xff, 0xff}, 7, ESP_OK, NULL);
    run_write_case("delayed 0xE5 at 8th extra byte accepted",
                   (uint8_t[]){0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xe5, 0xff, 0xff}, 11, ESP_OK, NULL);
    run_write_case("missing data response after 9 0xFF bytes fails cleanly",
                   (uint8_t[]){0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff}, 9,
                   ESP_ERR_INVALID_RESPONSE, "WR_DATA_RSP_BAD");
    run_write_case("delayed CRC error token 0xEB rejected",
                   (uint8_t[]){0xff, 0xff, 0xeb}, 3, ESP_ERR_INVALID_CRC, "WR_DATA_CRC");
    run_write_case("delayed write error token 0xED rejected",
                   (uint8_t[]){0xff, 0xed}, 2, ESP_FAIL, "WR_DATA_ERR");

    run_write_case("mid-window busy dip keeps polling until trailing idle pair",
                   (uint8_t[]){0xe5, 0x00, 0xff, 0x00, 0x00, 0xff, 0xff}, 7,
                   ESP_OK, NULL);
    assert(s_diag.write_busy_zeros_last == 3);

    run_write_case_ex("unaligned payload bounces through aligned DMA block_buf",
                      (uint8_t[]){0xe5, 0x00, 0xff, 0xff}, 4, false, false, 1, ESP_OK, NULL);
    assert(bounce_count == 1 && start_token_count == 1 && last_start_token == TOKEN_BLOCK_START);

    run_write_case_len("OOM during bounce alloc aborts BEFORE start_token",
                       (uint8_t[]){0xe5, 0x00, 0xff, 0xff}, 4, 512, false, false, 1, true,
                       ESP_ERR_NO_MEM, NULL);
    assert(bounce_count == 1 && start_token_count == 0 && tx_data_calls == 0);

    run_write_case_len("non-4B byte write pads DMA bounce tail to 4B boundary",
                       (uint8_t[]){0xe5, 0x00, 0xff, 0xff}, 4, 510, false, false, 1, false,
                       ESP_OK, NULL);
    assert(bounce_count == 1 && dma_bounce_buf[509] == 0x5a &&
           dma_bounce_buf[510] == 0xff && dma_bounce_buf[511] == 0xff);

    run_write_case_ex("multi-block write stop token uses SPI_TRANS_USE_TXDATA",
                      (uint8_t[]){0xe5, 0x00, 0xff, 0xff, 0x00, 0xff, 0xff}, 7,
                      true, true, 0, ESP_OK, NULL);
    assert(start_token_count == 1 && last_start_token == TOKEN_BLOCK_START_WRITE_MULTI);
    assert(stop_token_count == 1 && last_stop_tokens[0] == TOKEN_BLOCK_STOP_WRITE_MULTI &&
           last_stop_tokens[1] == SDSPI_MOSI_IDLE_VAL);
    return 0;
}
