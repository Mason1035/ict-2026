#include "node/field_alarm.hpp"
#include "node/sandbox_alarm_output.hpp"
#include <cassert>

int main() {
    using node::comm::field_alarm::can_mute;
    using node::comm::field_alarm::parse_mute;
    using node::runtime::sandbox_alarm_output::for_state;
    using node::runtime::sandbox_tilt::State;
    const auto current = parse_mute("MUTE 0123456789abcdef0123456789abcdef");
    const auto next = parse_mute("MUTE 1123456789abcdef0123456789abcdef");
    assert(current[0] && current.back() == '\0');
    assert(!parse_mute("ACK")[0]);
    assert(!parse_mute("MUTE 0123456789abcdef0123456789abcdef\n")[0]);
    assert(!parse_mute("MUTE 0123456789Abcdef0123456789abcdef")[0]);
    assert(!can_mute(current, current, false));
    assert(!can_mute(current, next, true));
    assert(can_mute(current, current, true));
    assert(for_state(State::Buzzer, 0).buzzer);
    const auto muted = for_state(State::Buzzer, 0, true);
    assert(muted.led && !muted.buzzer);
}
