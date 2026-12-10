#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>

namespace node::runtime::sandbox_wetting {
inline constexpr unsigned channels = 3;
inline constexpr std::array<float, channels> dry{20550.0f, 20523.0f, 20370.0f};
inline constexpr std::array<float, channels> span{3980.0f, 2943.5f, 4219.0f};
inline constexpr auto baseline_ms = 20000U, min_baseline_samples = 30U, max_gap_ms = 1250U;
inline constexpr float led_delta = 20.0f, buzzer_delta = 50.0f, clear_delta = 8.0f;
inline constexpr auto led_ms = 2000U, buzzer_ms = 3000U, clear_ms = 5000U;

inline float relative_index(unsigned channel, float raw) {
    return 100.0f * (dry[channel] - raw) / span[channel];
}

using Sweep = std::array<std::optional<float>, channels>;

enum class State : std::uint8_t { Normal, Led, Buzzer, Collecting, Unavailable };

class Detector {
public:
    State observe(std::uint64_t time_ms, const Sweep& values) {
        if (last_ms_ && time_ms <= *last_ms_) return state_;
        if (last_ms_ && time_ms - *last_ms_ > max_gap_ms) {
            if (!baseline_ready_) *this = Detector{};
            clear_timers();
        }
        if (!first_ms_) first_ms_ = time_ms;
        last_ms_ = time_ms;
        if (!baseline_ready_) {
            if (time_ms - *first_ms_ < baseline_ms) {
                for (unsigned i = 0; i < channels; ++i) {
                    if (values[i]) {
                        baseline_[i] += *values[i];
                        ++samples_[i];
                    }
                }
                return state_;
            }
            for (unsigned i = 0; i < channels; ++i)
                if (samples_[i] >= min_baseline_samples) baseline_[i] /= static_cast<float>(samples_[i]);
            baseline_ready_ = true;
        }

        unsigned usable = 0, led_hits = 0, led_confirmed = 0, buzzer_confirmed = 0, clear_hits = 0;
        for (unsigned i = 0; i < channels; ++i) {
            if (!values[i] || samples_[i] < min_baseline_samples) {
                led_since_[i].reset();
                buzzer_since_[i].reset();
                continue;
            }
            const float delta = *values[i] - baseline_[i];
            ++usable;
            led_hits += delta >= led_delta;
            // Keep dwell time on each probe so rotating votes cannot trigger an alarm.
            led_confirmed += sustained(led_since_[i], delta >= led_delta, time_ms, led_ms);
            buzzer_confirmed += sustained(buzzer_since_[i], delta >= buzzer_delta, time_ms, buzzer_ms);
            clear_hits += delta < clear_delta;
        }
        if (usable < 2) {
            clear_timers();
            return state_ = State::Unavailable;
        }
        const bool clear = sustained(clear_since_, clear_hits >= 2 && led_hits < 2, time_ms, clear_ms);
        if (buzzer_confirmed >= 2) state_ = State::Buzzer;
        else if (led_confirmed >= 2 && state_ != State::Buzzer) state_ = State::Led;
        else if (clear || state_ == State::Collecting || state_ == State::Unavailable) state_ = State::Normal;
        return state_;
    }

    State state_at(std::uint64_t now_ms) const {
        if (last_ms_ && now_ms >= *last_ms_ && now_ms - *last_ms_ > max_gap_ms)
            return State::Unavailable;
        return state_;
    }

private:
    static bool sustained(std::optional<std::uint64_t>& since, bool present,
                          std::uint64_t now_ms, unsigned duration_ms) {
        if (!present) { since.reset(); return false; }
        if (!since) since = now_ms;
        return now_ms - *since >= duration_ms;
    }
    void clear_timers() {
        led_since_ = {};
        buzzer_since_ = {};
        clear_since_.reset();
        state_ = baseline_ready_ ? State::Unavailable : State::Collecting;
    }

    State state_ = State::Collecting;
    bool baseline_ready_ = false;
    float baseline_[channels]{};
    unsigned samples_[channels]{};
    std::array<std::optional<std::uint64_t>, channels> led_since_{}, buzzer_since_{};
    std::optional<std::uint64_t> first_ms_, last_ms_, clear_since_;
};
} // namespace node::runtime::sandbox_wetting
