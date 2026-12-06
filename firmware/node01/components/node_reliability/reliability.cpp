#include "sdkconfig.h"
#ifdef CONFIG_NODE01_CORE_DUMP
#include "node/reliability.hpp"
#include "esp_core_dump.h"
#include "esp_partition.h"
#include "esp_app_desc.h"
#include "esp_log.h"
#include "esp_system.h"
#include "nvs.h"
#include "nvs_flash.h"
#include <cinttypes>
#include <cstdio>
#include <cstring>
namespace node::reliability {
namespace {
static esp_core_dump_summary_t summary;
static char reason[200];
static bool identity_ok;
static bool coredump_found;
char image_hash[65];
}
bool identity_readable() { return identity_ok; }
bool coredump_present() { return coredump_found; }
const char* active_hash() { return image_hash; }
void inspect_coredump_on_boot() {
    const auto* app=esp_app_get_description();
    for(unsigned i=0;i<32;++i) std::snprintf(image_hash+2*i,3,"%02x",app->app_elf_sha256[i]);
    nvs_handle_t h;
    char device[64]{};
    size_t cap=sizeof(device);
    uint64_t boot=0;
    const auto init=nvs_flash_init();
    esp_err_t dr=init, br=init;
    if(init==ESP_OK) {
        dr=nvs_open("node01_net",NVS_READONLY,&h);
        if(dr==ESP_OK) { dr=nvs_get_str(h,"device",device,&cap); nvs_close(h); }
        br=nvs_open("node01_id",NVS_READONLY,&h);
        if(br==ESP_OK) { br=nvs_get_u64(h,"last_boot",&boot); nvs_close(h); }
    }
    bool safe=dr==ESP_OK && device[0];
    for(const char* c=device; safe && *c; ++c) safe=(*c>='a' && *c<='z') || (*c>='A' && *c<='Z') || (*c>='0' && *c<='9') || *c=='-' || *c=='_';
    identity_ok=safe && br==ESP_OK;
    size_t addr=0, size=0;
    const auto check=esp_core_dump_image_check();
    const auto get=esp_core_dump_image_get(&addr,&size);
    int present=check==ESP_OK ? 1 : -1;
    if(check==ESP_ERR_INVALID_SIZE) {
        auto* part=esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_COREDUMP,"coredump");
        uint32_t marker=0;
        if(part && esp_partition_read(part,0,&marker,sizeof(marker))==ESP_OK && marker==UINT32_MAX) present=0;
    }
    coredump_found = (present == 1);
    const auto sr=(check==ESP_OK && get==ESP_OK)?esp_core_dump_get_summary(&summary):ESP_ERR_INVALID_STATE;
    const auto pr=sr==ESP_OK?esp_core_dump_get_panic_reason(reason,sizeof(reason)):ESP_ERR_INVALID_STATE;
    // Panic strings can contain arbitrary application data. Only log a bounded category.
    const char* category="unavailable";
    if(pr==ESP_OK) category=std::strstr(reason,"watchdog")?"watchdog":std::strstr(reason,"assert")?"assert":"other";
    ESP_LOGI("reliability","COREDUMP_SUMMARY present=%d check=%s get=%s summary=%s reason_rc=%s reason=%s addr=%zu bytes=%zu reset=%d current_elf_sha256=%s crash_elf_sha256=%.*s device=%s boot_read=%s boot=%" PRIu64,
      present,esp_err_to_name(check),esp_err_to_name(get),esp_err_to_name(sr),esp_err_to_name(pr),category,addr,size,int(esp_reset_reason()),image_hash,CONFIG_APP_RETRIEVE_LEN_ELF_SHA,sr==ESP_OK?reinterpret_cast<char*>(summary.app_elf_sha256):"unknown",safe?device:"unknown",esp_err_to_name(br),boot);
}
}
#endif
