#pragma once

#include <cstddef>
#include <cstdint>
#include "driver/spi_master.h"
#include "esp_err.h"

namespace node::drivers {

/// Live dashboard snapshot rendered onto the 1.8" 128x160 ST7735S RGB565 TFT.
struct TftDashboard {
    std::uint8_t alarm_state = 0;   // 0=NORMAL, 1=WARNING, 2=DANGER, 3=ACKED, 4=FAULT
    std::uint8_t alarm_reason = 0;  // 0=NONE, 1=TILT, 2=SOIL_WET, 3=MANUAL, 4=SENSOR_FAULT
    bool wifi_up = false;
    bool mqtt_up = false;
    bool sd_ok = false;
    bool led_on = false;
    bool buzzer_on = false;
    std::uint32_t fault_mask = 0;
    float tilt_top = 0.0f;
    float tilt_toe = 0.0f;
    bool sandbox = false;
    bool alarm_collecting_baseline = false;
    std::uint8_t sandbox_sources = 0; // bit 0 TOP, bit 1 TOE, bit 2 soil
    std::uint8_t tilt_valid_mask = 0;  // bit 0 TOP, bit 1 TOE
    float soil_wet[3]{};
    std::uint8_t soil_valid_mask = 0;
    std::uint8_t soil_clipped_mask = 0;
    std::uint32_t i2c_errors = 0;
};

/// Lightweight SPI3_HOST driver for 1.8" 128x160 ST7735S TFT color status dashboard.
class TftSt7735 {
public:
    TftSt7735() noexcept = default;
    ~TftSt7735() noexcept;

    TftSt7735(const TftSt7735&) = delete;
    TftSt7735& operator=(const TftSt7735&) = delete;

    esp_err_t init() noexcept;
    void render(const TftDashboard& dash) noexcept;
    bool ready() const noexcept { return ready_; }
    void close() noexcept;

private:
    esp_err_t write_cmd(std::uint8_t cmd) noexcept;
    esp_err_t write_data(const void* data, std::size_t bytes) noexcept;
    esp_err_t write_cmd_data(std::uint8_t cmd, const std::uint8_t* data, std::size_t n) noexcept;
    esp_err_t set_addr_window(std::uint16_t x0, std::uint16_t y0, std::uint16_t x1, std::uint16_t y1) noexcept;
    esp_err_t flush_band(std::uint16_t x, std::uint16_t y, std::uint16_t w, std::uint16_t h) noexcept;
    void fill_band(std::uint16_t w, std::uint16_t h, std::uint16_t color_be) noexcept;
    void draw_hline(std::uint16_t w, std::uint16_t y, std::uint16_t color_be) noexcept;
    void draw_char(std::uint16_t w, std::uint16_t h, int x, int y, char ch, std::uint16_t fg_be, std::uint8_t scale) noexcept;
    void draw_text(std::uint16_t w, std::uint16_t h, int x, int y, const char* text, std::uint16_t fg_be, std::uint8_t scale) noexcept;
    void clear_gram() noexcept;

    spi_device_handle_t spi_ = nullptr;
    bool bus_owned_ = false;
    std::uint16_t* band_buf_ = nullptr;
    bool ready_ = false;
    bool has_cache_ = false;
    TftDashboard prev_{};
};

} // namespace node::drivers
