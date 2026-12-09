#pragma once

#include "node/sandbox_wetting.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <optional>

namespace node::runtime::sandbox_tilt {

using State = sandbox_wetting::State;
using Acceleration = std::array<float, 3>;

inline constexpr float led_deg = 3.0f, buzzer_deg = 6.0f, clear_deg = 2.0f;
inline constexpr unsigned led_ms = 1500, buzzer_ms = 1000, clear_ms = 2000;
inline constexpr unsigned baseline_ms = 10000, min_baseline_samples = 70, max_gap_ms = 250;
inline constexpr float smoothing_ms = 400.0f, gravity = 9.80665f;

struct Status {
    State state = State::Collecting;
    std::optional<float> angle_deg{};
};

class Detector {
public:
    // Time is relative to capture start. Each call carries one new IMU observation.
    void observe(std::uint64_t time_ms, const Acceleration& acceleration) {
        if (last_ms_ && time_ms <= *last_ms_) return;
        const auto gap_ms = last_ms_ ? time_ms - *last_ms_ : 0;
        last_ms_ = time_ms;
        const auto magnitude = norm(acceleration);
        if (!(magnitude >= 0.8f * gravity && magnitude <= 1.2f * gravity)) {
            invalidate();
            return;
        }
        if (gap_ms > max_gap_ms) invalidate();
        if (time_ms < baseline_ms) {
            for (unsigned axis = 0; axis < 3; ++axis) baseline_sum_[axis] += acceleration[axis];
            ++baseline_samples_;
            return;
        }
        if (!reference_) {
            const auto baseline_norm = norm(baseline_sum_);
            if (baseline_samples_ < min_baseline_samples ||
                baseline_norm < 0.8f * gravity * baseline_samples_) {
                invalidate();
                return;
            }
            reference_ = baseline_sum_;
            for (auto& axis : *reference_) axis /= baseline_samples_;
            filtered_ = reference_;
        }
        if (!filtered_) filtered_ = acceleration;
        const auto dt = static_cast<float>(gap_ms);
        const auto alpha = dt / (smoothing_ms + dt);
        for (unsigned axis = 0; axis < 3; ++axis)
            (*filtered_)[axis] += alpha * (acceleration[axis] - (*filtered_)[axis]);
        const auto& a = *filtered_;
        const auto& b = *reference_;
        const auto dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        const auto denominator = norm(a) * norm(b);
        if (!(denominator > 0.0f)) {
            invalidate();
            return;
        }
        const auto angle = std::acos(std::clamp(dot / denominator, -1.0f, 1.0f)) * 57.2957795f;
        const bool beep = sustained(buzzer_since_, angle >= buzzer_deg, time_ms, buzzer_ms);
        const bool light = sustained(led_since_, angle >= led_deg, time_ms, led_ms);
        const bool clear = sustained(clear_since_, angle < clear_deg, time_ms, clear_ms);
        if (beep) state_ = State::Buzzer;
        else if (light && state_ != State::Buzzer) state_ = State::Led;
        else if (clear || state_ == State::Collecting || state_ == State::Unavailable) state_ = State::Normal;
        angle_deg_ = angle;
    }

    void invalidate() {
        filtered_.reset();
        angle_deg_.reset();
        led_since_.reset();
        buzzer_since_.reset();
        clear_since_.reset();
        state_ = State::Unavailable;
    }

    Status status_at(std::uint64_t now_ms) const {
        if (!last_ms_ || (now_ms >= *last_ms_ && now_ms - *last_ms_ > max_gap_ms))
            return {now_ms < baseline_ms ? State::Collecting : State::Unavailable, {}};
        if (now_ms < baseline_ms) return {};
        return {state_, angle_deg_};
    }

private:
    static float norm(const Acceleration& a) {
        return std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
    }

    static bool sustained(std::optional<std::uint64_t>& since, bool present,
                          std::uint64_t time_ms, unsigned duration_ms) {
        if (!present) { since.reset(); return false; }
        if (!since) since = time_ms;
        return time_ms - *since >= duration_ms;
    }

    State state_ = State::Collecting;
    unsigned baseline_samples_ = 0;
    Acceleration baseline_sum_{};
    std::optional<Acceleration> reference_, filtered_;
    std::optional<float> angle_deg_;
    std::optional<std::uint64_t> last_ms_, led_since_, buzzer_since_, clear_since_;
};

struct Alarm {
    State state = State::Normal;
    std::uint8_t sources = 0; // bit 0 TOP, bit 1 TOE, bit 2 soil
    std::uint8_t unavailable = 0;
};

inline Alarm combine(State top, State toe, State soil) {
    Alarm result;
    bool collecting = false;
    const std::array states{top, toe, soil};
    for (unsigned i = 0; i < states.size(); ++i) {
        const auto state = states[i];
        const auto mask = static_cast<std::uint8_t>(1U << i);
        if (state == State::Unavailable) result.unavailable |= mask;
        else if (state == State::Collecting) collecting = true;
        else if (state != State::Normal) {
            if (state > result.state) {
                result.state = state;
                result.sources = 0;
            }
            if (state == result.state) result.sources |= mask;
        }
    }
    if (result.state == State::Normal) {
        if (collecting) result.state = State::Collecting;
        else if (result.unavailable == 0x07) result.state = State::Unavailable;
    }
    return result;
}

} // namespace node::runtime::sandbox_tilt
