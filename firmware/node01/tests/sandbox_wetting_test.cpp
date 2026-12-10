#include "node/sandbox_wetting.hpp"

#include <cassert>
#include <cmath>
#include <iostream>

using node::runtime::sandbox_wetting::Detector;
using node::runtime::sandbox_wetting::relative_index;
using node::runtime::sandbox_wetting::State;
using node::runtime::sandbox_wetting::Sweep;

int main(int argc, char**) {
    if (argc > 1) {
        Detector detector;
        std::uint64_t time_ms;
        int top, middle, toe;
        while (std::cin >> time_ms >> top >> middle >> toe) {
            const std::array<int, 3> raw{top, middle, toe};
            Sweep sweep{};
            for (unsigned channel = 0; channel < sweep.size(); ++channel)
                if (raw[channel] >= 5000) sweep[channel] = relative_index(channel, raw[channel]);
            std::cout << static_cast<unsigned>(detector.observe(time_ms, sweep)) << '\n';
        }
        return std::cin.eof() ? 0 : 1;
    }

    constexpr Sweep baseline{20.0f, 20.0f, 20.0f};
    constexpr Sweep one_wet{100.0f, 20.0f, 20.0f};
    constexpr Sweep two_wet{std::nullopt, 40.0f, 40.0f};
    constexpr Sweep two_very_wet{std::nullopt, 70.0f, 70.0f};
    assert(relative_index(0, 20550) == 0.0f);
    assert(relative_index(1, 17579.5f) == 100.0f);

    Detector detector;
    for (unsigned t = 0; t < 20000; t += 500)
        assert(detector.observe(t, baseline) == State::Collecting);
    assert(detector.observe(20000, baseline) == State::Normal);
    for (unsigned t = 20500; t < 25000; t += 500)
        assert(detector.observe(t, one_wet) == State::Normal);
    for (unsigned t = 25000; t < 27000; t += 500)
        assert(detector.observe(t, two_wet) == State::Normal);
    assert(detector.observe(26500, two_wet) == State::Normal); // duplicate sweep
    assert(detector.observe(27000, two_wet) == State::Led);
    for (unsigned t = 27500; t < 30500; t += 500)
        assert(detector.observe(t, two_very_wet) == State::Led);
    assert(detector.observe(30500, two_very_wet) == State::Buzzer);
    for (unsigned t = 31000; t < 36000; t += 500)
        assert(detector.observe(t, baseline) == State::Buzzer);
    assert(detector.observe(36000, baseline) == State::Normal);
    assert(detector.observe(36500, {std::nullopt, 40.0f, std::nullopt}) == State::Unavailable);
    assert(detector.observe(37000, two_very_wet) == State::Normal);
    assert(detector.state_at(38251) == State::Unavailable);
    assert(detector.observe(39000, two_very_wet) == State::Normal); // gap restarts dwell

    Detector unavailable;
    for (unsigned t = 0; t < 20000; t += 500)
        assert(unavailable.observe(t, {std::nullopt, std::nullopt, 40.0f}) == State::Collecting);
    assert(unavailable.observe(20000, baseline) == State::Unavailable);

    Detector rotating;
    for (unsigned t = 0; t <= 20000; t += 500) rotating.observe(t, baseline);
    for (unsigned t = 20500; t < 25000; t += 500) {
        Sweep votes{70.0f, 70.0f, 70.0f};
        votes[(t / 500) % votes.size()] = 20.0f;
        assert(rotating.observe(t, votes) == State::Normal);
    }
    for (unsigned t = 25000; t < 27000; t += 500)
        assert(rotating.observe(t, {39.9f, 39.9f, 20.0f}) == State::Normal);
    for (unsigned t = 27000; t < 31000; t += 500)
        rotating.observe(t, {69.9f, 69.9f, 20.0f});
    assert(rotating.state_at(30500) == State::Led);
    for (unsigned t = 31000; t < 34000; t += 500)
        assert(rotating.observe(t, two_very_wet) == State::Led);
    assert(rotating.observe(34000, two_very_wet) == State::Buzzer);
    std::cout << "SANDBOX_WETTING_HOST_PASS\n";
}
