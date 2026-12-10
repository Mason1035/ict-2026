#include "node/tft_st7735.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "driver/gpio.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "node/board.hpp"

namespace node::drivers {
namespace {

const char* const kTag = "node_tft";
constexpr std::uint16_t kWidth = board::tft::width;
constexpr std::uint16_t kHeight = board::tft::height;
constexpr std::uint16_t kMaxBandHeight = 28;
constexpr std::size_t kBandBufBytes = static_cast<std::size_t>(kWidth) * kMaxBandHeight * sizeof(std::uint16_t);

constexpr std::uint16_t rgb565_be(std::uint8_t r, std::uint8_t g, std::uint8_t b) noexcept {
    const std::uint16_t c = static_cast<std::uint16_t>(
        ((r & 0xF8U) << 8) | ((g & 0xFCU) << 3) | (b >> 3));
    return static_cast<std::uint16_t>((c >> 8) | (c << 8));
}

constexpr std::uint16_t kColBg = rgb565_be(11, 16, 24);        // #0B1018
constexpr std::uint16_t kColDivider = rgb565_be(34, 48, 66);
constexpr std::uint16_t kColText = rgb565_be(240, 245, 250);
constexpr std::uint16_t kColMuted = rgb565_be(138, 155, 175);
constexpr std::uint16_t kColGreen = rgb565_be(22, 163, 74);
constexpr std::uint16_t kColGreenFg = rgb565_be(74, 222, 128);
constexpr std::uint16_t kColAmber = rgb565_be(245, 158, 11);
constexpr std::uint16_t kColRed = rgb565_be(220, 38, 38);
constexpr std::uint16_t kColRedFg = rgb565_be(248, 113, 113);
constexpr std::uint16_t kColBlue = rgb565_be(37, 99, 235);
constexpr std::uint16_t kColDarkRed = rgb565_be(127, 29, 29);
constexpr std::uint16_t kColBlack = rgb565_be(10, 12, 16);
constexpr std::uint16_t kColWhite = rgb565_be(255, 255, 255);

// 5x7 ASCII font for printable characters 0x20 (' ') through 0x5F ('_').
// Lowercase 'a'..'z' are folded to uppercase so the table stays compact.
constexpr std::uint8_t kFont5x7[][5] = {
    {0x00, 0x00, 0x00, 0x00, 0x00}, // ' ' (0x20)
    {0x00, 0x00, 0x5F, 0x00, 0x00}, // '!'
    {0x00, 0x07, 0x00, 0x07, 0x00}, // '"'
    {0x14, 0x7F, 0x14, 0x7F, 0x14}, // '#'
    {0x24, 0x2A, 0x7F, 0x2A, 0x12}, // '$'
    {0x23, 0x13, 0x08, 0x64, 0x62}, // '%'
    {0x36, 0x49, 0x55, 0x22, 0x50}, // '&'
    {0x00, 0x05, 0x03, 0x00, 0x00}, // '''
    {0x00, 0x1C, 0x22, 0x41, 0x00}, // '('
    {0x00, 0x41, 0x22, 0x1C, 0x00}, // ')'
    {0x14, 0x08, 0x3E, 0x08, 0x14}, // '*'
    {0x08, 0x08, 0x3E, 0x08, 0x08}, // '+'
    {0x00, 0x50, 0x30, 0x00, 0x00}, // ','
    {0x08, 0x08, 0x08, 0x08, 0x08}, // '-'
    {0x00, 0x60, 0x60, 0x00, 0x00}, // '.'
    {0x20, 0x10, 0x08, 0x04, 0x02}, // '/'
    {0x3E, 0x51, 0x49, 0x45, 0x3E}, // '0' (0x30)
    {0x00, 0x42, 0x7F, 0x40, 0x00}, // '1'
    {0x42, 0x61, 0x51, 0x49, 0x46}, // '2'
    {0x21, 0x41, 0x45, 0x4B, 0x31}, // '3'
    {0x18, 0x14, 0x12, 0x7F, 0x10}, // '4'
    {0x27, 0x45, 0x45, 0x45, 0x39}, // '5'
    {0x3C, 0x4A, 0x49, 0x49, 0x30}, // '6'
    {0x01, 0x71, 0x09, 0x05, 0x03}, // '7'
    {0x36, 0x49, 0x49, 0x49, 0x36}, // '8'
    {0x06, 0x49, 0x49, 0x29, 0x1E}, // '9'
    {0x00, 0x36, 0x36, 0x00, 0x00}, // ':' (0x3A)
    {0x00, 0x56, 0x36, 0x00, 0x00}, // ';'
    {0x08, 0x14, 0x22, 0x41, 0x00}, // '<'
    {0x14, 0x14, 0x14, 0x14, 0x14}, // '='
    {0x00, 0x41, 0x22, 0x14, 0x08}, // '>'
    {0x02, 0x01, 0x51, 0x09, 0x06}, // '?'
    {0x32, 0x49, 0x79, 0x41, 0x3E}, // '@' (0x40)
    {0x7E, 0x11, 0x11, 0x11, 0x7E}, // 'A'
    {0x7F, 0x49, 0x49, 0x49, 0x36}, // 'B'
    {0x3E, 0x41, 0x41, 0x41, 0x22}, // 'C'
    {0x7F, 0x41, 0x41, 0x22, 0x1C}, // 'D'
    {0x7F, 0x49, 0x49, 0x49, 0x41}, // 'E'
    {0x7F, 0x09, 0x09, 0x09, 0x01}, // 'F'
    {0x3E, 0x41, 0x49, 0x49, 0x7A}, // 'G'
    {0x7F, 0x08, 0x08, 0x08, 0x7F}, // 'H'
    {0x00, 0x41, 0x7F, 0x41, 0x00}, // 'I'
    {0x20, 0x40, 0x41, 0x3F, 0x01}, // 'J'
    {0x7F, 0x08, 0x14, 0x22, 0x41}, // 'K'
    {0x7F, 0x40, 0x40, 0x40, 0x40}, // 'L'
    {0x7F, 0x02, 0x0C, 0x02, 0x7F}, // 'M'
    {0x7F, 0x04, 0x08, 0x10, 0x7F}, // 'N'
    {0x3E, 0x41, 0x41, 0x41, 0x3E}, // 'O'
    {0x7F, 0x09, 0x09, 0x09, 0x06}, // 'P'
    {0x3E, 0x41, 0x51, 0x21, 0x5E}, // 'Q'
    {0x7F, 0x09, 0x19, 0x29, 0x46}, // 'R'
    {0x46, 0x49, 0x49, 0x49, 0x31}, // 'S'
    {0x01, 0x01, 0x7F, 0x01, 0x01}, // 'T'
    {0x3F, 0x40, 0x40, 0x40, 0x3F}, // 'U'
    {0x1F, 0x20, 0x40, 0x20, 0x1F}, // 'V'
    {0x3F, 0x40, 0x38, 0x40, 0x3F}, // 'W'
    {0x63, 0x14, 0x08, 0x14, 0x63}, // 'X'
    {0x07, 0x08, 0x70, 0x08, 0x07}, // 'Y'
    {0x61, 0x51, 0x49, 0x45, 0x43}, // 'Z'
    {0x00, 0x7F, 0x41, 0x41, 0x00}, // '[' (0x5B)
    {0x02, 0x04, 0x08, 0x10, 0x20}, // '\'
    {0x00, 0x41, 0x41, 0x7F, 0x00}, // ']'
    {0x04, 0x02, 0x01, 0x02, 0x04}, // '^'
    {0x40, 0x40, 0x40, 0x40, 0x40}, // '_' (0x5F)
};

const std::uint8_t* glyph_for(char ch) noexcept {
    unsigned char uc = static_cast<unsigned char>(ch);
    if (uc >= 'a' && uc <= 'z') uc = static_cast<unsigned char>(uc - ('a' - 'A'));
    if (uc < 0x20 || uc > 0x5F) uc = '?';
    return kFont5x7[uc - 0x20];
}

const char* reason_label(std::uint8_t reason) noexcept {
    switch (reason) {
    case 1: return "TILT";
    case 2: return "SOIL_WET";
    case 3: return "MANUAL";
    case 4: return "SENSOR_FAULT";
    default: return "READY";
    }
}

long round_tenths(float v) noexcept {
    return std::lround(static_cast<double>(v) * 10.0);
}

long round_units(float v) noexcept {
    return std::lround(static_cast<double>(v));
}

std::uint16_t tilt_color(float deg) noexcept {
    if (deg >= 20.0f) return kColRedFg;
    if (deg >= 10.0f) return kColAmber;
    return kColText;
}

std::uint16_t soil_color(float pct) noexcept {
    if (pct >= 70.0f) return kColRedFg;
    if (pct >= 50.0f) return kColAmber;
    return kColText;
}

} // namespace

TftSt7735::~TftSt7735() noexcept {
    close();
}

void TftSt7735::close() noexcept {
    ready_ = false;
    has_cache_ = false;
    if (spi_) {
        spi_bus_remove_device(spi_);
        spi_ = nullptr;
    }
    if (bus_owned_) {
        spi_bus_free(SPI3_HOST);
        bus_owned_ = false;
    }
    if (band_buf_) {
        heap_caps_free(band_buf_);
        band_buf_ = nullptr;
    }
}

esp_err_t TftSt7735::write_cmd(std::uint8_t cmd) noexcept {
    if (!spi_) return ESP_ERR_INVALID_STATE;
    gpio_set_level(static_cast<gpio_num_t>(board::tft::dc), 0);
    spi_transaction_t t{};
    t.length = 8;
    t.tx_data[0] = cmd;
    t.flags = SPI_TRANS_USE_TXDATA;
    return spi_device_polling_transmit(spi_, &t);
}

esp_err_t TftSt7735::write_data(const void* data, std::size_t bytes) noexcept {
    if (!spi_) return ESP_ERR_INVALID_STATE;
    if (bytes == 0) return ESP_OK;
    gpio_set_level(static_cast<gpio_num_t>(board::tft::dc), 1);
    spi_transaction_t t{};
    t.length = bytes * 8;
    t.tx_buffer = data;
    return spi_device_polling_transmit(spi_, &t);
}

esp_err_t TftSt7735::write_cmd_data(std::uint8_t cmd, const std::uint8_t* data, std::size_t n) noexcept {
    const esp_err_t err = write_cmd(cmd);
    if (err != ESP_OK) return err;
    return (data && n > 0) ? write_data(data, n) : ESP_OK;
}

esp_err_t TftSt7735::set_addr_window(std::uint16_t x0, std::uint16_t y0, std::uint16_t x1, std::uint16_t y1) noexcept {
    const std::uint8_t col[4] = {
        static_cast<std::uint8_t>(x0 >> 8), static_cast<std::uint8_t>(x0 & 0xFFU),
        static_cast<std::uint8_t>(x1 >> 8), static_cast<std::uint8_t>(x1 & 0xFFU),
    };
    const std::uint8_t row[4] = {
        static_cast<std::uint8_t>(y0 >> 8), static_cast<std::uint8_t>(y0 & 0xFFU),
        static_cast<std::uint8_t>(y1 >> 8), static_cast<std::uint8_t>(y1 & 0xFFU),
    };
    esp_err_t err = write_cmd_data(0x2A, col, sizeof(col));
    if (err != ESP_OK) return err;
    err = write_cmd_data(0x2B, row, sizeof(row));
    if (err != ESP_OK) return err;
    return write_cmd(0x2C);
}

esp_err_t TftSt7735::flush_band(std::uint16_t x, std::uint16_t y, std::uint16_t w, std::uint16_t h) noexcept {
    const esp_err_t err = set_addr_window(x, y, static_cast<std::uint16_t>(x + w - 1U),
                                          static_cast<std::uint16_t>(y + h - 1U));
    if (err != ESP_OK) return err;
    return write_data(band_buf_, static_cast<std::size_t>(w) * h * sizeof(std::uint16_t));
}

void TftSt7735::fill_band(std::uint16_t w, std::uint16_t h, std::uint16_t color_be) noexcept {
    const std::size_t count = static_cast<std::size_t>(w) * h;
    std::fill_n(band_buf_, count, color_be);
}

void TftSt7735::draw_hline(std::uint16_t w, std::uint16_t y, std::uint16_t color_be) noexcept {
    std::fill_n(band_buf_ + static_cast<std::size_t>(y) * w, w, color_be);
}

void TftSt7735::draw_char(std::uint16_t w, std::uint16_t h, int x, int y, char ch,
                          std::uint16_t fg_be, std::uint8_t scale) noexcept {
    const std::uint8_t* g = glyph_for(ch);
    const int s = std::max<int>(1, scale);
    for (int col = 0; col < 5; ++col) {
        const std::uint8_t bits = g[col];
        for (int row = 0; row < 7; ++row) {
            if (!(bits & (1U << row))) continue;
            for (int dy = 0; dy < s; ++dy) {
                const int py = y + row * s + dy;
                if (py < 0 || py >= static_cast<int>(h)) continue;
                for (int dx = 0; dx < s; ++dx) {
                    const int px = x + col * s + dx;
                    if (px < 0 || px >= static_cast<int>(w)) continue;
                    band_buf_[static_cast<std::size_t>(py) * w + px] = fg_be;
                }
            }
        }
    }
}

void TftSt7735::draw_text(std::uint16_t w, std::uint16_t h, int x, int y, const char* text,
                          std::uint16_t fg_be, std::uint8_t scale) noexcept {
    if (!text) return;
    const int advance = 6 * std::max<int>(1, scale);
    for (std::size_t i = 0; text[i] != '\0'; ++i) {
        const int cx = x + static_cast<int>(i) * advance;
        if (cx >= static_cast<int>(w)) break;
        draw_char(w, h, cx, y, text[i], fg_be, scale);
    }
}

void TftSt7735::clear_gram() noexcept {
    constexpr std::uint16_t kGramW = 132;
    constexpr std::uint16_t kGramH = 162;
    constexpr std::uint16_t kStripH = 24; // 132 * 24 = 3168 <= 128 * 28 = 3584 pixels
    for (std::uint16_t y = 0; y < kGramH; y += kStripH) {
        const std::uint16_t h = std::min<std::uint16_t>(kStripH, kGramH - y);
        fill_band(kGramW, h, kColBg);
        flush_band(0, y, kGramW, h);
    }
}

esp_err_t TftSt7735::init() noexcept {
    close();

    gpio_config_t out_cfg{};
    out_cfg.pin_bit_mask = (1ULL << board::tft::dc) | (1ULL << board::tft::rst);
    out_cfg.mode = GPIO_MODE_OUTPUT;
    out_cfg.pull_up_en = GPIO_PULLUP_DISABLE;
    out_cfg.pull_down_en = GPIO_PULLDOWN_DISABLE;
    out_cfg.intr_type = GPIO_INTR_DISABLE;
    esp_err_t err = gpio_config(&out_cfg);
    if (err != ESP_OK) {
        ESP_LOGW(kTag, "TFT_ST7735 gpio_config failed err=%d", static_cast<int>(err));
        return err;
    }
    gpio_set_level(static_cast<gpio_num_t>(board::tft::dc), 1);
    gpio_set_level(static_cast<gpio_num_t>(board::tft::rst), 1);

    band_buf_ = static_cast<std::uint16_t*>(heap_caps_malloc(kBandBufBytes, MALLOC_CAP_DMA));
    if (!band_buf_) {
        ESP_LOGW(kTag, "TFT_ST7735 DMA band buffer alloc failed (%u bytes)",
                 static_cast<unsigned>(kBandBufBytes));
        return ESP_ERR_NO_MEM;
    }

    spi_bus_config_t bus{};
    bus.mosi_io_num = board::tft::mosi;
    bus.miso_io_num = -1;
    bus.sclk_io_num = board::tft::sclk;
    bus.quadwp_io_num = -1;
    bus.quadhd_io_num = -1;
    bus.max_transfer_sz = static_cast<int>(kBandBufBytes);

    err = spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_CH_AUTO);
    if (err != ESP_OK) {
        ESP_LOGW(kTag, "TFT_ST7735 spi_bus_initialize failed err=%d", static_cast<int>(err));
        close();
        return err;
    }
    bus_owned_ = true;

    spi_device_interface_config_t dev{};
    dev.clock_speed_hz = static_cast<int>(board::tft::spi_hz);
    dev.mode = 0;
    dev.spics_io_num = board::tft::cs;
    dev.queue_size = 1;
    err = spi_bus_add_device(SPI3_HOST, &dev, &spi_);
    if (err != ESP_OK) {
        ESP_LOGW(kTag, "TFT_ST7735 spi_bus_add_device failed err=%d", static_cast<int>(err));
        close();
        return err;
    }

    // Hardware reset pulse
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(static_cast<gpio_num_t>(board::tft::rst), 0);
    vTaskDelay(pdMS_TO_TICKS(20));
    gpio_set_level(static_cast<gpio_num_t>(board::tft::rst), 1);
    vTaskDelay(pdMS_TO_TICKS(120));

    // ST7735S init sequence
    if ((err = write_cmd(0x01)) != ESP_OK) { close(); return err; } // SWRESET
    vTaskDelay(pdMS_TO_TICKS(150));
    if ((err = write_cmd(0x11)) != ESP_OK) { close(); return err; } // SLPOUT
    vTaskDelay(pdMS_TO_TICKS(120));

    static constexpr std::uint8_t kB1[] = {0x01, 0x2C, 0x2D};
    static constexpr std::uint8_t kB2[] = {0x01, 0x2C, 0x2D};
    static constexpr std::uint8_t kB3[] = {0x01, 0x2C, 0x2D, 0x01, 0x2C, 0x2D};
    static constexpr std::uint8_t kB4[] = {0x07};
    static constexpr std::uint8_t kC0[] = {0xA2, 0x02, 0x84};
    static constexpr std::uint8_t kC1[] = {0xC5};
    static constexpr std::uint8_t kC2[] = {0x0A, 0x00};
    static constexpr std::uint8_t kC3[] = {0x8A, 0x2A};
    static constexpr std::uint8_t kC4[] = {0x8A, 0xEE};
    static constexpr std::uint8_t kC5[] = {0x0E};
    static constexpr std::uint8_t kMadCtl[] = {0xC0};
    static constexpr std::uint8_t kColMod[] = {0x05}; // RGB565
    static constexpr std::uint8_t kGmctrp1[] = {
        0x02, 0x1C, 0x07, 0x12, 0x37, 0x32, 0x29, 0x2D,
        0x29, 0x25, 0x2B, 0x39, 0x00, 0x01, 0x03, 0x10
    };
    static constexpr std::uint8_t kGmctrn1[] = {
        0x03, 0x1D, 0x07, 0x06, 0x2E, 0x2C, 0x29, 0x2D,
        0x2E, 0x2E, 0x37, 0x3F, 0x00, 0x00, 0x02, 0x10
    };

    write_cmd_data(0xB1, kB1, sizeof(kB1));
    write_cmd_data(0xB2, kB2, sizeof(kB2));
    write_cmd_data(0xB3, kB3, sizeof(kB3));
    write_cmd_data(0xB4, kB4, sizeof(kB4));
    write_cmd_data(0xC0, kC0, sizeof(kC0));
    write_cmd_data(0xC1, kC1, sizeof(kC1));
    write_cmd_data(0xC2, kC2, sizeof(kC2));
    write_cmd_data(0xC3, kC3, sizeof(kC3));
    write_cmd_data(0xC4, kC4, sizeof(kC4));
    write_cmd_data(0xC5, kC5, sizeof(kC5));
    write_cmd(0x20); // INVOFF
    write_cmd_data(0x36, kMadCtl, sizeof(kMadCtl));
    write_cmd_data(0x3A, kColMod, sizeof(kColMod));
    write_cmd_data(0xE0, kGmctrp1, sizeof(kGmctrp1));
    write_cmd_data(0xE1, kGmctrn1, sizeof(kGmctrn1));
    write_cmd(0x13); // NORON
    vTaskDelay(pdMS_TO_TICKS(10));
    write_cmd(0x29); // DISPON
    vTaskDelay(pdMS_TO_TICKS(50));

    clear_gram();
    ready_ = true;
    ESP_LOGI(kTag, "TFT_ST7735 ready host=SPI3_HOST hz=%lu %ux%u",
             static_cast<unsigned long>(board::tft::spi_hz),
             static_cast<unsigned>(kWidth),
             static_cast<unsigned>(kHeight));
    return ESP_OK;
}

void TftSt7735::render(const TftDashboard& dash) noexcept {
    if (!ready_ || !band_buf_) return;

    char tmp[48]{};

    // Band 0 (y=0..27, h=28): Full-width alarm state banner at 2x scale
    if (!has_cache_ || dash.alarm_state != prev_.alarm_state || dash.sandbox != prev_.sandbox ||
        dash.alarm_collecting_baseline != prev_.alarm_collecting_baseline) {
        std::uint16_t bg = kColGreen;
        std::uint16_t fg = kColWhite;
        const char* label = "NORMAL";
        switch (dash.alarm_state) {
        case 1: bg = kColAmber;   fg = kColBlack; label = "WARNING";    break;
        case 2: bg = kColRed;     fg = kColWhite; label = "!!DANGER!!"; break;
        case 3: bg = kColBlue;    fg = kColWhite; label = "ACKED";      break;
        case 4: bg = kColDarkRed; fg = kColWhite; label = "FAULT";      break;
        default: break;
        }
        if (dash.sandbox) {
            switch (dash.alarm_state) {
            case 1: label = "LED"; break;
            case 2: label = "BUZZER"; break;
            case 3: label = "ACKED"; break;
            case 4: label = "DATA N/A"; break;
            default: label = dash.alarm_collecting_baseline ? "BASELINE" : "NORMAL"; break;
            }
        }
        fill_band(kWidth, 28, bg);
        const int len = static_cast<int>(std::strlen(label));
        const int x = std::max(2, (static_cast<int>(kWidth) - len * 12) / 2);
        draw_text(kWidth, 28, x, 7, label, fg, 2);
        flush_band(0, 0, kWidth, 28);
    }

    // Band 1 (y=28..45, h=18): NODE-01 + alarm reason + divider
    if (!has_cache_ || dash.alarm_reason != prev_.alarm_reason ||
        dash.sandbox_sources != prev_.sandbox_sources || dash.sandbox != prev_.sandbox) {
        fill_band(kWidth, 18, kColBg);
        draw_text(kWidth, 18, 4, 5, "NODE-01", kColText, 1);
        constexpr const char* sources[] = {
            "--", "IMU TOP", "IMU TOE", "TOP TOE", "SOIL", "TOP SOIL", "TOE SOIL", "TOP TOE SOIL"
        };
        const char* r = dash.sandbox && dash.sandbox_sources
                            ? sources[dash.sandbox_sources & 7U] : reason_label(dash.alarm_reason);
        const bool show_reason = dash.sandbox_sources != 0 || dash.alarm_reason != 0;
        const std::uint16_t r_col = show_reason ? kColAmber : (dash.sandbox ? kColMuted : kColGreenFg);
        const int rx = std::max(52, static_cast<int>(kWidth) - static_cast<int>(std::strlen(r)) * 6 - 4);
        draw_text(kWidth, 18, rx, 5, r, r_col, 1);
        draw_hline(kWidth, 17, kColDivider);
        flush_band(0, 28, kWidth, 18);
    }

    // Band 2 (y=46..75, h=30): Link & storage strip (2 sub-bands of 15px each)
    if (!has_cache_ || dash.wifi_up != prev_.wifi_up || dash.mqtt_up != prev_.mqtt_up ||
        dash.sd_ok != prev_.sd_ok || dash.fault_mask != prev_.fault_mask) {
        // Sub-band 2a (y=46..60, h=15): WIFI & MQTT
        fill_band(kWidth, 15, kColBg);
        draw_text(kWidth, 15, 4, 4, "WIFI:", kColMuted, 1);
        draw_text(kWidth, 15, 34, 4, dash.wifi_up ? "ON " : "OFF",
                  dash.wifi_up ? kColGreenFg : kColRedFg, 1);
        draw_text(kWidth, 15, 64, 4, "MQTT:", kColMuted, 1);
        draw_text(kWidth, 15, 94, 4, dash.mqtt_up ? "ON " : "OFF",
                  dash.mqtt_up ? kColGreenFg : kColRedFg, 1);
        flush_band(0, 46, kWidth, 15);

        // Sub-band 2b (y=61..75, h=15): SD & FLT + divider
        fill_band(kWidth, 15, kColBg);
        draw_text(kWidth, 15, 4, 3, "SD:", kColMuted, 1);
        draw_text(kWidth, 15, 22, 3, dash.sd_ok ? "OK" : "--",
                  dash.sd_ok ? kColGreenFg : kColAmber, 1);
        std::snprintf(tmp, sizeof(tmp), "FLT:%02X", static_cast<unsigned>(dash.fault_mask & 0xFFU));
        draw_text(kWidth, 15, 64, 3, tmp, dash.fault_mask ? kColRedFg : kColMuted, 1);
        draw_hline(kWidth, 14, kColDivider);
        flush_band(0, 61, kWidth, 15);
    }

    // Band 3 (y=76..113, h=38): Tilt block (2 sub-bands of 19px each)
    if (!has_cache_ || dash.tilt_valid_mask != prev_.tilt_valid_mask || dash.sandbox != prev_.sandbox ||
        round_tenths(dash.tilt_top) != round_tenths(prev_.tilt_top) ||
        round_tenths(dash.tilt_toe) != round_tenths(prev_.tilt_toe)) {
        const bool top_valid = !dash.sandbox || (dash.tilt_valid_mask & 1U);
        const bool toe_valid = !dash.sandbox || (dash.tilt_valid_mask & 2U);
        const float max_tilt = std::max(top_valid ? dash.tilt_top : 0.0f, toe_valid ? dash.tilt_toe : 0.0f);

        // Sub-band 3a (y=76..94, h=19): Header + TOP/TOE
        fill_band(kWidth, 19, kColBg);
        draw_text(kWidth, 19, 4, 2, dash.sandbox ? "REL TILT (DEG)" : "TILT (DEG)", kColMuted, 1);
        std::snprintf(tmp, sizeof(tmp), "TOP:%4.1f", static_cast<double>(std::clamp(dash.tilt_top, 0.0f, 99.9f)));
        draw_text(kWidth, 19, 4, 11, top_valid ? tmp : "TOP: --",
                  top_valid ? tilt_color(dash.tilt_top) : kColMuted, 1);
        std::snprintf(tmp, sizeof(tmp), "TOE:%4.1f", static_cast<double>(std::clamp(dash.tilt_toe, 0.0f, 99.9f)));
        draw_text(kWidth, 19, 64, 11, toe_valid ? tmp : "TOE: --",
                  toe_valid ? tilt_color(dash.tilt_toe) : kColMuted, 1);
        flush_band(0, 76, kWidth, 19);

        // Sub-band 3b (y=95..113, h=19): MAX readout at 2x + divider
        fill_band(kWidth, 19, kColBg);
        std::snprintf(tmp, sizeof(tmp), "MAX:%4.1f", static_cast<double>(std::clamp(max_tilt, 0.0f, 99.9f)));
        draw_text(kWidth, 19, 4, 2, (top_valid || toe_valid) ? tmp : "MAX: --",
                  (top_valid || toe_valid) ? tilt_color(max_tilt) : kColMuted, 2);
        draw_hline(kWidth, 18, kColDivider);
        flush_band(0, 95, kWidth, 19);
    }

    // Band 4 (y=114..143, h=30): Soil moisture block (2 sub-bands of 15px each)
    if (!has_cache_ || dash.soil_valid_mask != prev_.soil_valid_mask ||
        dash.soil_clipped_mask != prev_.soil_clipped_mask || dash.sandbox != prev_.sandbox ||
        round_units(dash.soil_wet[0]) != round_units(prev_.soil_wet[0]) ||
        round_units(dash.soil_wet[1]) != round_units(prev_.soil_wet[1]) ||
        round_units(dash.soil_wet[2]) != round_units(prev_.soil_wet[2])) {
        // Sub-band 4a (y=114..128, h=15): Header
        fill_band(kWidth, 15, kColBg);
        draw_text(kWidth, 15, 4, 4, dash.sandbox ? "REL WET % TEST" : "REL WET %", kColMuted, 1);
        flush_band(0, 114, kWidth, 15);

        // Sub-band 4b (y=129..143, h=15): S1 S2 S3 + divider
        fill_band(kWidth, 15, kColBg);
        for (unsigned channel = 0; channel < 3; ++channel) {
            const auto mask = 1U << channel;
            const bool valid = (dash.soil_valid_mask & mask) != 0;
            const bool clipped = (dash.soil_clipped_mask & mask) != 0;
            if (valid)
                std::snprintf(tmp, sizeof(tmp), "%u:%3.0f%c", channel,
                              static_cast<double>(dash.soil_wet[channel]), clipped ? '*' : ' ');
            else
                std::snprintf(tmp, sizeof(tmp), "%u: --", channel);
            draw_text(kWidth, 15, 4 + static_cast<int>(channel) * 40, 3, tmp,
                      valid && !clipped ? soil_color(dash.soil_wet[channel]) : kColMuted, 1);
        }
        draw_hline(kWidth, 14, kColDivider);
        flush_band(0, 129, kWidth, 15);
    }

    // Band 5 (y=144..159, h=16): Footer diagnostics
    if (!has_cache_ || dash.i2c_errors != prev_.i2c_errors ||
        dash.led_on != prev_.led_on || dash.buzzer_on != prev_.buzzer_on) {
        fill_band(kWidth, 16, kColBg);
        std::snprintf(tmp, sizeof(tmp), "I2C:%lu", static_cast<unsigned long>(dash.i2c_errors));
        draw_text(kWidth, 16, 4, 4, tmp, dash.i2c_errors ? kColAmber : kColMuted, 1);
        std::snprintf(tmp, sizeof(tmp), "L:%d B:%d", dash.led_on ? 1 : 0, dash.buzzer_on ? 1 : 0);
        draw_text(kWidth, 16, 76, 4, tmp, (dash.led_on || dash.buzzer_on) ? kColRedFg : kColMuted, 1);
        flush_band(0, 144, kWidth, 16);
    }

    prev_ = dash;
    has_cache_ = true;
}

} // namespace node::drivers
