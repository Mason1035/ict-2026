#pragma once

#include "node/sandbox_tilt.hpp"

namespace node::runtime::sandbox_alarm_output {

struct Pins { bool led; bool buzzer; };

constexpr Pins for_state(sandbox_tilt::State state, std::uint64_t now_ms,
                         bool acked = false, bool manual_fault = false) {
    using sandbox_tilt::State;
    switch (state) {
    case State::Led: return {acked || now_ms % 2000U < 500U, false};
    case State::Buzzer: return {true, !acked && now_ms % 700U < 300U};
    case State::Unavailable: {
        const auto phase = now_ms % 2400U;
        return {manual_fault && (phase < 120U || (phase >= 220U && phase < 340U)), false};
    }
    default: return {false, false};
    }
}

} // namespace node::runtime::sandbox_alarm_output
