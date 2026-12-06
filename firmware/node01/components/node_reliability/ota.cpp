#include "sdkconfig.h"
#if defined(CONFIG_NODE01_RELIABILITY_OTA) || defined(CONFIG_NODE01_FAULT_INJECT_TEST_ONLY)
#include "node/reliability.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_system.h"
#include <atomic>
#include <cstring>
#include <unistd.h>
#include <fcntl.h>
#ifdef CONFIG_NODE01_RELIABILITY_OTA
#include "node/board.hpp"
#include "esp_ota_ops.h"
#include "node/ota_transport_policy.hpp"
#include "esp_http_client.h"
#include "esp_timer.h"
#include "mbedtls/sha256.h"
#include "esp_app_format.h"
#include <cstdio>
namespace node::reliability {
bool identity_readable();
const char* active_hash();
namespace {
Hooks hooks{};
std::atomic<bool> verifying{false}, local_ready{false}, updating{false}, blocked{false};
HealthGate gate;
int64_t boot_start;
const char* state_name(esp_ota_img_states_t s) {
    switch(s) {case ESP_OTA_IMG_NEW:return "NEW";case ESP_OTA_IMG_PENDING_VERIFY:return "PENDING_VERIFY";case ESP_OTA_IMG_VALID:return "VALID";case ESP_OTA_IMG_INVALID:return "INVALID";case ESP_OTA_IMG_ABORTED:return "ABORTED";default:return "UNDEFINED";}
}
void reject(const char* why) {
    blocked=true;
    ESP_LOGE("reliability","OTA_ROLLBACK reason=%s",why);
    const auto rc=esp_ota_mark_app_invalid_rollback_and_reboot();
    ESP_LOGE("reliability","OTA_ROLLBACK_FAILED rc=%s; maintenance required",esp_err_to_name(rc));
}
struct Job { char url[320]; unsigned char expected[32]; char cert[4096]; } job;
int nibble(char c) { if(c>='0'&&c<='9')return c-'0';if(c>='A'&&c<='F')return c-'A'+10;if(c>='a'&&c<='f')return c-'a'+10;return -1; }
constexpr unsigned chunk=4096;
static unsigned char buffer[chunk];
esp_err_t download() {
    const auto* part=esp_ota_get_next_update_partition(nullptr);
    const auto* running=esp_ota_get_running_partition();
    if(!part || !running || part->address==running->address) return ESP_ERR_INVALID_STATE;
    esp_http_client_config_t cfg{};
    cfg.url=job.url; cfg.cert_pem=job.cert[0]?job.cert:nullptr; cfg.timeout_ms=5000; cfg.disable_auto_redirect=true;
    auto client=esp_http_client_init(&cfg);
    if(!client) return ESP_ERR_NO_MEM;
    auto rc=esp_http_client_open(client,0);
    const auto length=rc==ESP_OK?esp_http_client_fetch_headers(client):-1;
    if(rc==ESP_OK && (esp_http_client_get_status_code(client)!=200 || length<int(sizeof(esp_image_header_t)) || length>part->size)) rc=ESP_ERR_INVALID_SIZE;
    esp_ota_handle_t ota{}; bool begun=false;
    mbedtls_sha256_context hash; mbedtls_sha256_init(&hash);
    if(mbedtls_sha256_starts(&hash,0)!=0) rc=ESP_FAIL;
    int64_t offset=0;
    const auto deadline=esp_timer_get_time()+180000000LL;
    while(rc==ESP_OK && offset<length) {
        if(esp_timer_get_time()>deadline) {rc=ESP_ERR_TIMEOUT;break;}
        const int want=(length-offset)<chunk ? int(length-offset) : int(chunk);
        int used=0;
        while(used<want) {
            int n=esp_http_client_read(client,reinterpret_cast<char*>(buffer)+used,want-used);
            if(n<=0 || esp_timer_get_time()>deadline) {rc=ESP_ERR_HTTP_INCOMPLETE_DATA;break;}
            used+=n;
        }
        if(rc!=ESP_OK) break;
        if(!begun) {
            esp_image_header_t header{}; std::memcpy(&header,buffer,sizeof(header));
            if(header.magic!=ESP_IMAGE_HEADER_MAGIC || header.chip_id!=ESP_CHIP_ID_ESP32S3) {rc=ESP_ERR_OTA_VALIDATE_FAILED;break;}
            rc=esp_ota_begin(part,OTA_WITH_SEQUENTIAL_WRITES,&ota); begun=rc==ESP_OK;
        }
        if(rc==ESP_OK && mbedtls_sha256_update(&hash,buffer,used)!=0) rc=ESP_FAIL;
        if(rc==ESP_OK) rc=esp_ota_write(ota,buffer,used);
        offset+=used;
    }
    unsigned char digest[32]{};
    if(rc==ESP_OK && (!esp_http_client_is_complete_data_received(client) || mbedtls_sha256_finish(&hash,digest)!=0 || std::memcmp(digest,job.expected,32))) rc=ESP_ERR_OTA_VALIDATE_FAILED;
    mbedtls_sha256_free(&hash);
    esp_http_client_close(client); esp_http_client_cleanup(client);
    if(begun) { if(rc==ESP_OK) rc=esp_ota_end(ota); else esp_ota_abort(ota); }
    if(rc==ESP_OK) rc=esp_ota_set_boot_partition(part);
    return rc;
}
void worker(void*) {
    ESP_LOGW("reliability","MAINTENANCE_OTA closing capture");
    esp_err_t rc=ESP_ERR_INVALID_STATE;
    if(hooks.request_stop && hooks.request_stop()) {
        const auto deadline=esp_timer_get_time()+120000000LL;
        while(!hooks.storage_closed() && esp_timer_get_time()<deadline) vTaskDelay(pdMS_TO_TICKS(100));
        rc=hooks.storage_closed()?download():ESP_ERR_TIMEOUT;
    }
    ESP_LOGW("reliability","OTA_WORKER result=%s",esp_err_to_name(rc));
    if(rc==ESP_OK) esp_restart();
    updating=false; vTaskDelete(nullptr);
}
}
void inspect_ota_on_boot() {
    boot_start=esp_timer_get_time();
    const auto* part=esp_ota_get_running_partition(); esp_ota_img_states_t state=ESP_OTA_IMG_UNDEFINED;
    const auto rc=part?esp_ota_get_state_partition(part,&state):ESP_ERR_INVALID_STATE;
    blocked=rc!=ESP_OK && rc!=ESP_ERR_NOT_FOUND;
    verifying=rc==ESP_OK && state==ESP_OTA_IMG_PENDING_VERIFY;
    ESP_LOGI("reliability","OTA_BOOT partition=%s state=%s rc=%s elf_sha256=%s",part?part->label:"unknown",state_name(state),esp_err_to_name(rc),active_hash());
    const auto reset=esp_reset_reason();
    if(verifying && (reset==ESP_RST_PANIC || reset==ESP_RST_INT_WDT || reset==ESP_RST_TASK_WDT || reset==ESP_RST_WDT || reset==ESP_RST_BROWNOUT)) reject("abnormal_reset");
}
bool network_allowed() { return !blocked && (!verifying || local_ready); }
bool pending() {return verifying && !blocked;}
void observe(Health h) {
    if(!pending()) return;
    h.identity=identity_readable();
    const auto d=gate.observe((esp_timer_get_time()-boot_start)/1000,false,h);
    if(d==Decision::wait) {if(gate.local_passed())local_ready=true; return;}
    if(d==Decision::valid) {
        if(esp_ota_mark_app_valid_cancel_rollback()==ESP_OK) { verifying=false; ESP_LOGI("reliability","OTA_VALID");return; }
        reject("mark_valid_failed");return;
    }
    constexpr const char* reasons[]={"wait","valid","reset","startup_aborted","identity","sensors","network","heap","stack","task_no_progress","budget","local_deadline"};
    reject(reasons[static_cast<unsigned>(d)]);
}
esp_err_t request_update(const Update& u) {
    if(verifying || blocked || !hooks.request_stop || !u.url || !u.sha256 || std::strlen(u.sha256)!=64 || std::strlen(u.url)>=sizeof(job.url)) return ESP_ERR_INVALID_STATE;
    const auto* current=esp_ota_get_running_partition();
    esp_ota_img_states_t state{};
    // A candidate must have a recorded valid predecessor. In particular an
    // untracked ota_0 selected from a blank otadata cannot be assumed valid.
    if(!current || esp_ota_get_state_partition(current,&state)!=ESP_OK || state!=ESP_OTA_IMG_VALID) return ESP_ERR_INVALID_STATE;
    bool tls=std::strncmp(u.url,"https://",8)==0;
    if((!tls && !private_http(u.url)) || (tls && (!u.cert_pem || !*u.cert_pem)) || (u.cert_pem && std::strlen(u.cert_pem)>=sizeof(job.cert)) || std::strpbrk(u.url,"@\r\n\t ")) return ESP_ERR_INVALID_ARG;
    bool free=false; if(!updating.compare_exchange_strong(free,true)) return ESP_ERR_INVALID_STATE;
    for(unsigned i=0;i<32;++i) {int a=nibble(u.sha256[2*i]),b=nibble(u.sha256[2*i+1]);if(a<0||b<0){updating=false;return ESP_ERR_INVALID_ARG;}job.expected[i]=a*16+b;}
    std::strcpy(job.url,u.url); std::strcpy(job.cert,u.cert_pem?u.cert_pem:"");
    if(xTaskCreatePinnedToCore(worker,"OtaWorkerTask",8192,nullptr,3,nullptr,0)!=pdPASS) {updating=false;return ESP_ERR_NO_MEM;}
    return ESP_OK;
}
} // namespace node::reliability
#else
#include "esp_core_dump.h"
#include "esp_task_wdt.h"
#include <cassert>
#include <cstdlib>
namespace {
// Exercise the dedicated task stack with real frames and context switches.
__attribute__((noinline)) unsigned stack_probe(unsigned depth) {
    volatile unsigned frame[64]{}; frame[depth%64]=depth;
    vTaskDelay(1);
    return depth==1024 ? frame[0] : stack_probe(depth+1)+frame[depth%64];
}
void inject(void* arg) {
    switch(reinterpret_cast<uintptr_t>(arg)) {
    case 1: { volatile uintptr_t target=0; *reinterpret_cast<volatile unsigned*>(target)=0; break; }
    case 2: __assert_func(__FILE__,__LINE__,__func__,"TEST_ONLY assertion"); break;
    case 3: { volatile auto result=stack_probe(1); (void)result; break; }
    case 4: if(esp_task_wdt_add(nullptr)==ESP_OK) { for(;;) asm volatile("nop"); } break;
    }
    vTaskDelete(nullptr);
}
}
#endif
namespace node::reliability {
namespace {
void dispatch(char* line) {
#ifdef CONFIG_NODE01_RELIABILITY_OTA
    if (std::strncmp(line, "ALARM ", 6) == 0) {
        if (hooks.alarm_command) hooks.alarm_command(line + 6);
        else ESP_LOGW("reliability", "ALARM_CMD_IGNORED no_handler");
        return;
    }
    if (std::strcmp(line, "GPIO PROBE STATUS") == 0) {
        ESP_LOGI("reliability", "GPIO_PROBE_STATUS buzzer_gpio=%d level=%d led_gpio=%d level=%d",
                 board::pin::buzzer, board::read_alarm_pin_level(board::pin::buzzer),
                 board::pin::siren_out, board::read_alarm_pin_level(board::pin::siren_out));
        return;
    }
    if (std::strcmp(line, "GPIO PROBE ALL HIZ") == 0) {
        const auto b_rc = board::set_alarm_pin_mode(board::pin::buzzer, board::AlarmPinMode::HighZ);
        const auto l_rc = board::set_alarm_pin_mode(board::pin::siren_out, board::AlarmPinMode::HighZ);
        ESP_LOGI("reliability", "GPIO_PROBE_ALL_HIZ buzzer_rc=%s buzzer_lvl=%d led_rc=%s led_lvl=%d",
                 esp_err_to_name(b_rc), board::read_alarm_pin_level(board::pin::buzzer),
                 esp_err_to_name(l_rc), board::read_alarm_pin_level(board::pin::siren_out));
        return;
    }
    struct ProbeCmd {
        const char* cmd;
        const char* pin_name;
        int gpio;
        board::AlarmPinMode mode;
        const char* mode_name;
    };
    static constexpr ProbeCmd probe_cmds[]{
        {"GPIO PROBE BUZZER HIGH", "buzzer", board::pin::buzzer, board::AlarmPinMode::DriveHigh, "HIGH"},
        {"GPIO PROBE BUZZER LOW", "buzzer", board::pin::buzzer, board::AlarmPinMode::DriveLow, "LOW"},
        {"GPIO PROBE BUZZER HIZ", "buzzer", board::pin::buzzer, board::AlarmPinMode::HighZ, "HIZ"},
        {"GPIO PROBE LED HIGH", "led", board::pin::siren_out, board::AlarmPinMode::DriveHigh, "HIGH"},
        {"GPIO PROBE LED LOW", "led", board::pin::siren_out, board::AlarmPinMode::DriveLow, "LOW"},
        {"GPIO PROBE LED HIZ", "led", board::pin::siren_out, board::AlarmPinMode::HighZ, "HIZ"},
    };
    for (const auto& entry : probe_cmds) {
        if (std::strcmp(line, entry.cmd) == 0) {
            const auto rc = board::set_alarm_pin_mode(entry.gpio, entry.mode);
            ESP_LOGI("reliability", "GPIO_PROBE pin=%s gpio=%d mode=%s rc=%s readback=%d",
                     entry.pin_name, entry.gpio, entry.mode_name, esp_err_to_name(rc),
                     board::read_alarm_pin_level(entry.gpio));
            return;
        }
    }
    if(std::strncmp(line,"OTA START ",10)!=0) return;
    char* url=line+10; char* sha=std::strchr(url,' '); if(!sha)return; *sha++=0;
    const auto rc=request_update({url,sha,nullptr}); ESP_LOGI("reliability","OTA_REQUEST rc=%s",esp_err_to_name(rc));
#else
    if(std::strcmp(line,"COREDUMP ERASE")==0) {ESP_LOGW("reliability","COREDUMP_ERASE rc=%s",esp_err_to_name(esp_core_dump_image_erase()));return;}
    const char* commands[]={"INJECT NULL_DEREF","INJECT ASSERT_FAIL","INJECT STACK_OVF","INJECT TWDT_HANG"};
    for(unsigned i=0;i<4;++i) if(std::strcmp(line,commands[i])==0) {
        if(xTaskCreatePinnedToCore(inject,"FaultFixture",3072,reinterpret_cast<void*>(uintptr_t(i+1)),2,nullptr,0)!=pdPASS) ESP_LOGE("reliability","INJECT_TASK_FAILED");
        return;
    }
#endif
}
void console(void*) {
    // SDK stdin is UART0; /dev/secondary is separately registered for USB
    // Serial/JTAG when CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG is enabled.
    const int flags = fcntl(STDIN_FILENO, F_GETFL, 0);
    const int primary = (flags >= 0 && fcntl(STDIN_FILENO, F_SETFL, flags | O_NONBLOCK) == 0) ? STDIN_FILENO : -1;
    const int secondary = open("/dev/secondary", O_RDONLY | O_NONBLOCK);
    ESP_LOGI("reliability", "RELIABILITY_CONSOLE primary_uart0=%d secondary_usb=%d", primary >= 0, secondary >= 0);
    if (primary < 0 && secondary < 0) {
        ESP_LOGE("reliability", "console unavailable");
        vTaskDelete(nullptr);
        return;
    }
    const int endpoints[2]{primary, secondary};
    char lines[2][420]{};
    size_t used[2]{};
    bool bad[2]{};
    for (;;) {
        for (unsigned ep = 0; ep < 2; ++ep) {
            if (endpoints[ep] < 0) continue;
            char c = 0;
            for (unsigned i = 0; i < 128 && read(endpoints[ep], &c, 1) == 1; ++i) {
                if (c == '\r' || c == '\n') {
                    if (!bad[ep] && used[ep]) {
                        lines[ep][used[ep]] = 0;
                        dispatch(lines[ep]);
                    }
                    used[ep] = 0;
                    bad[ep] = false;
                } else if (c < 32 || c > 126 || used[ep] >= sizeof(lines[ep]) - 1) {
                    bad[ep] = true;
                } else if (!bad[ep]) {
                    lines[ep][used[ep]++] = c;
                }
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
}
esp_err_t start_console(Hooks supplied) {
#ifdef CONFIG_NODE01_RELIABILITY_OTA
    hooks=supplied;
#else
    (void)supplied;
#endif
    return xTaskCreatePinnedToCore(console,"ReliabilityCLI",4096,nullptr,2,nullptr,0)==pdPASS?ESP_OK:ESP_ERR_NO_MEM;
}
}
#endif
