#include "node/sandbox_tilt.hpp"
#include "node/sandbox_alarm_output.hpp"

#include <cassert>
#include <iomanip>
#include <iostream>

using namespace node::runtime::sandbox_tilt;
namespace wet = node::runtime::sandbox_wetting;

Acceleration at_angle(float degrees) {
    const auto angle = degrees / 57.2957795f;
    return {gravity * std::sin(angle), 0.0f, gravity * std::cos(angle)};
}

int replay() {
    std::array<Detector, 2> sensors;
    wet::Detector soil;
    std::uint64_t now_ms;
    while (std::cin >> now_ms) {
        std::array<Status, 2> status;
        for (unsigned site = 0; site < sensors.size(); ++site) {
            long long sample_ms;
            Acceleration acceleration;
            if (!(std::cin >> sample_ms >> acceleration[0] >> acceleration[1] >> acceleration[2])) return 1;
            if (sample_ms < 0) sensors[site].invalidate();
            else sensors[site].observe(static_cast<std::uint64_t>(sample_ms), acceleration);
            status[site] = sensors[site].status_at(now_ms);
        }
        long long soil_ms;
        std::array<int, 3> raw;
        if (!(std::cin >> soil_ms >> raw[0] >> raw[1] >> raw[2])) return 1;
        if (soil_ms >= 0) {
            wet::Sweep values;
            for (unsigned channel = 0; channel < values.size(); ++channel)
                if (raw[channel] >= 5000) values[channel] = wet::relative_index(channel, raw[channel]);
            soil.observe(static_cast<std::uint64_t>(soil_ms), values);
        }
        const auto soil_state = soil.state_at(now_ms);
        const auto alarm = combine(status[0].state, status[1].state, soil_state);
        std::cout << static_cast<unsigned>(alarm.state) << ' ' << static_cast<unsigned>(alarm.sources) << ' '
                  << static_cast<unsigned>(alarm.unavailable) << ' ' << static_cast<unsigned>(soil_state);
        for (const auto& sample : status)
            std::cout << ' ' << static_cast<unsigned>(sample.state) << ' '
                      << std::setprecision(7) << sample.angle_deg.value_or(-1.0f);
        std::cout << '\n';
    }
    return std::cin.eof() ? 0 : 1;
}

int main(int argc, char**) {
    if (argc > 1) return replay();

    using node::runtime::sandbox_alarm_output::for_state;
    static_assert(!for_state(State::Collecting, 0).led && !for_state(State::Collecting, 0).buzzer);
    static_assert(for_state(State::Led, 499).led && !for_state(State::Led, 500).led);
    static_assert(!for_state(State::Led, 0).buzzer);
    static_assert(for_state(State::Buzzer, 299).led && for_state(State::Buzzer, 299).buzzer);
    static_assert(for_state(State::Buzzer, 300).led && !for_state(State::Buzzer, 300).buzzer);
    static_assert(for_state(State::Buzzer, 0, true).led && !for_state(State::Buzzer, 0, true).buzzer);
    static_assert(!for_state(State::Unavailable, 10).led && !for_state(State::Unavailable, 10).buzzer);
    static_assert(for_state(State::Unavailable, 220, false, true).led);
    static_assert(!for_state(State::Unavailable, 120, false, true).led);

    Detector top;
    Detector toe;
    auto feed = [](Detector& detector, unsigned start, unsigned end, float angle) {
        for (auto t = start; t <= end; t += 100)
            detector.observe(t, at_angle(angle));
        return detector.status_at(end);
    };
    assert(feed(top, 0, 9900, 0).state == State::Collecting);
    assert(feed(toe, 0, 9900, 0).state == State::Collecting);
    assert(feed(top, 10000, 11200, 4).state == State::Normal);
    const auto top_led = feed(top, 11300, 12200, 4);
    assert(top_led.state == State::Led && *top_led.angle_deg > led_deg);
    assert(combine(top_led.state, State::Normal, State::Normal).sources == 1);

    assert(feed(toe, 10000, 10800, 9).state == State::Normal);
    const auto toe_buzzer = feed(toe, 10900, 11600, 9);
    assert(toe_buzzer.state == State::Buzzer && *toe_buzzer.angle_deg > buzzer_deg);
    const auto alarm = combine(top_led.state, toe_buzzer.state, State::Buzzer);
    assert(alarm.state == State::Buzzer && alarm.sources == 6);
    assert(combine(State::Led, State::Led, State::Led).sources == 7);
    assert(combine(State::Unavailable, State::Normal, State::Led).sources == 4);
    assert(combine(State::Unavailable, State::Unavailable, State::Unavailable).state == State::Unavailable);

    assert(feed(toe, 11700, 12700, 0).state == State::Buzzer);
    assert(feed(toe, 12800, 14900, 0).state == State::Normal);
    assert(toe.status_at(15151).state == State::Unavailable);
    assert(!toe.status_at(15151).angle_deg);
    toe.observe(15200, at_angle(9));
    toe.observe(15200, at_angle(0)); // a duplicate cannot advance or reset the timer
    assert(toe.status_at(15200).state == State::Normal);
    toe.observe(15300, {0.0f, 0.0f, 2 * gravity});
    assert(toe.status_at(15300).state == State::Unavailable);
    assert(feed(toe, 15400, 16300, 9).state == State::Normal);
    assert(feed(toe, 16400, 16400, 9).state == State::Buzzer);
    toe.invalidate();
    assert(toe.status_at(16400).state == State::Unavailable);
    Detector short_baseline;
    feed(short_baseline, 6000, 9900, 0);
    assert(feed(short_baseline, 10000, 13000, 9).state == State::Unavailable);
    std::cout << "SANDBOX_TILT_HOST_PASS\n";
}
