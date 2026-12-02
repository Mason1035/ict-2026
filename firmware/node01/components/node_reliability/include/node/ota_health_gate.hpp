#pragma once
#include <cstdint>
namespace node::reliability {
struct Health {
    bool identity{}, sensors{}, aborted{}, network_required{}, wifi{}, mqtt{}, enqueued{}, stalled{};
    unsigned heap{}, stack{};
};
enum class Decision { wait, valid, reset_fault, startup, identity, sensors, network, heap, stack, stalled, budget, local_timeout };
class HealthGate {
    enum class Phase { local, link, stable, finished } phase_ = Phase::local;
    Decision result_ = Decision::wait;
    std::uint64_t stable_since_{}, last_sample_{};
    Decision finish(Decision d) { phase_=Phase::finished; return result_=d; }
public:
    bool local_passed() const { return phase_==Phase::link || phase_==Phase::stable; }
    Decision observe(std::uint64_t ms, bool abnormal, const Health& h) {
        if (phase_==Phase::finished) return result_;
        if (abnormal) return finish(Decision::reset_fault);
        if (h.aborted) return finish(Decision::startup);
        if (ms>90000) return finish(Decision::budget);
        if (phase_==Phase::local) {
            if (ms>15000) return finish(Decision::local_timeout);
            if (!h.identity || !h.sensors) {
                if(ms<15000) return Decision::wait;
                return finish(!h.identity ? Decision::identity : Decision::sensors);
            }
            phase_=Phase::link;
        }
        if (!h.identity || !h.sensors) return finish(!h.identity ? Decision::identity : Decision::sensors);
        const bool link=!h.network_required || (h.wifi && h.mqtt && h.enqueued);
        if (phase_==Phase::link) {
            if (!link || (h.network_required && ms>45000)) {
                if(ms<45000) return Decision::wait;
                return finish(Decision::network);
            }
            stable_since_=ms; phase_=Phase::stable;
        }
        // Poll interval is 200 ms. An unobserved interval cannot count toward
        // continuous stability. Allow brief scheduler/logging jitter.
        if (ms-last_sample_>2000) stable_since_=ms;
        last_sample_=ms;
        if (!link) return finish(Decision::network);
        if (h.stalled) return finish(Decision::stalled);
        if (h.heap<32768) return finish(Decision::heap);
        if (h.stack<512) return finish(Decision::stack);
        return ms-stable_since_>=30000 ? finish(Decision::valid) : Decision::wait;
    }
};
}
