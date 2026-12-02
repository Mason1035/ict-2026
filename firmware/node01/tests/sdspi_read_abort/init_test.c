#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef int esp_err_t;
enum {
    MMC_GO_IDLE_STATE = 0, SCF_CMD_BC = 16, SCF_RSP_R0 = 0, SCF_RSP_R1 = 1,
    SD_SPI_R1_IDLE_STATE = 1, ESP_OK = 0, ESP_ERR_TIMEOUT = 0x107,
    ESP_ERR_INVALID_RESPONSE = 0x108, ESP_ERR_INVALID_CRC = 0x109,
    SDMMC_GO_IDLE_DELAY_MS = 20, portTICK_PERIOD_MS = 10,
};
#define ESP_LOGW(...) ((void)0)
typedef struct { bool spi; } sdmmc_card_t;
typedef struct { unsigned opcode, flags; uint32_t response[4]; } sdmmc_command_t;
typedef struct { int error; uint8_t r1; } reply_t;
static const reply_t *script;
static unsigned sent, limit, delay_ticks;
static bool host_is_spi(const sdmmc_card_t *card) { return card->spi; }
static void vTaskDelay(unsigned ticks) { delay_ticks += ticks; }
static int sdmmc_send_cmd(sdmmc_card_t *card, sdmmc_command_t *cmd)
{
    assert(sent < limit && cmd->opcode == MMC_GO_IDLE_STATE);
    assert(cmd->flags == (SCF_CMD_BC | ((card->spi && sent) ? SCF_RSP_R1 : SCF_RSP_R0)));
    reply_t reply = script[sent++];
    if (reply.error == ESP_OK) cmd->response[0] = reply.r1;
    return reply.error;
}
#include "init.inc"

static void check(const char *name, bool spi, const reply_t *replies,
                  unsigned count, int expected, unsigned expected_ticks)
{
    sdmmc_card_t card = {.spi = spi};
    script = replies;
    limit = count;
    sent = delay_ticks = 0;
    assert(sdmmc_send_cmd_go_idle_state(&card) == expected);
    assert(sent == limit && delay_ticks == expected_ticks);
    printf("PASS %s\n", name);
}
int main(void)
{
    const reply_t normal = {ESP_OK, 1}, busy = {ESP_OK, 0};
    const reply_t timeout = {ESP_ERR_TIMEOUT, 0xff}, crc = {ESP_ERR_INVALID_CRC, 8};
    check("SPI confirmed idle", true, (reply_t[]){timeout, normal}, 2, ESP_OK, 4);
    check("SPI false ready then idle", true, (reply_t[]){busy, busy, normal}, 3, ESP_OK, 6);
    check("SPI drain then two CMD0s to idle", true, (reply_t[]){busy, timeout, busy, normal}, 4, ESP_OK, 8);
    check("SPI stuck low", true, (reply_t[]){busy, busy, busy, busy}, 4, ESP_ERR_INVALID_RESPONSE, 6);
    check("SPI timeout then idle", true, (reply_t[]){busy, timeout, normal}, 3, ESP_OK, 6);
    check("SPI absent", true, (reply_t[]){busy, timeout, timeout, timeout}, 4, ESP_ERR_TIMEOUT, 6);
    check("SPI CRC error", true, (reply_t[]){busy, crc}, 2, ESP_ERR_INVALID_CRC, 2);
    check("native success", false, &busy, 1, ESP_OK, 2);
    check("native timeout", false, &timeout, 1, ESP_ERR_TIMEOUT, 0);
    return 0;
}
