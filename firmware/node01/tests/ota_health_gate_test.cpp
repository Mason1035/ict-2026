#include "node/ota_health_gate.hpp"
#include <cassert>
#include "node/ota_transport_policy.hpp"
using namespace node::reliability;
int main() {
    const Health good{true,true,false,true,true,true,true,false,32768,512};
    HealthGate g;
    assert(g.observe(500,false,good)==Decision::wait);
    for(unsigned ms=1000;ms<30500;ms+=500) assert(g.observe(ms,false,good)==Decision::wait);
    assert(g.observe(30499,false,good)==Decision::wait);
    assert(g.observe(30500,false,good)==Decision::valid);
    assert(g.observe(99000,true,{})==Decision::valid);
    auto h=good; HealthGate local; h.identity=false;
    assert(local.observe(14999,false,h)==Decision::wait && !local.local_passed());
    assert(local.observe(15000,false,h)==Decision::identity);
    h=good; h.sensors=false; HealthGate sensor;assert(sensor.observe(15000,false,h)==Decision::sensors);
    HealthGate abnormal;assert(abnormal.observe(0,true,good)==Decision::reset_fault);
    h=good;h.aborted=true; HealthGate startup;assert(startup.observe(0,false,h)==Decision::startup);
    h=good;h.enqueued=false;HealthGate network;assert(network.observe(1000,false,h)==Decision::wait && network.local_passed());
    assert(network.observe(45000,false,h)==Decision::network);
    h=good;h.wifi=false;HealthGate late;assert(late.observe(15000,false,h)==Decision::wait);
    assert(late.observe(45001,false,good)==Decision::network);
    HealthGate stable;assert(stable.observe(0,false,good)==Decision::wait);
    h=good;h.mqtt=false;assert(stable.observe(20000,false,h)==Decision::network);
    h=good;h.heap=32767;HealthGate heap;assert(heap.observe(500,false,h)==Decision::heap);
    h=good;h.stack=511;HealthGate stack;assert(stack.observe(500,false,h)==Decision::stack);
    h=good;h.stalled=true;HealthGate stalled;assert(stalled.observe(500,false,h)==Decision::stalled);
    HealthGate budget;assert(budget.observe(90001,false,good)==Decision::budget);
    // The live policy has no SD prerequisite. Standalone capture skips networking entirely.
    h=good;h.network_required=false;h.wifi=h.mqtt=h.enqueued=false;HealthGate offline;
    assert(offline.observe(0,false,h)==Decision::wait);
    assert(offline.observe(30000,false,h)==Decision::wait); // sample gap resets observation
    for(unsigned ms=31000;ms<60000;ms+=1000) assert(offline.observe(ms,false,h)==Decision::wait);
    assert(offline.observe(60000,false,h)==Decision::valid);
    HealthGate deadline;assert(deadline.observe(15001,false,good)==Decision::local_timeout);
    assert(private_http("http://192.168.1.2:8000/app.bin"));
    assert(private_http("http://172.31.0.1/app"));
    assert(!private_http("http://172.32.0.1/app"));
    assert(!private_http("http://10.0.0.1@8.8.8.8/app"));
    assert(!private_http("http://010.0.0.1/app"));
    assert(!private_http("http://10.0.0.1:70000/app"));
    return 0;
}
