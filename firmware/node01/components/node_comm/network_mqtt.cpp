#include "node/network.hpp"
#include "node/board.hpp"
#ifdef CONFIG_NODE01_FIELD_GATEWAY
#include "field_credentials.generated.hpp"
#include "esp_mac.h"
#include "esp_netif_net_stack.h"
#include "lwip/dhcp.h"
#include "mbedtls/md.h"
#endif
#ifdef CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
#include "esp_crt_bundle.h"
#endif
#include "esp_log.h"
#include "esp_timer.h"
#include "nvs.h"
#include <cstdio>
#include <cstring>

namespace node::comm {
namespace {
constexpr const char* tag = "node_comm";
constexpr std::uint64_t connect_budget_us = 15'000'000;
constexpr std::uint64_t enqueue_budget_us = 10'000'000;
constexpr std::uint64_t retire_budget_us = 10'000'000;

class NvsBootCounter final : public BootCounterStore {
public:
    explicit NvsBootCounter(nvs_handle_t handle) : handle_(handle) {}
    bool load(protocol::Integer& out) override { return nvs_get_u64(handle_, "last_boot", &out) == ESP_OK; }
    bool commit(protocol::Integer value) override {
        return nvs_set_u64(handle_, "last_boot", value) == ESP_OK && nvs_commit(handle_) == ESP_OK;
    }
private:
    nvs_handle_t handle_;
};
}

esp_err_t Network::provision_mqtt() {
    nvs_handle_t settings = 0;
    auto error = nvs_open("node01_net", NVS_READONLY, &settings);
#ifdef CONFIG_NODE01_FIELD_GATEWAY
    std::uint8_t mac[6]{};
    const auto mac_error = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (mac_error != ESP_OK) {
        if (error == ESP_OK) nvs_close(settings);
        return mac_error;
    }
    char hardware[17];
    std::snprintf(hardware, sizeof(hardware), "N01-%02x%02x%02x%02x%02x%02x", MAC2STR(mac));
    if (error == ESP_OK) {
        auto optional_id = [&](const char* key, char* dest, std::size_t capacity) {
            const auto rc = nvs_get_str(settings, key, dest, &capacity);
            return rc == ESP_ERR_NVS_NOT_FOUND ? ESP_OK : rc;
        };
        error = optional_id("site", site_, sizeof(site_));
        if (error == ESP_OK) error = optional_id("device", device_, sizeof(device_));
        nvs_close(settings);
        if (error != ESP_OK) return error;
    } else if (error != ESP_ERR_NVS_NOT_FOUND) return error;
    if (!site_[0]) std::snprintf(site_, sizeof(site_), "NODE01-STAGE23-TEST");
    if (!device_[0]) std::snprintf(device_, sizeof(device_), "%s", hardware);
    auto valid_id = [](const char* id) {
        constexpr const char* alnum = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
        return id[0] && std::strchr(alnum, id[0]) && std::strspn(id,
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.") == std::strlen(id);
    };
    if (!valid_id(device_) || !valid_id(site_)) return ESP_ERR_INVALID_ARG;
    char message[112];
    const int n = std::snprintf(message, sizeof(message), "mqtt-id-v1/%s/%s", hardware, device_);
    unsigned char tag_bytes[32];
    const auto* sha = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (!sha || mbedtls_md_hmac(sha, reinterpret_cast<const unsigned char*>(field_profile::auth_key),
            sizeof(field_profile::auth_key) - 1, reinterpret_cast<const unsigned char*>(message), n, tag_bytes) != 0)
        return ESP_FAIL;
    char auth_tag[33];
    for (unsigned i = 0; i < 16; ++i) std::snprintf(auth_tag + i * 2, 3, "%02x", tag_bytes[i]);
    std::snprintf(field_client_id_, sizeof(field_client_id_), "%s.%s.%s", hardware, auth_tag, device_);
    ESP_LOGI(tag, "FIELD_DEVICE hardware=%s device=%s", hardware, device_);
    static_assert(sizeof(field_profile::user) <= sizeof(user_) && sizeof(field_profile::mqtt) <= sizeof(password_));
    std::memcpy(user_, field_profile::user, sizeof(field_profile::user));
    std::memcpy(password_, field_profile::mqtt, sizeof(field_profile::mqtt));
#else
    if (error != ESP_OK) return error;
    auto get = [&](const char* key, char* out, std::size_t capacity) {
        if (error == ESP_OK) error = nvs_get_str(settings, key, out, &capacity);
    };
    get("uri", uri_, sizeof(uri_));
    get("user", user_, sizeof(user_));
    get("pass", password_, sizeof(password_));
    get("site", site_, sizeof(site_));
    if (error == ESP_OK) {
        std::size_t dev_cap = sizeof(device_);
        const auto dev_err = nvs_get_str(settings, "device", device_, &dev_cap);
        if (dev_err == ESP_ERR_NVS_NOT_FOUND || (dev_err == ESP_OK && !device_[0])) {
            std::snprintf(device_, sizeof(device_), "%s", board::device_id);
        } else if (dev_err != ESP_OK) {
            error = dev_err;
        }
    }
    nvs_close(settings);
    if (error != ESP_OK) return error;
    if (!user_[0] || !password_[0] || !topic_segment(site_) || !topic_segment(device_)) return ESP_ERR_INVALID_ARG;
    tls_ = std::strncmp(uri_, "mqtts://", 8) == 0;
    if ((!tls_ && std::strncmp(uri_, "mqtt://", 7) != 0) || std::strchr(uri_, '@')) return ESP_ERR_INVALID_ARG;
#ifndef CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
    if (tls_) return ESP_ERR_NOT_SUPPORTED;
#endif
#endif
    const auto bytes = std::snprintf(topic_, sizeof(topic_), "zhifang/v2/%s/%s/telemetry", site_, device_);
    if (bytes < 0 || static_cast<unsigned>(bytes) >= sizeof(topic_)) return ESP_ERR_INVALID_SIZE;
    nvs_handle_t id_handle = 0;
    error = nvs_open("node01_id", NVS_READWRITE, &id_handle);
    bool allocated = false;
    if (error == ESP_OK) {
        NvsBootCounter counter(id_handle);
        allocated = identity_.start(counter, device_);
        nvs_close(id_handle);
    }
    if (!allocated) {
        ESP_LOGE(tag, "IDENTITY_BLOCKED: existing provisioned counter and commit required");
#ifndef CONFIG_NODE01_FIELD_GATEWAY
        return error == ESP_OK ? ESP_ERR_INVALID_STATE : error;
#endif
    }
#ifdef CONFIG_NODE01_FIELD_GATEWAY
    field_telemetry_ready_ = allocated; // Discovery and label pairing also work on an unprovisioned board.
#endif
    ESP_LOGI(tag, "MQTT_PROVISIONED topic=%s device=%s", topic_, device_);
    return ESP_OK;
}

bool Network::mqtt_up() const {
    const auto epoch = wifi_epoch_.load();
    return (epoch & ip_bit) && epoch == attempt_epoch_.load() && signal_.load() == Signal::Online;
}

void Network::begin_mqtt(std::uint64_t now, std::uint32_t epoch) {
    esp_mqtt_client_config_t config{};
#ifdef CONFIG_NODE01_FIELD_GATEWAY
    // A stand-alone Windows hotspot can supply a DHCP lease without a default route.
    struct Endpoint { esp_netif_t* iface; esp_ip4_addr_t address; } endpoint{netif_, {}};
    auto resolve = [](void* arg) -> esp_err_t {
        auto& dst = *static_cast<Endpoint*>(arg);
        auto* iface = static_cast<struct netif*>(esp_netif_get_netif_impl(dst.iface));
        if (!iface || !netif_is_up(iface)) return ESP_ERR_INVALID_STATE;
        dst.address.addr = ip4_addr_get_u32(netif_ip4_gw(iface));
        if (!dst.address.addr) {
            const auto* lease = netif_dhcp_data(iface);
            if (lease && IP_IS_V4(&lease->server_ip_addr))
                dst.address.addr = ip4_addr_get_u32(ip_2_ip4(&lease->server_ip_addr));
        }
        return dst.address.addr ? ESP_OK : ESP_ERR_NOT_FOUND;
    };
    if (esp_netif_tcpip_exec(resolve, &endpoint) != ESP_OK) {
        mqtt_retry_.failed(now);
        return;
    }
    std::snprintf(uri_, sizeof(uri_), "mqtt://" IPSTR ":1883", IP2STR(&endpoint.address));
    config.credentials.client_id = field_client_id_;
#else
    config.credentials.client_id = device_;
#endif
    config.broker.address.uri = uri_;
    config.credentials.username = user_;
    config.credentials.authentication.password = password_;
    config.session.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
    config.network.disable_auto_reconnect = true;
    config.network.timeout_ms = 5000;
    config.buffer.size = 2048;
    config.buffer.out_size = 2048;
    config.outbox.limit = 8192;
    config.task.stack_size = 6144;
#ifdef CONFIG_MBEDTLS_CERTIFICATE_BUNDLE
    if (tls_) config.broker.verification.crt_bundle_attach = esp_crt_bundle_attach;
#endif
    mqtt_ = esp_mqtt_client_init(&config);
    if (!mqtt_) {
        ESP_LOGE(tag, "MQTT_INIT failed");
        mqtt_retry_.failed(now);
        return;
    }
    sdk_task_entered_ = false;
    attempt_epoch_ = epoch;
    connect_deadline_ = now + connect_budget_us;
    callback_client_ = mqtt_;
    signal_ = Signal::Connecting;
    auto error = esp_mqtt_client_register_event(mqtt_, MQTT_EVENT_ANY, mqtt_event, this);
    if (error == ESP_OK) error = esp_mqtt_client_start(mqtt_);
    if (error != ESP_OK) {
        // In the pinned SDK a failed start does not create a task.
        ESP_LOGW(tag, "MQTT_START %s", esp_err_to_name(error));
        retire_mqtt(now, "START_REJECTED");
        post_work(Work::Retire);
    }
}

void Network::mqtt_event(void* arg, esp_event_base_t, std::int32_t id, void* data) {
    auto& self = *static_cast<Network*>(arg);
    const auto* event = static_cast<esp_mqtt_event_t*>(data);
    if (!event || !event->client || event->client != self.callback_client_.load()) return;

    // On ESP-IDF 5.5.3 these events dispatch from the client task after run
    // is set. A returned start() alone does not prove the task has entered.
    if (id != MQTT_EVENT_BEFORE_CONNECT && id != MQTT_EVENT_CONNECTED &&
        id != MQTT_EVENT_DISCONNECTED && id != MQTT_EVENT_ERROR) return;
    self.sdk_task_entered_ = true;
    if (id == MQTT_EVENT_CONNECTED) {
        if (self.wifi_epoch_.load() != self.attempt_epoch_.load() ||
            static_cast<std::uint64_t>(esp_timer_get_time()) >= self.connect_deadline_) return;
        auto expected = Signal::Connecting;
        self.signal_.compare_exchange_strong(expected, Signal::Online);
    } else if (id == MQTT_EVENT_ERROR || id == MQTT_EVENT_DISCONNECTED) {
        auto previous = self.signal_.load();
        while ((previous == Signal::Connecting || previous == Signal::Online) &&
               !self.signal_.compare_exchange_weak(previous, Signal::Failed)) {}
    }
}

void Network::post_work(Work job) {
    work_ = job;
    xTaskNotifyGive(worker_);
}

void Network::mqtt_worker(void* arg) {
    auto& self = *static_cast<Network*>(arg);
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY); // Idle worker, no owner waits for it.
        const auto job = self.work_.load();
        if (job == Work::Enqueue) {
            self.enqueue_result_ = self.mqtt_up()
                ? esp_mqtt_client_enqueue(self.mqtt_, self.topic_, self.payload_, self.payload_bytes_, 0, 0, true)
                : -1;
            self.work_ = Work::EnqueueDone;
        } else if (job == Work::Retire) {
            // For a successful start we only get here after observing task
            // entry. Stop must succeed before destroy or context reuse.
            auto result = self.sdk_task_entered_ ? esp_mqtt_client_stop(self.mqtt_) : ESP_OK;
            if (result == ESP_OK) result = esp_mqtt_client_destroy(self.mqtt_);
            self.work_ = result == ESP_OK ? Work::RetireDone : Work::RetireFailed;
        }
    }
}

void Network::retire_mqtt(std::uint64_t now, const char* reason) {
    signal_ = Signal::Inactive;
    retiring_ = true;
    retire_deadline_reported_ = false;
    retire_deadline_ = now + retire_budget_us;
    online_observed_ = false;
    mqtt_retry_.failed(now);
    ESP_LOGW(tag, "MQTT_RETIRE reason=%s", reason);
}

void Network::poll_retirement(std::uint64_t now) {
    const auto work = work_.load();
    if (work == Work::RetireDone) {
        callback_client_ = nullptr;
        mqtt_ = nullptr;
        work_ = Work::Idle;
        retiring_ = false;
        ESP_LOGI(tag, "MQTT_RETIRED");
        return;
    }
    if (!retire_deadline_reported_ && (work == Work::RetireFailed || now >= retire_deadline_)) {
        retire_deadline_reported_ = true;
        const char* reason = work == Work::RetireFailed ? "SDK_FAILED" :
                             work == Work::Enqueue ? "ENQUEUE_WAIT" :
                             work == Work::Retire ? "SDK_STOP_OR_DESTROY_WAIT" : "TASK_ENTRY_UNPROVEN";
        ESP_LOGE(tag, "MQTT_RETIRE_QUARANTINED reason=%s; client retained, no replacement", reason);
    }
    if (work == Work::Idle && sdk_task_entered_) post_work(Work::Retire);
}

void Network::poll_mqtt(const sampling::SensorSnapshot& sensors, bool sd_ok, std::uint64_t now) {
    if (work_ == Work::EnqueueDone) {
        if (enqueue_result_ < 0) {
            ++rejected_;
            ESP_LOGW(tag, "MQTT_ENQUEUE rejected=%d", enqueue_result_);
        } else {
            ++enqueued_; // Local enqueue only.
        }
        work_ = Work::Idle;
    }
    if (retiring_) {
        poll_retirement(now);
        return;
    }
    const auto epoch = wifi_epoch_.load();
    if (!mqtt_) {
        if ((epoch & ip_bit) && mqtt_retry_.due(now)) begin_mqtt(now, epoch);
        return;
    }
    const auto signal = signal_.load();
    const char* retire_reason = nullptr;
    if (!(epoch & ip_bit) || epoch != attempt_epoch_) retire_reason = "WIFI_EPOCH_CHANGED";
    else if (signal == Signal::Failed) retire_reason = "MQTT_TERMINAL_EVENT";
    else if (signal == Signal::Connecting && now >= connect_deadline_) retire_reason = "CONNECT_DEADLINE";
    else if (work_ == Work::Enqueue && now >= enqueue_deadline_) retire_reason = "ENQUEUE_DEADLINE";
    if (retire_reason) {
        retire_mqtt(now, retire_reason);
        poll_retirement(now);
        return;
    }
    if (signal != Signal::Online) return;
    if (!online_observed_) {
        online_observed_ = true;
        mqtt_retry_.connected();
        ESP_LOGI(tag, "MQTT_CONNECTED; broker receipt unverified");
    }
#ifdef CONFIG_NODE01_FIELD_GATEWAY
    if (!field_telemetry_ready_) return;
#endif
    if (work_ != Work::Idle || now < next_publish_ || !mqtt_up()) return;
    next_publish_ = now + 1'000'000;
    auto draft = make_draft(sensors, now);
    draft.site_id = site_;
    draft.identity = identity_.next_original();
    draft.system.wifi_up = wifi_up();
    draft.system.mqtt_up = mqtt_up();
    draft.system.sd_ok = sd_ok;
    const auto encoded = serializer_.encode(draft, payload_, sizeof(payload_));
    if (encoded.status != protocol::SerializeStatus::Encoded || !mqtt_up()) {
        ++rejected_;
        return;
    }
    payload_bytes_ = static_cast<int>(encoded.bytes_written);
    enqueue_deadline_ = now + enqueue_budget_us;
    post_work(Work::Enqueue);
}
}
