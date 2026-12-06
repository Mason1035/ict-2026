#pragma once
#include "node/ota_health_gate.hpp"
#include "esp_err.h"
namespace node::reliability {
void inspect_coredump_on_boot();
bool coredump_present();
void inspect_ota_on_boot();
bool network_allowed();
bool pending();
void observe(Health h);
struct Hooks {
    bool (*request_stop)();
    bool (*storage_closed)();
    void (*alarm_command)(const char*) = nullptr;
};
struct Update { const char *url, *sha256, *cert_pem; };
esp_err_t request_update(const Update& update);
esp_err_t start_console(Hooks hooks);
}
