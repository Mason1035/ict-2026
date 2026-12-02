/* The fixture supplies the wire responses and a virtual clock. driver.inc is
 * extracted at build time from the actual SDSPI source including its polling. */
#include <assert.h>
#include <stdlib.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1U << (n))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define WORD_ALIGNED_ATTR __attribute__((aligned(4)))
#define portENTER_CRITICAL(x) ((void)(x))
#define portEXIT_CRITICAL(x) ((void)(x))
#define TAG "test"
#define ESP_LOGD(...) ((void)0)
static void test_log(const char *tag, const char *format, ...) { (void)tag; (void)format; }
#define ESP_LOGW(...) test_log(__VA_ARGS__)
#define ESP_LOGE(...) ((void)0)
#define ESP_LOGV(...) ((void)0)
#define ESP_LOG_BUFFER_HEX(...) ((void)0)
typedef int esp_err_t;
enum { ESP_OK=0, ESP_ERR_TIMEOUT=0x107, ESP_ERR_INVALID_CRC=0x109,
       ESP_ERR_INVALID_RESPONSE=0x108, ESP_ERR_NOT_SUPPORTED=0x106, ESP_ERR_INVALID_ARG=0x102,
       ESP_ERR_INVALID_SIZE=0x104, ESP_ERR_INVALID_STATE=0x103, ESP_ERR_NOT_FOUND=0x105 };
enum { SD_SPI_R1_NO_RESPONSE=128, SD_SPI_R1_PARAM_ERR=64, SD_SPI_R1_ADDR_ERR=32,
       SD_SPI_R1_ERASE_SEQ_ERR=16, SD_SPI_R1_CMD_CRC_ERR=8, SD_SPI_R1_ILLEGAL_CMD=4,
       SD_SPI_R1_ERASE_RST=2, SD_SPI_R1_IDLE_STATE=1 };
enum { SD_IO_RW_EXTENDED=53, MMC_STOP_TRANSMISSION=12, SDSPI_MOSI_IDLE_VAL=255,
       SDSPI_POLL_FAST_SPIN_US=2000, SDSPI_RESPONSE_MAX_DELAY=8,
       SPI_TRANS_USE_RXDATA=1, SPI_TRANS_USE_TXDATA=2 };
#include "wire.inc"
typedef struct { int spi_handle; bool data_crc_enabled; } slot_info_t;
typedef struct { unsigned flags, length; const void *tx_buffer; void *rx_buffer; uint8_t tx_data[4]; uint8_t rx_data[4]; } spi_transaction_t;
static const bool use_polling=true, no_use_polling=true;
static struct { unsigned cmd12_ok, cmd12_err; } s_diag;
static int s_diag_lock;
static int64_t now;
static int payload_blocks, stop_count, fail_block, stop_r1, read_r1;
static bool stuck_busy, bad_crc, fail_transport;
static const char *last_stage;
static int64_t esp_timer_get_time(void) { return now; }
static void vTaskDelay(int ticks) { now += 10000*ticks; }
static uint8_t sdspi_msg_crc7(sdspi_hw_cmd_t *cmd) { (void)cmd; return 0; }
static uint16_t sdspi_crc16(const void *data, size_t n) { (void)data; (void)n; return bad_crc ? 1 : 0; }
static esp_err_t get_block_buf(slot_info_t *slot, uint8_t **out) {
    static uint8_t buffer[516]; (void)slot; *out=buffer; return ESP_OK;
}
static void record_read_fail(int cmd, uint32_t arg, uint32_t blocks, uint32_t idx, const char *stage,
                             uint8_t r1, const uint8_t *rx, size_t n, int64_t start, esp_err_t rc) {
    (void)cmd; (void)arg; (void)blocks; (void)idx; (void)r1; (void)rx; (void)n; (void)start; (void)rc;
    last_stage=stage;
}
static esp_err_t spi_device_polling_transmit(int spi, spi_transaction_t *t) {
    (void)spi;
    now += 100;
    if (t->flags & SPI_TRANS_USE_RXDATA) {
        assert((t->flags & SPI_TRANS_USE_TXDATA) != 0);
        assert(t->tx_buffer == NULL);
        assert(t->length == 8);
        assert(t->tx_data[0] == SDSPI_MOSI_IDLE_VAL);
        t->rx_data[0] = stuck_busy ? 0 : 255;
    } else if (t->length == 64) {
        uint8_t *rx=t->rx_buffer;
        memset(rx,255,8);
        if (payload_blocks != fail_block) rx[7]=TOKEN_BLOCK_START;
    } else {
        sdspi_hw_cmd_t *cmd=t->rx_buffer;
        const int opcode=cmd->cmd_index;
        if (fail_transport && opcode!=12) return ESP_ERR_INVALID_STATE;
        memset(cmd,255,t->length/8);
        if (opcode==12) ++stop_count;
        cmd->r1= opcode==12 ? stop_r1 : read_r1;
    }
    return ESP_OK;
}
static esp_err_t spi_device_transmit(int spi, spi_transaction_t *t) {
    if (t->flags & SPI_TRANS_USE_RXDATA) return spi_device_polling_transmit(spi,t);
    now += 100;
    uint8_t *rx=t->rx_buffer;
    memset(rx,0,t->length/8);
    if (t->length/8 > 514) memset(rx+514,255,t->length/8-514);
    ++payload_blocks;
    return ESP_OK;
}
#include "driver.inc"

static void check(const char *name, int opcode, int fail_at, int ack, int stop_ack,
                  bool busy, bool crc, bool transport, esp_err_t expect, int stops,
                  const char *stage) {
    sdspi_hw_cmd_t cmd;
    make_hw_cmd(opcode,142792,1000,&cmd);
    slot_info_t slot={.data_crc_enabled=crc};
    uint8_t payload[4096]={0};
    payload_blocks=stop_count=now=0;
    s_diag.cmd12_ok=s_diag.cmd12_err=0;
    read_r1=ack; stop_r1=stop_ack; fail_block=fail_at;
    stuck_busy=busy; bad_crc=crc; fail_transport=transport; last_stage=NULL;
    int rc=start_command_read_blocks(&slot,&cmd,payload,opcode==17 ? 512 : sizeof(payload),opcode==18);
    if (rc!=expect || stop_count!=stops) {
        fprintf(stderr,"FAIL %s: rc=%x expected=%x CMD12=%d expected=%d\n",name,rc,expect,stop_count,stops);
        exit(1);
    }
    assert(s_diag.cmd12_ok+s_diag.cmd12_err==(unsigned)stops);
    if (stops) assert(s_diag.cmd12_err == (unsigned)(busy || stop_ack!=0));
    assert(now < 2030000); /* 1 s read budget + 1 s stop budget + simulated tick rounding */
    if (stage) assert(last_stage && !strcmp(last_stage,stage));
    if (rc==ESP_OK) assert(payload_blocks==(opcode==17 ? 1 : 8));
    printf("PASS %s\n",name);
}
int main(void) {
    check("R04 first token timeout",18,0,0,0,false,false,false,ESP_ERR_TIMEOUT,1,"TOKEN_TIMEOUT");
    check("timeout in later block",18,3,0,0,false,false,false,ESP_ERR_TIMEOUT,1,"TOKEN_TIMEOUT");
    check("missing stop response",18,0,0,255,false,false,false,ESP_ERR_TIMEOUT,1,"TOKEN_TIMEOUT");
    check("stop busy timeout",18,0,0,0,true,false,false,ESP_ERR_TIMEOUT,1,"TOKEN_TIMEOUT");
    check("stop rejection keeps primary CRC",18,-1,0,4,false,true,false,ESP_ERR_INVALID_CRC,1,"DATA_CRC");
    check("command rejected",18,0,4,0,false,false,false,ESP_ERR_NOT_SUPPORTED,0,"R1_ERR");
    check("command unanswered",18,0,255,0,false,false,false,ESP_ERR_TIMEOUT,0,"R1_MISSING");
    check("command transport failure",18,0,0,0,false,false,true,ESP_ERR_INVALID_STATE,0,"CMD_SPI_TX");
    check("single sector timeout",17,0,0,0,false,false,false,ESP_ERR_TIMEOUT,0,"TOKEN_TIMEOUT");
    check("SDIO timeout",53,0,0,0,false,false,false,ESP_ERR_TIMEOUT,0,"TOKEN_TIMEOUT");
    check("normal single sector",17,-1,0,0,false,false,false,ESP_OK,0,NULL);
    check("normal multi sector",18,-1,0,0,false,false,false,ESP_OK,1,NULL);
    check("completed data but rejected stop",18,-1,0,4,false,false,false,ESP_ERR_NOT_SUPPORTED,1,NULL);
    return 0;
}
