#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int esp_err_t;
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
    CCCR_CTL_RES = 1 << 3,
    SD_IO_CCCR_CTL = 0x06,
    SD_ARG_CMD52_WRITE = 1u << 31,
    SD_SPI_R1_IDLE_STATE = 1u << 0,
    SD_SPI_R1_ERASE_RST = 1u << 1,
    SD_SPI_R1_ILLEGAL_CMD = 1u << 2,
    SD_SPI_R1_CMD_CRC_ERR = 1u << 3,
    SD_SPI_R1_NO_RESPONSE = 1u << 7,
    SD_SPI_R2_CARD_LOCKED = 1u << 8,
};

#define TAG "io_reset_test"
#define ESP_LOGD(...) ((void)0)
#define ESP_LOGW(...) ((void)0)
#define ESP_LOGE(...) ((void)0)

typedef struct {
    bool spi;
} sdmmc_card_t;

static esp_err_t next_cmd52_rc = ESP_OK;
static esp_err_t next_cmd13_rc = ESP_OK;
static uint32_t next_cmd13_stat = 0;
static bool host_is_spi(const sdmmc_card_t *card) { return card->spi; }
static esp_err_t sdmmc_io_rw_direct(sdmmc_card_t *card, int func, uint32_t reg, uint32_t arg, uint8_t *byte)
{
    (void)card;
    assert(func == 0 && reg == SD_IO_CCCR_CTL && arg == SD_ARG_CMD52_WRITE);
    assert(byte && *byte == CCCR_CTL_RES);
    return next_cmd52_rc;
}
static esp_err_t sdmmc_send_cmd_send_status(sdmmc_card_t *card, uint32_t *out_status)
{
    (void)card;
    if (out_status) {
        *out_status = next_cmd13_stat;
    }
    return next_cmd13_rc;
}

#include "io_align.inc"

static void check_io_reset(const char *name, bool spi, esp_err_t cmd52_rc, esp_err_t expect_rc)
{
    sdmmc_card_t card = {.spi = spi};
    next_cmd52_rc = cmd52_rc;
    esp_err_t rc = sdmmc_io_reset(&card);
    assert(rc == expect_rc);
    printf("PASS %s\n", name);
}

static void check_get_status(const char *name, bool spi, esp_err_t cmd13_rc, uint32_t stat, esp_err_t expect_rc)
{
    sdmmc_card_t card = {.spi = spi};
    next_cmd13_rc = cmd13_rc;
    next_cmd13_stat = stat;
    esp_err_t rc = sdmmc_get_status(&card);
    assert(rc == expect_rc);
    printf("PASS %s\n", name);
}

int main(void)
{
    check_io_reset("SPI IO reset OK", true, ESP_OK, ESP_OK);
    check_io_reset("SPI IO reset tolerates timeout", true, ESP_ERR_TIMEOUT, ESP_OK);
    check_io_reset("SPI IO reset tolerates illegal cmd", true, ESP_ERR_NOT_SUPPORTED, ESP_OK);
    check_io_reset("SPI IO reset tolerates CRC", true, ESP_ERR_INVALID_CRC, ESP_OK);
    check_io_reset("SPI IO reset tolerates hot-reset INVALID_RESPONSE", true, ESP_ERR_INVALID_RESPONSE, ESP_OK);
    check_io_reset("SPI IO reset tolerates hot-reset INVALID_ARG", true, ESP_ERR_INVALID_ARG, ESP_OK);
    check_io_reset("SPI IO reset tolerates hot-reset INVALID_SIZE", true, ESP_ERR_INVALID_SIZE, ESP_OK);
    check_io_reset("SPI IO reset tolerates hot-reset INVALID_STATE", true, ESP_ERR_INVALID_STATE, ESP_OK);
    check_io_reset("SPI IO reset keeps NOT_FOUND", true, ESP_ERR_NOT_FOUND, ESP_ERR_NOT_FOUND);
    check_io_reset("SPI IO reset keeps NO_MEM", true, ESP_ERR_NO_MEM, ESP_ERR_NO_MEM);
    check_io_reset("native IO reset rejects NOT_SUPPORTED", false, ESP_ERR_NOT_SUPPORTED, ESP_ERR_NOT_SUPPORTED);
    check_io_reset("native IO reset rejects INVALID_RESPONSE", false, ESP_ERR_INVALID_RESPONSE, ESP_ERR_INVALID_RESPONSE);

    __attribute__((aligned(4))) uint8_t aligned_buf[8] = {0};
    assert(sdspi_host_check_buffer_alignment(0, NULL, 512) == false);
    assert(sdspi_host_check_buffer_alignment(0, aligned_buf, 0) == false);
    assert(sdspi_host_check_buffer_alignment(0, aligned_buf + 1, 4) == false);
    assert(sdspi_host_check_buffer_alignment(0, aligned_buf, 3) == false);
    assert(sdspi_host_check_buffer_alignment(0, aligned_buf, 8) == true);
    printf("PASS sdspi_host_check_buffer_alignment strict bool contract\n");

    check_get_status("SPI get_status OK", true, ESP_OK, 0x0000, ESP_OK);
    check_get_status("SPI get_status rejects idle reset", true, ESP_OK, SD_SPI_R1_IDLE_STATE, ESP_ERR_INVALID_STATE);
    check_get_status("SPI get_status rejects no-response bit", true, ESP_OK, SD_SPI_R1_NO_RESPONSE, ESP_ERR_TIMEOUT);
    check_get_status("SPI get_status rejects card locked", true, ESP_OK, SD_SPI_R2_CARD_LOCKED, ESP_ERR_INVALID_STATE);
    check_get_status("SPI get_status rejects CRC err", true, ESP_OK, SD_SPI_R1_CMD_CRC_ERR, ESP_ERR_INVALID_RESPONSE);
    check_get_status("SPI get_status rejects illegal cmd", true, ESP_OK, SD_SPI_R1_ILLEGAL_CMD, ESP_ERR_INVALID_RESPONSE);
    check_get_status("SPI get_status rejects erase rst", true, ESP_OK, SD_SPI_R1_ERASE_RST, ESP_ERR_INVALID_RESPONSE);
    check_get_status("SPI get_status rejects R2 upper err", true, ESP_OK, 0x0200, ESP_ERR_INVALID_RESPONSE);
    check_get_status("SPI get_status propagates transport err", true, ESP_ERR_TIMEOUT, 0, ESP_ERR_TIMEOUT);
    check_get_status("native get_status skips SPI R2 mask", false, ESP_OK, 0x0208, ESP_OK);
    return 0;
}
