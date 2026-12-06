#include "node/board.hpp"
#include "driver/gpio.h"

namespace node::board {
esp_err_t prepare_unverified_outputs() {
    gpio_config_t config{};
    for (int p : {pin::lora_m0, pin::lora_m1, pin::lora_aux, pin::lora_tx, pin::lora_rx})
        config.pin_bit_mask |= (std::uint64_t{1} << p);
    config.mode = GPIO_MODE_INPUT;
    config.pull_up_en = GPIO_PULLUP_DISABLE;
    config.pull_down_en = GPIO_PULLDOWN_DISABLE;
    config.intr_type = GPIO_INTR_DISABLE;
    const esp_err_t rc = gpio_config(&config);
    if (rc != ESP_OK) return rc;
    const esp_err_t b_rc = set_buzzer_output(false);
    if (b_rc != ESP_OK) return b_rc;
    return set_siren_led_output(false);
}

esp_err_t set_alarm_pin_mode(int gpio, AlarmPinMode mode) {
    if (gpio != pin::buzzer && gpio != pin::siren_out) return ESP_ERR_INVALID_ARG;
    const auto num = static_cast<gpio_num_t>(gpio);
    gpio_config_t config{};
    config.pin_bit_mask = (std::uint64_t{1} << gpio);
    config.pull_up_en = GPIO_PULLUP_DISABLE;
    config.pull_down_en = GPIO_PULLDOWN_DISABLE;
    config.intr_type = GPIO_INTR_DISABLE;
    if (mode == AlarmPinMode::HighZ) {
        config.mode = GPIO_MODE_INPUT;
        return gpio_config(&config);
    }
    const int level = (mode == AlarmPinMode::DriveHigh) ? 1 : 0;
    gpio_set_level(num, level);
    config.mode = GPIO_MODE_INPUT_OUTPUT;
    const esp_err_t rc = gpio_config(&config);
    if (rc != ESP_OK) return rc;
    return gpio_set_level(num, level);
}

int read_alarm_pin_level(int gpio) {
    if (gpio != pin::buzzer && gpio != pin::siren_out) return -1;
    return gpio_get_level(static_cast<gpio_num_t>(gpio));
}

esp_err_t set_buzzer_output(bool on) {
    const bool high = (on == buzzer_active_high);
    return set_alarm_pin_mode(pin::buzzer, high ? AlarmPinMode::DriveHigh : AlarmPinMode::DriveLow);
}

esp_err_t set_siren_led_output(bool on) {
    const bool high = (on == siren_led_active_high);
    return set_alarm_pin_mode(pin::siren_out, high ? AlarmPinMode::DriveHigh : AlarmPinMode::DriveLow);
}
} // namespace node::board
