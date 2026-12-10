#include "sdkconfig.h"
#include "node/runtime.hpp"
#include "node/runtime_config.hpp"
#include "node/runtime_policy.hpp"
#include "node/sandbox_wetting.hpp"
#include "node/sandbox_tilt.hpp"
#include "node/sandbox_alarm_output.hpp"
#include "node/acquisition_policy.hpp"
#include "node/deferred_imu_notice.hpp"
#include "node/logic.hpp"
#include "node/ports.hpp"
#include "node/board.hpp"
#include "node/i2c_bus.hpp"
#include "node/tft_st7735.hpp"
#include "node/timeout_budget.hpp"
#include "node/acquisition.hpp"
#include "node/imu_irq_policy.hpp"
#if defined(CONFIG_NODE01_TOE_STATUS_TRACE) || defined(CONFIG_NODE01_DIAG_TOE_BENCH)
#include "node/toe_status_trace.hpp"
#endif
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
#include "node/toe_bench_protocol.hpp"
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
#include "node/bench_bus_observation.hpp"
#include <new>
#endif
#include "driver/pulse_cnt.h"
#include "esp_random.h"
#include <cstdio>
#include <fcntl.h>
#include <unistd.h>
#endif
#include "node/diagnostic_log.hpp"
#include "node/storage_recovery.hpp"
#include "node/storage_pressure.hpp"
#include "node/storage_latency.hpp"
#include "node/i2c_lock_trace.hpp"
#include "esp_heap_caps.h"
#include "node/sd_card.hpp"
#include "driver/sdspi_host.h"
#include "node/network.hpp"
#include "esp_app_desc.h"
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
#include "node/i2c_finite_trace.hpp"
#include "node/i2c_trace_output.hpp"
#endif
#include <cerrno>
#include <array>
#include <atomic>
#include <cinttypes>
#include <type_traits>
#include <limits>
#include <new>
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
#include "node/experiment_control.hpp"
#include "node/experiment_metadata.hpp"
#include "esp_random.h"
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#endif
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_system.h"
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
#include "esp_random.h"
#endif
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#ifdef CONFIG_NODE01_TOE_BENCH_SD
#include "node/sd_bench_pattern.hpp"
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
#include "driver/sdspi_host.h"
#endif
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "node/reliability.hpp"

namespace node::runtime {
namespace {
using config::TaskId;
constexpr unsigned count = static_cast<unsigned>(TaskId::Count);
constexpr EventBits_t runtime_ready = 1U << 9;
constexpr EventBits_t slow_initialized = 1U << 10, capture_ready = 1U << 11;
constexpr EventBits_t imu_initialized = 1U << 12, startup_aborted = 1U << 13;
constexpr EventBits_t private_runtime_bits = runtime_ready | slow_initialized | capture_ready | imu_initialized | startup_aborted;
constexpr std::uint32_t producer_imu = 1U, producer_slow = 2U;
constexpr std::uint32_t producer_mask = config::sensors_enabled ? producer_imu | producer_slow : producer_imu;
constexpr const char* tag = "node_runtime";
EventGroupHandle_t events = nullptr;
SemaphoreHandle_t i2c_mutex = nullptr;
QueueHandle_t alarm_queue = nullptr;
QueueHandle_t storage_queue = nullptr;
StaticQueue_t storage_queue_control;
std::uint8_t* storage_queue_payload = nullptr;
using StorageSyncJournal = std::array<sampling::AcquisitionRecord, config::storage_flush_rows>;
StorageSyncJournal* storage_sync_journal = nullptr;
drivers::I2cBus sensor_bus;
drivers::DualIcm42688 imus(sensor_bus);
drivers::SoilAds1115 adc(sensor_bus);
std::array<std::atomic<std::uint32_t>, 2> imu_valid{}, imu_failed{}, imu_no_data{}, imu_max_gap_us{};
std::array<std::atomic<std::uint32_t>, 3> soil_valid{}, soil_failed{};
std::atomic<std::uint32_t> storage_queue_drops{0}, acquisition_exhausted{0}, imu_deadline_misses{0};
std::atomic<std::uint32_t> records_produced{0}, records_enqueued{0}, records_dequeued{0}, storage_internal_drops{0}, storage_queue_peak{0};
std::atomic<std::uint32_t> records_storage_disabled{0};
std::atomic<std::uint32_t> storage_service_yields{0}, storage_service_sleep_us{0}, storage_catchup_grants{0};
std::atomic<std::uint32_t> imu_tick_no_delay{0}, imu_boundary_hits{0}, imu_cycle_over_budget{0};
std::atomic<std::uint32_t> imu_cycle_max_us{0}, imu_start_period_max_us{0};
std::array<std::atomic<std::uint32_t>, 2> imu_read_max_us{};
std::array<drivers::ImuDiagnostic, 2> imu_diagnostic_observation{}; // ImuTask writes under snapshot_lock
struct IrqObservation {
    std::uint32_t edges = 0, startup_edges = 0, capture_edges = 0, suppressed_unarmed = 0;
    std::uint32_t notify_claims = 0, notify_coalesced = 0;
    std::uint64_t last_edge_us = 0;
    bool enabled = false;
};
portMUX_TYPE irq_lock = portMUX_INITIALIZER_UNLOCKED;
std::array<IrqObservation, 2> imu_irqs{};
std::array<drivers::ImuIrqGate, 2> imu_irq_gates{}; // protected by irq_lock, including in ISR
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
drivers::toe_trace::Trace toe_status_trace;
bool toe_trace_armed = false; // irq_lock. The experiment is single-use per boot.
std::uint64_t toe_start_request_us = 0; // snapshot_lock
std::uint64_t toe_previous_edge_us = 0, toe_previous_valid_us = 0;
char toe_read_origin = 'A'; // ImuTask only
#endif
bool imu_irqs_ready = false, gpio_service_owned = false;
std::array<std::atomic<std::uint32_t>, 2> imu_irq_services{}, imu_irq_empty{}, imu_irq_fallbacks{}, imu_irq_coalesced{};
// ImuTask is the sole writer; Health prints the first observations using the existing snapshot lock.
// No synchronous UART in the post-BEGIN sensor service loop.
std::array<policy::DeferredImuNotice, 2> imu_first_fallback{}, imu_first_read_error{};
std::atomic<std::uint32_t> imu_event_wakes{0};
std::array<std::atomic<std::uint32_t>, 2> imu_irq_consumed{}, imu_irq_stale{}, imu_irq_deferred{};
std::atomic<std::uint32_t> i2c_busy_us{0}, i2c_max_transfer_us{0};
std::atomic<std::uint32_t> i2c_lock_wait_us{0}, i2c_lock_wait_max_us{0};
#ifdef CONFIG_NODE01_RELIABILITY_OTA
std::atomic<bool> telemetry_enqueued{false};
#endif
std::array<TaskHandle_t, count> handles{};
std::array<std::atomic<std::uint32_t>, count> progress{};
std::atomic<std::uint32_t> queue_overflows{0}, i2c_errors{0}, i2c_timeouts{0};
std::atomic<std::uint32_t> risk_deadline_misses{0};
portMUX_TYPE snapshot_lock = portMUX_INITIALIZER_UNLOCKED;
struct ImuNoticeCritical {
    void lock() { portENTER_CRITICAL(&snapshot_lock); }
    void unlock() { portEXIT_CRITICAL(&snapshot_lock); }
} imu_notice_critical;
struct SnapshotMutex {
    portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
    void lock() { portENTER_CRITICAL(&mux); }
    void unlock() { portEXIT_CRITICAL(&mux); }
};
policy::SnapshotStore<SnapshotMutex> sensor_store;
policy::DiagnosticSequence<SnapshotMutex> acquisition_sequence;
policy::CaptureWindow capture_window(config::capture_seconds); // protected by snapshot_lock
struct StorageObservation {
    storage::RecoveryStats stats{};
    bool active = false, pending = false, verifying = false, finished = false;
    std::array<storage::LogTiming, static_cast<unsigned>(storage::LogPhase::Count)> phases{};
} storage_observation;
enum class StorageIo : unsigned { Recover, Open, Append, Flush, Close, VerifyChunk, QueueWait, Count };
struct IoTiming { std::uint64_t calls = 0, failures = 0, total_us = 0; std::uint32_t max_us = 0; };
struct StorageIoObservation {
    std::array<IoTiming, static_cast<unsigned>(StorageIo::Count)> timing{};
    StorageIo in_flight = StorageIo::Count;
    std::uint64_t started_us = 0;
    StorageIo last_long_operation = StorageIo::Count;
    std::uint64_t last_long_started_us = 0, last_long_finished_us = 0, last_long_wall_us = 0, long_calls = 0;
} storage_io;
policy::StoragePressure storage_pressure(config::storage_pressure_high_rows, config::storage_pressure_low_rows); // snapshot_lock
// Separate diagnostic locks never surround SDK, FILE, Take/Give or UART.
portMUX_TYPE storage_trace_lock = portMUX_INITIALIZER_UNLOCKED;
policy::StorageLatency storage_latency;
portMUX_TYPE i2c_trace_lock = portMUX_INITIALIZER_UNLOCKED;
policy::I2cLockTrace i2c_lock_trace;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
#include "i2c_diagnostic_runtime.inc"
#endif
risk_runtime::Snapshot risk_state{};
bool started = false; // app_main is sole lifecycle owner
std::array<std::atomic<startup::InitState>, 2> imu_startup{{startup::InitState::Pending, startup::InitState::Pending}};
std::atomic<startup::InitState> slow_startup{startup::InitState::Pending};
std::atomic<bool> startup_failure_reported{false};
std::atomic<std::uint32_t> startup_parked{0};
enum class StartupStage : unsigned { Top, Toe, Ads, SdMount, SdOpen, Count };
struct StartupTiming { std::uint64_t begin_us = 0, end_us = 0; int result = ESP_ERR_INVALID_STATE; };
std::array<StartupTiming, static_cast<unsigned>(StartupStage::Count)> startup_timing{}; // snapshot_lock
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
#include "experiment_runtime.inc"
#endif
void startup_phase_begin(StartupStage stage) {
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL(&snapshot_lock);
    auto& phase = startup_timing[static_cast<unsigned>(stage)];
    if (!phase.begin_us) phase.begin_us = now;
    portEXIT_CRITICAL(&snapshot_lock);
}
void startup_phase_end(StartupStage stage, int result) {
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL(&snapshot_lock);
    auto& phase = startup_timing[static_cast<unsigned>(stage)];
    if (!phase.end_us) { phase.end_us = now; phase.result = result; }
    portEXIT_CRITICAL(&snapshot_lock);
}
void print_startup_timing() {
    std::array<StartupTiming, static_cast<unsigned>(StartupStage::Count)> copy;
    portENTER_CRITICAL(&snapshot_lock); copy = startup_timing; portEXIT_CRITICAL(&snapshot_lock);
    constexpr const char* names[]{"IMU_TOP", "IMU_TOE", "ADS", "SD_MOUNT", "SD_OPEN"};
    for (unsigned i = 0; i < copy.size(); ++i)
        ESP_LOGI(tag, "STARTUP_PHASE name=%s first_begin_us=%" PRIu64 " first_end_us=%" PRIu64 " result=%d; zero time=NOT_ATTEMPTED, wall includes preemption",
            names[i], copy[i].begin_us, copy[i].end_us, copy[i].result);
}
void abort_startup(const char* reason) {
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    portENTER_CRITICAL(&snapshot_lock); experiment_session.fail(); portEXIT_CRITICAL(&snapshot_lock);
    if (!startup_failure_reported.load()) ESP_LOGE(tag,"EXPERIMENT_INIT_FAILED reason=%s",reason);
#endif
    xEventGroupSetBits(events, startup_aborted); // sticky, never cleared by a waiter
    if (!startup_failure_reported.exchange(true))
        ESP_LOGE(tag, "CAPTURE_START_BLOCKED reason=%s actual_us=%" PRIu64 "; no epoch/no records promised; await storage cleanup status",
            reason, static_cast<std::uint64_t>(esp_timer_get_time()));
}
[[noreturn]] void park_startup(TaskId task, const char* reason) {
    startup_parked.fetch_or(1U << static_cast<unsigned>(task));
    ESP_LOGW(tag, "STARTUP_TASK_PARKED task=%s reason=%s; explicit terminal startup state",
        config::tasks[static_cast<unsigned>(task)].name, reason);
    for (;;) vTaskDelay(pdMS_TO_TICKS(1000)); // keep handle valid; no retry or acquisition
}
bool wait_startup_stage(EventBits_t done, const char* reason) {
    const auto bits = xEventGroupWaitBits(events, done | startup_aborted, pdFALSE, pdFALSE,
        drivers::timing::guarded_wait_ticks(config::startup_timeout_ms, configTICK_RATE_HZ));
    if (bits & startup_aborted) return false;
    if (!(bits & done)) { abort_startup(reason); return false; }
    return true;
}
static_assert(std::is_trivially_copyable_v<risk_runtime::Snapshot>);
constexpr unsigned index(TaskId id) { return static_cast<unsigned>(id); }
void mark_progress(TaskId id) { progress[index(id)].fetch_add(1, std::memory_order_relaxed); }
void await_start() { xEventGroupWaitBits(events, runtime_ready, pdFALSE, pdTRUE, portMAX_DELAY); }
std::uint64_t uptime_ms() { return static_cast<std::uint64_t>(esp_timer_get_time()) / 1000; }
policy::CaptureObservation capture_observation() {
    portENTER_CRITICAL(&snapshot_lock);
    const auto value = capture_window.observation();
    portEXIT_CRITICAL(&snapshot_lock); return value;
}
bool capture_should_stop() {
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL(&snapshot_lock);
    const bool stop = capture_window.poll(now);
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    const bool first = stop && experiment_session.stop(now,experiment::Reason::TimeLimit);
#endif
    portEXIT_CRITICAL(&snapshot_lock);
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    if (first) experiment_stop_log(now,experiment::Reason::TimeLimit);
#endif
    return stop;
}
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
static_assert(config::capture_seconds==toe_bench::window_seconds && config::imu_drdy_enabled);
IrqObservation irq_observation(unsigned site);
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
constexpr EventBits_t bench_queue_done=1U<<17;
std::atomic<unsigned> bench_readab_request{0};
std::atomic<bool> bench_readab_done{false};
std::atomic<std::size_t> bench_verify_subread{storage::IncrementalVerifier::read_quantum};
std::atomic<bool> bench_open_request{false};
std::atomic<bool> bench_file_ready_atomic{false};
std::atomic<unsigned> bench_wrstress_request{0};
std::atomic<bool> bench_wrstress_done{false};
void enqueue_record(sampling::AcquisitionRecord&);
void acknowledge_producer_stop(std::uint32_t);
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
#include "toe_ads_bench.inc"
#endif
#if defined(CONFIG_NODE01_TOE_BENCH_SD) && !defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
#include "toe_sd_bench.inc"
#endif
#include "toe_bench_runtime.inc"
#endif
template<class Prepare> bool begin_capture(Prepare prepare) {
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
    if constexpr (config::toe_bench_ads_enabled) {
        if (!wait_startup_stage(slow_initialized, "ADS_PREFLIGHT_NOT_COMPLETED") ||
            slow_startup.load()!=startup::InitState::Ready) return bench_fail("ADS_PREFLIGHT",ESP_ERR_INVALID_STATE);
    }
#if defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
    const auto ready=xEventGroupWaitBits(events,event::SD_OK | startup_aborted,pdFALSE,pdFALSE,
                                        pdMS_TO_TICKS(config::startup_timeout_ms));
    if (!(ready & event::SD_OK) || (ready & startup_aborted)) return bench_fail("QUEUE_SD_STARTUP",ESP_ERR_INVALID_STATE);
#elif defined(CONFIG_NODE01_TOE_BENCH_SD)
    if (!(xEventGroupWaitBits(events,bench_sd_ready,pdFALSE,pdTRUE,pdMS_TO_TICKS(5000)) & bench_sd_ready) ||
        bench_sd_mount_result!=ESP_OK) return bench_fail("SD_MOUNT_GATE",ESP_ERR_INVALID_STATE);
#endif
    if (!wait_bench_start(imu_startup[0].load()==startup::InitState::Ready &&
                          imu_startup[1].load()==startup::InitState::Ready)) return false;
#else
    // Fix the previous fail-open timeout: no capture epoch or producer release
    // without SD mount+open. Failure cleanup stays with the StorageTask owner.
    bool storage_ready = !config::storage_enabled;
    if constexpr (config::storage_enabled) {
        const auto ready = xEventGroupWaitBits(events, event::SD_OK | startup_aborted, pdFALSE, pdFALSE,
            drivers::timing::guarded_wait_ticks(config::startup_timeout_ms, configTICK_RATE_HZ));
        storage_ready = (ready & event::SD_OK) != 0;
        if (!storage_ready) {
            if constexpr (config::storage_required_for_capture) {
                abort_startup("SD_NOT_READY"); print_startup_timing(); return false;
            } else if ((ready & startup_aborted) != 0) {
                print_startup_timing(); return false;
            } else {
                ESP_LOGW(tag, "SD_STARTUP_DEGRADED timeout_ms=%u; continuing live sensor acquisition and MQTT telemetry with sd_ok=false while StorageTask retries in background",
                    config::startup_timeout_ms);
            }
        }
    }
    const auto gate = startup::capture_gate(config::startup_plan, config::sensors_enabled,
        config::storage_enabled, config::storage_required_for_capture,
        imu_startup[0].load(), imu_startup[1].load(), slow_startup.load(), storage_ready);
    if (!startup::may_begin_capture(gate, (xEventGroupGetBits(events) & startup_aborted) != 0)) {
        abort_startup("PREREQUISITE_NOT_READY"); print_startup_timing(); return false;
    }
    print_startup_timing(); // only after initialization, never between TOP/TOE
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    const auto console_wait_begin = esp_timer_get_time();
    while (!experiment_console_initialized.load() && esp_timer_get_time()-console_wait_begin < 5000000) vTaskDelay(1);
    if (!experiment_console_ok.load()) { abort_startup("CONSOLE_INPUT_UNAVAILABLE"); return false; }
    portENTER_CRITICAL(&snapshot_lock);
    const bool armed = experiment_session.ready(gate == startup::Gate::Proceed,storage_ready,experiment_console_ok.load());
    portEXIT_CRITICAL(&snapshot_lock);
    if (!armed) { abort_startup("EXPERIMENT_READY_FAILED"); return false; }
    ESP_LOGW(tag,"EXPERIMENT_READY id=%s csv=%s range_s=30..300 calibration=NOT_READY; zero sensor rows until EXP START, reserved CSV header only",experiment_id,experiment_csv);
    while (experiment_observation().state == experiment::State::Ready) vTaskDelay(pdMS_TO_TICKS(100));
    const auto start_wait_begin = esp_timer_get_time();
    while (experiment_observation().state == experiment::State::StartPending && !experiment_start_storage_ok.load() &&
            esp_timer_get_time()-start_wait_begin < 5000000) vTaskDelay(1);
    const auto selected = experiment_observation();
    if (selected.state != experiment::State::StartPending || !experiment_start_storage_ok.load()) { abort_startup("EXPERIMENT_STORAGE_START_NOT_VERIFIED"); return false; }
#endif
#endif // dedicated TOE bench skips formal startup/SD gate
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
    portENTER_CRITICAL(&irq_lock);
    toe_trace_armed = true;
    portEXIT_CRITICAL(&irq_lock);
#endif
    prepare(); // e.g. clear stale DRDY/arm only ready sites BEFORE the capture epoch
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    for (unsigned i = 0; i < 2; ++i) if (imus.diagnostic(static_cast<sampling::ImuSite>(i)).drdy_arm_error != ESP_OK) {
        portENTER_CRITICAL(&irq_lock); for (auto& irq : imu_irq_gates) irq.stop(); portEXIT_CRITICAL(&irq_lock);
        for (int pin : {board::pin::imu_top_int1,board::pin::imu_toe_int1}) gpio_intr_disable(static_cast<gpio_num_t>(pin));
        abort_startup("IMU_STARTUP_STATUS_CLEAR_FAILED"); return false;
    }
#endif
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
    if (bench_arm_result[0]!=ESP_OK || bench_arm_result[1]!=ESP_OK ||
        !snapshot_bench_counters(bench_begin)) {
        portENTER_CRITICAL(&irq_lock);
        bench_armed=false;
        for (auto& gate : imu_irq_gates) gate.stop();
        portEXIT_CRITICAL(&irq_lock);
        for (auto pin : bench_pins) gpio_intr_disable(pin);
        return bench_fail("ARM_OR_PCNT_BEGIN",ESP_FAIL);
    }
#endif
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL(&snapshot_lock);
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    capture_window.configure_before_begin(selected.seconds);
    experiment_session.begin(now);
#endif
    capture_window.begin(now);
    portEXIT_CRITICAL(&snapshot_lock);
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    const unsigned actual_seconds = selected.seconds;
#else
    constexpr unsigned actual_seconds = config::capture_seconds;
#endif
    ESP_LOGW(tag, "CAPTURE_BEGIN monotonic_us=%" PRIu64 " duration_s=%u source=%s; pre-start warmup is outside capture; no durability claim",
        now, actual_seconds, diagnostic::source(config::diagnostic_mode));
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
    finite_locked([&]{finite_i2c_trace.begin(now);});
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
    bench_bus_active = true;
#endif
    xEventGroupSetBits(events, capture_ready);
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
    ESP_LOGW(tag,"TOE_BENCH_BEGIN boot=%s start_us=%" PRIu64 " window_s=%u",bench_id,now,toe_bench::window_seconds);
#endif
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    ESP_LOGW(tag,"EXPERIMENT_BEGIN id=%s monotonic_us=%" PRIu64 " requested_seconds=%u calibration=NOT_READY; UART operator latency not hardware sync",experiment_id,now,selected.seconds);
#endif
    return true;
}
bool begin_capture() { return begin_capture([] {}); }
void acknowledge_producer_stop(std::uint32_t bit) {
    portENTER_CRITICAL(&snapshot_lock);
    capture_window.producer_done(bit);
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    experiment_producers_done_us = esp_timer_get_time();
#endif
    portEXIT_CRITICAL(&snapshot_lock);
    ESP_LOGW(tag, "CAPTURE_PRODUCER_STOP bit=%lu actual_us=%" PRIu64 "; no further records from this producer",
        static_cast<unsigned long>(bit), static_cast<std::uint64_t>(esp_timer_get_time()));
}
void producer_stopped(std::uint32_t bit) {
    acknowledge_producer_stop(bit);
    for (;;) vTaskDelay(pdMS_TO_TICKS(1000)); // keep handle valid for Health stack diagnostics
}
IrqObservation irq_observation(unsigned site) {
    portENTER_CRITICAL(&irq_lock);
    auto copy = imu_irqs[site];
    copy.enabled = imu_irq_gates[site].may_notify();
    copy.startup_edges = imu_irq_gates[site].startup_edges();
    copy.capture_edges = imu_irq_gates[site].capture_edges(copy.edges);
    portEXIT_CRITICAL(&irq_lock); return copy;
}
void cleanup_imu_irqs() {
    portENTER_CRITICAL(&irq_lock);
    for (auto& gate : imu_irq_gates) gate.stop();
    portEXIT_CRITICAL(&irq_lock);
    for (int pin : {board::pin::imu_top_int1, board::pin::imu_toe_int1}) {
        gpio_intr_disable(static_cast<gpio_num_t>(pin));
        if (imu_irqs_ready) gpio_isr_handler_remove(static_cast<gpio_num_t>(pin));
    }
    imu_irqs_ready = false;
    if (gpio_service_owned) { gpio_uninstall_isr_service(); gpio_service_owned = false; }
}
esp_err_t setup_imu_irqs() {
    gpio_config_t pins{};
    pins.pin_bit_mask = (1ULL << board::pin::imu_top_int1) | (1ULL << board::pin::imu_toe_int1);
    // GPIO handler installation must not arm either sensor before its init,
    // register readback and pre-capture INT_STATUS clearing have succeeded.
    pins.mode = GPIO_MODE_INPUT; pins.intr_type = GPIO_INTR_DISABLE;
    pins.pull_up_en = GPIO_PULLUP_DISABLE; pins.pull_down_en = GPIO_PULLDOWN_DISABLE;
    auto result = gpio_config(&pins);
    if (result != ESP_OK) return result;
    result = gpio_install_isr_service(0); // SDK-managed ISR; callback never accesses I2C/SD
    if (result == ESP_OK) gpio_service_owned = true;
    else if (result != ESP_ERR_INVALID_STATE) return result;
    result = gpio_isr_handler_add(static_cast<gpio_num_t>(board::pin::imu_top_int1), imu_notify_from_isr, nullptr);
    if (result == ESP_OK) result = gpio_isr_handler_add(static_cast<gpio_num_t>(board::pin::imu_toe_int1),
        imu_notify_from_isr, reinterpret_cast<void*>(std::uintptr_t{1}));
    for (int pin : {board::pin::imu_top_int1, board::pin::imu_toe_int1})
        gpio_intr_disable(static_cast<gpio_num_t>(pin)); // handler_add may enable the GPIO mask
    if (result != ESP_OK) {
        gpio_isr_handler_remove(static_cast<gpio_num_t>(board::pin::imu_top_int1));
        gpio_isr_handler_remove(static_cast<gpio_num_t>(board::pin::imu_toe_int1));
        cleanup_imu_irqs(); return result;
    }
    imu_irqs_ready = true; return ESP_OK;
}
void set_observed(EventBits_t bit, bool ok) {
    if (ok) xEventGroupSetBits(events, bit); else xEventGroupClearBits(events, bit);
}
void update_max(std::atomic<std::uint32_t>& target, std::uint32_t value) {
    auto old = target.load();
    while (old < value && !target.compare_exchange_weak(old, value)) {}
}
std::uint32_t bounded_us(std::uint64_t value) {
    return value > UINT32_MAX ? UINT32_MAX : static_cast<std::uint32_t>(value);
}
policy::IoSpan begin_io(StorageIo operation) {
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    const auto depth = uxQueueMessagesWaiting(storage_queue);
    portENTER_CRITICAL(&storage_trace_lock);
    const auto span = storage_latency.begin(static_cast<unsigned>(operation), now, depth, storage_catchup_grants.load());
    portEXIT_CRITICAL(&storage_trace_lock);
    portENTER_CRITICAL(&snapshot_lock);
    storage_io.in_flight = operation; storage_io.started_us = now;
    portEXIT_CRITICAL(&snapshot_lock);
    return span;
}
void end_io(StorageIo operation, bool success, const policy::IoSpan& span, policy::StoragePhaseDelta phases = {}) {
    const auto finished_us = static_cast<std::uint64_t>(esp_timer_get_time());
    const auto elapsed = finished_us - span.started_us;
    const auto depth = uxQueueMessagesWaiting(storage_queue);
    const auto priority = elapsed >= config::storage_long_io_us ? uxTaskPriorityGet(nullptr) : 0;
    const auto core = static_cast<unsigned>(xPortGetCoreID());
    portENTER_CRITICAL(&storage_trace_lock);
    storage_latency.end(span, finished_us, depth, success, phases, priority, core);
    portEXIT_CRITICAL(&storage_trace_lock);
    portENTER_CRITICAL(&snapshot_lock);
    auto& value = storage_io.timing[static_cast<unsigned>(operation)];
    ++value.calls; if (!success) ++value.failures;
    value.total_us += elapsed;
    if (elapsed > value.max_us) value.max_us = bounded_us(elapsed);
    if (operation != StorageIo::QueueWait && elapsed >= config::storage_long_io_us) {
        ++storage_io.long_calls; storage_io.last_long_operation = operation;
        storage_io.last_long_started_us = span.started_us; storage_io.last_long_finished_us = finished_us;
        storage_io.last_long_wall_us = elapsed;
    }
    // recover() calls open_next(): restore the inclusive outer context instead
    // of clearing it while recovery is still executing/logging.
    storage_io.in_flight = static_cast<StorageIo>(span.previous_operation);
    storage_io.started_us = span.previous_started_us;
    portEXIT_CRITICAL(&snapshot_lock);
}
void observe_storage_queue(UBaseType_t depth, bool dropped, bool has_index, std::uint64_t acquisition_index = 0) {
    policy::StorageQueueSample sample;
    sample.acquisition_index = acquisition_index;
    sample.depth = depth; sample.dropped = dropped; sample.has_index = has_index;
    // Fixed-size bookkeeping only; no UART, SD, allocation or waiting here.
    portENTER_CRITICAL(&snapshot_lock);
    sample.observed_us = esp_timer_get_time(); // serialize diagnostic clock with state transitions
    sample.io_operation = static_cast<unsigned>(storage_io.in_flight);
    sample.io_started_us = storage_io.in_flight == StorageIo::Count ? 0 : storage_io.started_us;
    storage_pressure.observe(sample);
    portEXIT_CRITICAL(&snapshot_lock);
}
void enqueue_record(sampling::AcquisitionRecord& record) {
    records_produced.fetch_add(1);
    if constexpr (!config::storage_enabled) {
        records_storage_disabled.fetch_add(1); // TEST_ONLY intentional suppression, not a queue overflow
        return;
    }
    const auto result = policy::enqueue_record(record, acquisition_sequence, [](const auto& value) {
        return xQueueSend(storage_queue, &value, 0) == pdTRUE;
    });
    if (result == policy::QueueResult::Accepted) {
        records_enqueued.fetch_add(1);
        const auto depth = uxQueueMessagesWaiting(storage_queue);
        update_max(storage_queue_peak, depth);
        observe_storage_queue(depth, false, true, record.acquisition_index);
    }
    if (result == policy::QueueResult::QueueFull) {
        storage_queue_drops.fetch_add(1); update_max(storage_queue_peak, config::storage_queue_length);
        observe_storage_queue(uxQueueMessagesWaiting(storage_queue), true, true, record.acquisition_index);
    }
    if (result == policy::QueueResult::IndexExhausted) acquisition_exhausted.fetch_add(1);
}

void imu_task(void*) {
    await_start();
    std::array<bool, 2> initialized{};
    for (unsigned i = 0; i < 2; ++i) {
        const auto stage = i ? StartupStage::Toe : StartupStage::Top;
        constexpr unsigned kImuStartupMaxAttempts = 3;
        esp_err_t e = ESP_FAIL;
        startup_phase_begin(stage);
        for (unsigned attempt = 1; attempt <= kImuStartupMaxAttempts; ++attempt) {
            e = imus.initialize(static_cast<sampling::ImuSite>(i), drivers::imu_odr_hz, imu_irqs_ready);
            startup_phase_end(stage, e);
            if (e == ESP_OK || attempt == kImuStartupMaxAttempts) break;
            ESP_LOGW(tag, "IMU_%s_INIT_RETRY attempt=%u/%u rc=%s; resetting I2C bus",
                i ? "TOE" : "TOP", attempt, kImuStartupMaxAttempts, esp_err_to_name(e));
            const auto reset_err = sensor_bus.reset_bus();
            if (reset_err != ESP_OK) {
                ESP_LOGW(tag, "IMU_%s_BUS_RESET rc=%s", i ? "TOE" : "TOP", esp_err_to_name(reset_err));
            }
            vTaskDelay(pdMS_TO_TICKS(20));
        }
        initialized[i] = e == ESP_OK;
        imu_startup[i] = initialized[i] ? startup::InitState::Ready : startup::InitState::Failed;
        portENTER_CRITICAL(&irq_lock);
        imu_irq_gates[i].initialized(initialized[i]);
        portEXIT_CRITICAL(&irq_lock);
        const auto& init_diagnostic = imus.diagnostic(static_cast<sampling::ImuSite>(i));
        portENTER_CRITICAL(&snapshot_lock);
        imu_diagnostic_observation[i] = init_diagnostic;
        portEXIT_CRITICAL(&snapshot_lock);
        ESP_LOGI(tag, "IMU_%s_INIT %s addr=0x%02x WHO_AM_I_expected=0x47 odr=%uHz FS=16g/2000dps i2c_profile=TDK_12.3 init_cause=%s bank_restore=%s",
            i ? "TOE" : "TOP", esp_err_to_name(e),
            i ? board::bus::imu_toe_address : board::bus::imu_top_address, drivers::imu_odr_hz,
            esp_err_to_name(init_diagnostic.init_error), esp_err_to_name(init_diagnostic.bank_restore_error));
        const auto& rb = init_diagnostic.init_readback;
        ESP_LOGI(tag, "IMU_READBACK site=%s complete=%d drdy=%d gyro=0x%02x accel=0x%02x pwr=0x%02x clk=0x%02x int=0x%02x clear=0x%02x async=0x%02x source=0x%02x",
            i ? "TOE" : "TOP", rb.complete, rb.drdy_requested, rb.gyro_config0, rb.accel_config0,
            rb.pwr_mgmt0, rb.intf_config1, rb.int_config, rb.int_config0, rb.int_config1, rb.int_source0);
    }
    // Publish completion before waiting for ADS/SD; B must never form an
    // IMU->SD->ADS->IMU wait cycle. Per-device success is stored separately.
    xEventGroupSetBits(events, imu_initialized);
    if constexpr (config::startup_plan == startup::Plan::ImuFirst) {
        if (startup::slow_gate(config::startup_plan, imu_startup[0].load(), imu_startup[1].load()) != startup::Gate::Proceed)
            abort_startup("IMU_INIT_FAILED");
    }
    // Emit the extra UART evidence only AFTER both original init sequences:
    // do not insert a long trace print between TOP and TOE initialization.
    for (unsigned i = 0; i < 2; ++i) {
        // Fixed startup-only evidence; no extra I2C request, retry or capture
        // record. Trace data stays in the driver, out of 100Hz/Health copies.
        const auto& trace = imus.initialization_diagnostic(static_cast<sampling::ImuSite>(i));
        ESP_LOGI(tag, "IMU_INIT_TRACE site=%s phase=%s transfers=%lu who_observed=%d actual_who=0x%02x first_failure=%d bank_restore_attempted=%d; actual_who meaningful only if observed",
            i ? "TOE" : "TOP", drivers::imu_init_phase_name(trace.phase), static_cast<unsigned long>(trace.transfers),
            trace.who_observed, trace.actual_who, trace.first_failure_present, trace.bank_restore_attempted);
        auto print_init_access = [&](const char* label, const drivers::ImuInitAccess& access) {
            ESP_LOGI(tag, "%s site=%s phase=%s op=%c reg=0x%02x len=%u value=0x%02x value_observed=%d validation_error=%d error=%d start_us=%" PRIu64 " end_us=%" PRIu64 "; W value=requested, failed R has no observed value; RegisterBus boundary",
                label, i ? "TOE" : "TOP", drivers::imu_init_phase_name(access.phase), access.operation, access.reg,
                static_cast<unsigned>(access.length), access.value, access.value_observed, access.validation_error,
                access.error, access.started_us, access.finished_us);
        };
        for (unsigned entry = 0; entry < trace.critical_size; ++entry)
            print_init_access("IMU_INIT_ACCESS", trace.critical[entry]);
        if (trace.first_failure_present) print_init_access("IMU_INIT_FIRST_FAILURE", trace.first_failure);
    }
#ifndef CONFIG_NODE01_DIAG_TOE_BENCH
    if (!wait_startup_stage(slow_initialized, "ADS_INIT_NOT_COMPLETED")) {
        print_startup_timing(); park_startup(TaskId::Imu, "PREREQUISITE_BLOCKED");
    }
#endif
    const bool capture_started = begin_capture([&] {
        for (unsigned i = 0; i < 2; ++i) {
            const auto site = static_cast<sampling::ImuSite>(i);
            const auto pin = static_cast<gpio_num_t>(i ? board::pin::imu_toe_int1 : board::pin::imu_top_int1);
            auto armed = ESP_ERR_INVALID_STATE;
            if (imu_irqs_ready && initialized[i]) {
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
                bench_arm_us[i]=esp_timer_get_time();
#endif
                armed = imus.prepare_drdy(site);
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
                append_bench_status(i);
#endif
                if (armed == ESP_OK) {
                    portENTER_CRITICAL(&irq_lock);
                    imu_irq_gates[i].arm_result(true);
                    portEXIT_CRITICAL(&irq_lock);
                    armed = gpio_set_intr_type(pin, GPIO_INTR_POSEDGE);
                    if (armed == ESP_OK) armed = gpio_intr_enable(pin);
                }
                if (armed != ESP_OK) {
                    gpio_intr_disable(pin);
                    portENTER_CRITICAL(&irq_lock);
                    imu_irq_gates[i].arm_result(false);
                    portEXIT_CRITICAL(&irq_lock);
                }
            }
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
            bench_arm_result[i]=armed;
            bench_arm_end_us[i]=esp_timer_get_time();
#endif
            portENTER_CRITICAL(&snapshot_lock);
            imu_diagnostic_observation[i] = imus.diagnostic(site);
            portEXIT_CRITICAL(&snapshot_lock);
            const auto& d = imus.diagnostic(site);
            if (imu_irqs_ready)
                ESP_LOGW(tag, "IMU_IRQ_ARM site=%s init_ok=%d result=%s startup_status_seen=%d status=0x%02x; failed sites stay IRQ-disabled with explicit 100Hz Error/polling diagnostics",
                    i ? "TOE" : "TOP", initialized[i], esp_err_to_name(armed),
                    d.startup_status_observed, d.startup_status);
        }
        // A startup notification is not a capture sample. Keep lifetime edge
        // evidence, but do not amplify an unready device or include warmup
        // edges in the capture coalescence/rate window.
        xTaskNotifyStateClear(nullptr);
        ulTaskNotifyValueClear(nullptr, 3U);
        portENTER_CRITICAL(&irq_lock);
        for (unsigned i = 0; i < 2; ++i) imu_irq_gates[i].begin_capture(imu_irqs[i].edges);
        portEXIT_CRITICAL(&irq_lock);
    });
    if (!capture_started) park_startup(TaskId::Imu, "CAPTURE_START_BLOCKED");
    std::array<std::uint64_t, 2> last_valid{};
    std::array<sampling::ImuSample, 2> staged{};
    std::array<policy::EdgeCursor, 2> edge_cursor{};
    for (unsigned i = 0; i < 2; ++i) edge_cursor[i].consume(irq_observation(i).startup_edges);
    std::array<policy::IrqFallback, 2> fallback_policy{};
    auto read_site = [&](unsigned i, bool from_irq) {
        const auto site = static_cast<sampling::ImuSite>(i);
        sampling::AcquisitionRecord record;
        record.channel = i; record.attempted_uptime_us = esp_timer_get_time();
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
        if (i == 1) {
            portENTER_CRITICAL(&irq_lock);
            toe_previous_edge_us = imu_irqs[i].last_edge_us;
            portEXIT_CRITICAL(&irq_lock);
            toe_previous_valid_us = last_valid[i];
            toe_read_origin = from_irq ? 'I' : 'P';
        }
#endif
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
        portENTER_CRITICAL(&irq_lock);
        bench_last_edge_us=imu_irqs[i].last_edge_us;
        portEXIT_CRITICAL(&irq_lock);
        bench_last_valid_us=last_valid[i];
        bench_origin=from_irq ? 'I' : 'P';
#endif
        const auto result = imus.read(site, record.imu);
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
        append_bench_status(i);
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
        bench_note_imu(i, result, record.imu.acquired_uptime_us, last_valid[i]);
#endif
        portENTER_CRITICAL(&snapshot_lock);
        imu_diagnostic_observation[i] = imus.diagnostic(site);
        portEXIT_CRITICAL(&snapshot_lock);
        update_max(imu_read_max_us[i], bounded_us(esp_timer_get_time() - record.attempted_uptime_us));
        if (result == PortStatus::Unavailable) {
            imu_no_data[i].fetch_add(1);
            if (from_irq) imu_irq_empty[i].fetch_add(1);
            if (record.attempted_uptime_us - last_valid[i] > config::imu_liveness_us) staged[i] = {};
            return; // a notification/edge is never promoted to an invented sample
        }
        record.error = imus.diagnostic(site).error;
        if (result == PortStatus::Ready) {
            record.imu_raw = imus.diagnostic(site).raw;
            const auto now = *record.imu.acquired_uptime_us;
            if (last_valid[i]) update_max(imu_max_gap_us[i], bounded_us(now - last_valid[i]));
            last_valid[i] = now; imu_valid[i].fetch_add(1);
        } else if (imu_failed[i].fetch_add(1) == 0) {
            imu_first_read_error[i].record(imu_notice_critical, record.attempted_uptime_us, record.error, initialized[i]);
        }
        staged[i] = record.imu; enqueue_record(record);
    };
    TickType_t last_wake = xTaskGetTickCount();
    std::uint64_t previous_start = 0;
    for (;;) {
        if (capture_should_stop()) {
            portENTER_CRITICAL(&irq_lock);
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
            toe_trace_armed = false; // freeze before any pending GPIO callback or exporter
#endif
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
            bench_armed=false;
#endif
            for (auto& gate : imu_irq_gates) gate.stop();
            portEXIT_CRITICAL(&irq_lock);
            for (int pin : {board::pin::imu_top_int1, board::pin::imu_toe_int1})
                if (imu_irqs_ready) gpio_intr_disable(static_cast<gpio_num_t>(pin));
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
            finish_bench();
#else
            producer_stopped(producer_imu);
#endif
        }
        const auto cycle_start = static_cast<std::uint64_t>(esp_timer_get_time());
        if (previous_start) update_max(imu_start_period_max_us, bounded_us(cycle_start - previous_start));
        previous_start = cycle_start;
        std::uint64_t notification_wait_us = 0;
        policy::ImuFrameBudget frame_budget;
        if (imu_irqs_ready) {
            std::uint32_t irq_mask = 0;
            portENTER_CRITICAL(&irq_lock);
            for (unsigned i = 0; i < 2; ++i) {
                imu_irq_gates[i].begin_service_frame();
                if (initialized[i] && imu_irq_gates[i].may_notify()) irq_mask |= 1U << i;
            }
            portEXIT_CRITICAL(&irq_lock);
            auto service_irq = [&](unsigned i) {
                if (capture_should_stop()) return;
                const auto irq = irq_observation(i);
                if (!irq.enabled || !initialized[i]) return;
                if (!frame_budget.may_read(i)) {
                    imu_irq_deferred[i].fetch_add(1); // cursor retains edges for next frame
                    return;
                }
                const auto delta = edge_cursor[i].consume(irq.edges);
                if (!delta) { imu_irq_stale[i].fetch_add(1); return; }
                frame_budget.claim(i);
                imu_irq_consumed[i].fetch_add(delta);
                fallback_policy[i].observed_edge();
                if (delta > 1) imu_irq_coalesced[i].fetch_add(delta - 1);
                imu_irq_services[i].fetch_add(1); read_site(i, true);
            };
            // A latched DRDY may have arrived after last frame's read and been
            // notification-coalesced. It need not produce another physical edge.
            // Preserve that raw pending hint across frames, then check real status.
            for (unsigned i = 0; i < 2; ++i)
                if ((irq_mask & (1U << i)) && edge_cursor[i].pending(irq_observation(i).edges)) service_irq(i);
            const TickType_t due = last_wake + pdMS_TO_TICKS(config::imu_period_ms);
            for (;;) {
                const auto left = policy::remaining_ticks(xTaskGetTickCount(), due);
                if (!left || !frame_budget.awaiting(irq_mask) || capture_should_stop()) break;
                std::uint32_t bits = 0;
                const auto wait_start = static_cast<std::uint64_t>(esp_timer_get_time());
                const auto notified = xTaskNotifyWait(0, 3U, &bits, left);
                notification_wait_us += esp_timer_get_time() - wait_start;
                if (notified != pdTRUE) break;
                imu_event_wakes.fetch_add(1);
                for (unsigned i = 0; i < 2; ++i) if (bits & (1U << i)) service_irq(i);
            }
            // Missing/miswired INT1 cannot silently masquerade as a working
            // event path. Poll the latest real status after an explicit age
            // timeout; no duplicated values or reconstructed timestamps.
            const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
            for (unsigned i = 0; i < 2; ++i) if (!capture_should_stop() && frame_budget.may_read(i) &&
                    fallback_policy[i].poll_needed(now, last_valid[i], config::imu_irq_fallback_age_us)) {
                if (imu_irq_fallbacks[i].fetch_add(1) == 0)
                    imu_first_fallback[i].record(imu_notice_critical, esp_timer_get_time(), ESP_OK, initialized[i]);
                frame_budget.claim(i); // fallback and IRQ share the one-attempt quota
                read_site(i, false);
            }
        } else for (unsigned i = 0; i < 2 && !capture_should_stop(); ++i) read_site(i, false);
        publish_imus(staged); // both sites committed together, preserving their actual times
        for (unsigned i = 0; i < 2; ++i)
            set_observed(i ? event::IMU_TOE_OK : event::IMU_TOP_OK, staged[i].validity == sampling::Validity::Valid);
        mark_progress(TaskId::Imu);
        const auto work_us = static_cast<std::uint64_t>(esp_timer_get_time()) - cycle_start - notification_wait_us;
        update_max(imu_cycle_max_us, bounded_us(work_us));
        if (work_us > config::imu_period_ms * 1000ULL) imu_cycle_over_budget.fetch_add(1);
        const bool delayed = xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(config::imu_period_ms)) == pdTRUE;
        if (!delayed) imu_tick_no_delay.fetch_add(1); // raw SDK return, not synonymous with a deadline miss
        const auto outcome = policy::period_outcome(delayed, last_wake, xTaskGetTickCount());
        if (outcome == policy::PeriodOutcome::Boundary) imu_boundary_hits.fetch_add(1);
        if (outcome == policy::PeriodOutcome::Late) {
            imu_deadline_misses.fetch_add(1);
            vTaskDelay(1);
            policy::rebase_after_yield(last_wake, xTaskGetTickCount());
        }
    }
}
void storage_test_producer(void*) {
    await_start();
    if (!begin_capture()) park_startup(TaskId::Imu, "CAPTURE_START_BLOCKED");
    ESP_LOGW(tag, "STORAGE_TEST source=SYNTHETIC TEST_ONLY target_records_per_s=206; no sensor I/O, no algorithm input");
    TickType_t last_wake = xTaskGetTickCount();
    std::uint32_t cycle = 0;
    for (;;) {
        if (capture_should_stop()) producer_stopped(producer_imu);
        for (unsigned channel = 0; channel < 2; ++channel) {
            sampling::AcquisitionRecord record;
            record.channel = channel;
            record.attempted_uptime_us = esp_timer_get_time();
            record.imu.validity = sampling::Validity::Valid; // SYNTHETIC, never a real observation
            record.imu.acquired_uptime_us = record.attempted_uptime_us;
            // Nonzero, wide numeric fields avoid an artificially cheap all-zero
            // CSV load. These deterministic values are NOT physical sensor data.
            for (unsigned axis = 0; axis < 6; ++axis)
                record.imu_raw[axis] = static_cast<std::int16_t>((axis % 2 ? -1 : 1) *
                    static_cast<int>(12000 + (cycle + axis * 97) % 16000));
            for (unsigned axis = 0; axis < 3; ++axis) {
                record.imu.acceleration_mps2[axis] = record.imu_raw[axis] * drivers::standard_gravity / drivers::accel_lsb_per_g;
                record.imu.angular_rate_dps[axis] = record.imu_raw[axis + 3] / drivers::gyro_lsb_per_dps;
            }
            enqueue_record(record);
        }
        for (unsigned channel = 0; channel < diagnostic::probe_soil_records(cycle); ++channel) {
            sampling::AcquisitionRecord record;
            record.kind = sampling::RecordKind::Soil;
            record.channel = channel;
            record.attempted_uptime_us = esp_timer_get_time();
            record.soil.validity = sampling::Validity::Valid; // SYNTHETIC, file header marks every segment
            record.soil.acquired_uptime_us = record.attempted_uptime_us;
            record.soil.raw = static_cast<std::int16_t>(15000 + cycle % 16000);
            enqueue_record(record);
        }
        ++cycle;
        mark_progress(TaskId::Imu); // same task slot; logs explicitly label synthetic timing
        const bool delayed = xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(config::imu_period_ms)) == pdTRUE;
        if (policy::period_outcome(delayed, last_wake, xTaskGetTickCount()) == policy::PeriodOutcome::Late) {
            imu_deadline_misses.fetch_add(1);
            vTaskDelay(1); policy::rebase_after_yield(last_wake, xTaskGetTickCount());
        }
    }
}
void slow_task(void*) {
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
    bench_ads_task();
#else
    await_start();
    if constexpr (config::startup_plan == startup::Plan::ImuFirst) {
        if (!wait_startup_stage(imu_initialized, "IMU_INIT_NOT_COMPLETED") ||
            startup::slow_gate(config::startup_plan, imu_startup[0].load(), imu_startup[1].load()) != startup::Gate::Proceed) {
            abort_startup("IMU_PREREQUISITE_FAILED"); park_startup(TaskId::SlowSensor, "IMU_PREREQUISITE_FAILED");
        }
    }
    constexpr unsigned kAdsStartupMaxAttempts = 3;
    esp_err_t init = ESP_FAIL;
    startup_phase_begin(StartupStage::Ads);
    for (unsigned attempt = 1; attempt <= kAdsStartupMaxAttempts; ++attempt) {
        init = adc.initialize();
        startup_phase_end(StartupStage::Ads, init);
        if (init == ESP_OK || attempt == kAdsStartupMaxAttempts) break;
        ESP_LOGW(tag, "ADS1115_INIT_RETRY attempt=%u/%u rc=%s; resetting I2C bus",
            attempt, kAdsStartupMaxAttempts, esp_err_to_name(init));
        const auto reset_err = sensor_bus.reset_bus();
        if (reset_err != ESP_OK) {
            ESP_LOGW(tag, "ADS1115_BUS_RESET rc=%s", esp_err_to_name(reset_err));
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
    slow_startup = init == ESP_OK ? startup::InitState::Ready : startup::InitState::Failed;
    ESP_LOGI(tag, "ADS1115_INIT %s PGA=+/-%umV SPS=%u calibration=TODO_CALIBRATION",
        esp_err_to_name(init), drivers::ads_pga_mv, drivers::ads_sps);
    xEventGroupSetBits(events, slow_initialized);
    if constexpr (config::startup_plan == startup::Plan::ImuFirst)
        if (init != ESP_OK) abort_startup("ADS_INIT_FAILED");
    const auto released = xEventGroupWaitBits(events, capture_ready | startup_aborted, pdFALSE, pdFALSE, portMAX_DELAY);
    if (released & startup_aborted) park_startup(TaskId::SlowSensor, "CAPTURE_START_BLOCKED");
    TickType_t last_wake = xTaskGetTickCount();
    auto next_init_us = static_cast<std::uint64_t>(esp_timer_get_time()) + config::sensor_retry_ms * 1000ULL;
    for (;;) {
        if (capture_should_stop()) producer_stopped(producer_slow);
        if (adc.status() != PortStatus::Ready && static_cast<std::uint64_t>(esp_timer_get_time()) >= next_init_us) {
            const auto error = adc.initialize();
            ESP_LOGW(tag, "ADS1115_REINIT %s", esp_err_to_name(error));
            next_init_us = esp_timer_get_time() + config::sensor_retry_ms * 1000ULL;
        }
        bool all_ok = true;
        std::array<sampling::SoilSample, 3> staged{};
        for (unsigned channel = 0; channel < 3; ++channel) {
            if (capture_should_stop()) break; // complete an in-flight conversion, never start a new one after cutoff
            sampling::AcquisitionRecord record;
            record.kind = sampling::RecordKind::Soil;
            record.channel = channel;
            record.attempted_uptime_us = esp_timer_get_time();
            const bool initialized = adc.status() == PortStatus::Ready;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
            finite_ads_begin(channel);
#endif
            auto state = initialized ? adc.start_conversion(channel) : PortStatus::Error;
            const char* failure_stage = initialized ? "start_conversion" : "init_unready";
            if (state == PortStatus::Ready) {
                failure_stage = "poll_or_result"; // API error can be bus/lock, not just ADC deadline
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
                finite_ads_stage=2;
#endif
                const auto conversion = policy::wait_conversion(adc, record.soil,
                    drivers::ads_conversion_timeout_us, config::ads_max_polls,
                    [] { return static_cast<std::uint64_t>(esp_timer_get_time()); }, [] { vTaskDelay(1); });
                state = conversion.status;
                if (conversion.timed_out) { failure_stage = "conversion_deadline"; adc.cancel_conversion(ESP_ERR_TIMEOUT); }
            }
            if (state != PortStatus::Ready) {
                record.soil = {}; record.soil.validity = sampling::Validity::Error;
                all_ok = false;
                if (soil_failed[channel].fetch_add(1) == 0)
                    ESP_LOGE(tag, "SOIL_READ channel=%u stage=%s error=%s", channel,
                        failure_stage,
                        esp_err_to_name(initialized ? adc.last_error() : adc.last_init_error()));
            } else soil_valid[channel].fetch_add(1);
            record.error = initialized ? adc.last_error() : adc.last_init_error();
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
            finite_ads_end(record.error,state);
#endif
            staged[channel] = record.soil;
            enqueue_record(record);
        }
        publish_soils(staged); // three-channel sweep is a logical group, not simultaneous acquisition
        set_observed(event::SOIL_OK, all_ok);
        mark_progress(TaskId::SlowSensor);
        const bool delayed = xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(config::soil_period_ms)) == pdTRUE;
        if (policy::period_outcome(delayed, last_wake, xTaskGetTickCount()) == policy::PeriodOutcome::Late) {
            vTaskDelay(1); policy::rebase_after_yield(last_wake, xTaskGetTickCount());
        }
    }
#endif
}
void risk_task(void*) {
    await_start();
    TickType_t last_wake = xTaskGetTickCount();
    risk_runtime::Snapshot last_enqueued{};
    bool have_enqueued = false;
    for (;;) {
        const auto result = risk_runtime::evaluate(features::evaluate(sensor_snapshot()));
        portENTER_CRITICAL(&snapshot_lock);
        risk_state = result;
        portEXIT_CRITICAL(&snapshot_lock);
        if (!have_enqueued || !risk_runtime::same_state(result, last_enqueued)) {
            if (xQueueSend(alarm_queue, &result, 0) == pdTRUE) {
                last_enqueued = result;
                have_enqueued = true;
            } else {
                queue_overflows.fetch_add(1, std::memory_order_relaxed);
                // Retry unchanged state next cycle, never block Risk on Alarm/network.
                // Critical-event retention must be tested before real Risk is enabled.
            }
        }
        mark_progress(TaskId::Risk);
        const bool delayed = xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(config::risk_period_ms)) == pdTRUE;
        if (policy::period_outcome(delayed, last_wake, xTaskGetTickCount()) == policy::PeriodOutcome::Late) {
            risk_deadline_misses.fetch_add(1, std::memory_order_relaxed);
            vTaskDelay(1); // no CPU burst while trying to catch up missed 20 Hz deadlines
            policy::rebase_after_yield(last_wake, xTaskGetTickCount());
        }
    }
}
enum class LocalAlarmCmd : std::uint8_t {
    None = 0,
    Status,
    TestOn,
    TestWarn,
    TestFault,
    Ack,
    Clear,
    Rezero,
    AutoOn,
    AutoOff,
};
std::atomic<std::uint8_t> pending_alarm_cmd{static_cast<std::uint8_t>(LocalAlarmCmd::None)};

void handle_alarm_command(const char* subcmd) {
    if (!subcmd) return;
    struct CmdMap { const char* text; LocalAlarmCmd cmd; };
    static constexpr CmdMap map[]{
        {"STATUS", LocalAlarmCmd::Status},
        {"ON", LocalAlarmCmd::TestOn},
        {"TEST", LocalAlarmCmd::TestOn},
        {"WARN", LocalAlarmCmd::TestWarn},
        {"FAULT", LocalAlarmCmd::TestFault},
        {"ACK", LocalAlarmCmd::Ack},
        {"OFF", LocalAlarmCmd::Clear},
        {"CLEAR", LocalAlarmCmd::Clear},
        {"REZERO", LocalAlarmCmd::Rezero},
        {"AUTO ON", LocalAlarmCmd::AutoOn},
        {"AUTO OFF", LocalAlarmCmd::AutoOff},
    };
    for (const auto& m : map) {
        if (std::strcmp(subcmd, m.text) == 0) {
            pending_alarm_cmd.store(static_cast<std::uint8_t>(m.cmd), std::memory_order_release);
            return;
        }
    }
    ESP_LOGW(tag, "ALARM_CMD_UNKNOWN cmd=%s; valid: STATUS|TEST|WARN|FAULT|ON|ACK|CLEAR|OFF|REZERO|AUTO ON|AUTO OFF", subcmd);
}

struct LocalAlarmReport {
    std::uint8_t state = 0;   // 0=NORMAL, 1=WARNING, 2=DANGER, 3=ACKED, 4=FAULT
    std::uint8_t reason = 0;  // 0=NONE, 1=TILT, 2=SOIL_WET, 3=MANUAL, 4=SENSOR_FAULT
    bool led = false;
    bool buzzer = false;
    bool acked = false;
    bool auto_enabled = true;
    std::uint32_t fault_mask = 0; // bit0=TOP, bit1=TOE, bit2..4=SOIL0..2
    float tilt_deg[2]{};
    std::uint8_t tilt_valid_mask = 0;
    std::uint8_t sandbox_sources = 0;
    bool alarm_collecting_baseline = false;
    float soil_wet[3]{};
    std::uint32_t seq = 0;
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
    comm::field_alarm::Token buzzer_episode{};
#endif
};
LocalAlarmReport local_alarm_report{}; // protected by snapshot_lock

#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
comm::field_alarm::Token pending_field_mute{}; // protected by snapshot_lock
void receive_field_mute(const comm::field_alarm::Token& token) {
    portENTER_CRITICAL(&snapshot_lock);
    if (token == local_alarm_report.buzzer_episode) pending_field_mute = token;
    portEXIT_CRITICAL(&snapshot_lock);
}
#endif

const char* alarm_state_name(std::uint8_t s) {
    switch (s) {
    case 1: return "WARNING";
    case 2: return "DANGER";
    case 3: return "ACKED";
    case 4: return "FAULT";
    default: return "NORMAL";
    }
}

const char* alarm_reason_name(std::uint8_t r) {
    switch (r) {
    case 1: return "TILT";
    case 2: return "SOIL_WET";
    case 3: return "MANUAL";
    case 4: return "SENSOR_FAULT";
    default: return "NONE";
    }
}

// Read the published sweep only. TFT and sandbox outputs never initiate I2C.
sandbox_wetting::Sweep wetting_samples(const sampling::SensorSnapshot& snap,
                                      std::uint64_t now_us, std::uint64_t earliest_us = 0) {
    sandbox_wetting::Sweep result{};
    for (unsigned channel = 0; channel < result.size(); ++channel) {
        const auto& sample = snap.soil[channel];
        if (sample.validity == sampling::Validity::Valid && sample.raw && *sample.raw >= 5000 &&
            sample.acquired_uptime_us && *sample.acquired_uptime_us >= earliest_us &&
            policy::fresh(sample.acquired_uptime_us, now_us, config::soil_liveness_us)) {
            result[channel] = sandbox_wetting::relative_index(channel, *sample.raw);
        }
    }
    return result;
}

#if defined(CONFIG_NODE01_SANDBOX_WETTING_DEMO) || defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
class SandboxAlarmMonitor {
public:
    sandbox_tilt::Alarm update(const sampling::SensorSnapshot& snap, std::uint64_t started_us,
                               std::uint64_t now_us, LocalAlarmReport& report) {
        report.tilt_valid_mask = 0;
        std::array<sandbox_tilt::Status, 2> tilt_status{};
        for (unsigned site = 0; site < tilt_.size(); ++site) {
            const auto& imu = snap.imu[site];
            if (imu.validity == sampling::Validity::Valid && imu.acquired_uptime_us &&
                *imu.acquired_uptime_us >= started_us &&
                policy::fresh(imu.acquired_uptime_us, now_us, config::imu_liveness_us)) {
                tilt_[site].observe((*imu.acquired_uptime_us - started_us) / 1000U,
                                    imu.acceleration_mps2);
            } else {
                tilt_[site].invalidate();
            }
            tilt_status[site] = tilt_[site].status_at((now_us - started_us) / 1000U);
            if (tilt_status[site].angle_deg) {
                report.tilt_deg[site] = *tilt_status[site].angle_deg;
                report.tilt_valid_mask |= 1U << site;
            }
        }
        std::uint64_t sweep_us = 0;
        for (const auto& sample : snap.soil)
            if (sample.acquired_uptime_us) sweep_us = std::max(sweep_us, *sample.acquired_uptime_us);
        if (sweep_us >= started_us && sweep_us != 0)
            soil_.observe(sweep_us / 1000U, wetting_samples(snap, now_us, started_us));
        return sandbox_tilt::combine(tilt_status[0].state, tilt_status[1].state, soil_.state_at(now_us / 1000U));
    }

private:
    sandbox_wetting::Detector soil_;
    std::array<sandbox_tilt::Detector, 2> tilt_;
};
#endif

#if defined(CONFIG_NODE01_SANDBOX_WETTING_DEMO) || defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
void shared_alarm_task() {
    await_start();
    using sandbox_tilt::State;
    SandboxAlarmMonitor monitor;
    alarm::Controller risk_controller;
    risk_runtime::Snapshot risk_input;
    LocalAlarmReport report{};
    std::uint64_t baseline_start_us = 0;
    State manual = State::Normal;
    State previous_output = State::Normal;
    bool acked = false;
    auto wake = xTaskGetTickCount();
    ESP_LOGI(tag, "LOCAL_ALARM_PROFILE name=SHARED_RELATIVE_WETTING_TILT scope=TEST_ONLY auto=1");

    for (;;) {
        // During continuous capture RiskTask may emit twice per alarm tick.
        for (unsigned i = 0; alarm_queue && i < config::alarm_queue_length; ++i) {
            if (xQueueReceive(alarm_queue, &risk_input, 0) != pdTRUE) break;
            risk_controller.consume(risk_input);
        }

        const auto capture = capture_observation();
        const bool active = capture.started && !capture.stop_requested;
        const auto snap = sensor_snapshot();
        const auto now_us = static_cast<std::uint64_t>(esp_timer_get_time());
        const auto now_ms = now_us / 1000U;
        if (active && !baseline_start_us) baseline_start_us = capture.started_us;

        const auto cmd = static_cast<LocalAlarmCmd>(
            pending_alarm_cmd.exchange(static_cast<std::uint8_t>(LocalAlarmCmd::None), std::memory_order_acq_rel));
        switch (cmd) {
        case LocalAlarmCmd::TestOn: manual = State::Buzzer; acked = false; break;
        case LocalAlarmCmd::TestWarn: manual = State::Led; acked = false; break;
        case LocalAlarmCmd::TestFault: manual = State::Unavailable; acked = false; break;
        case LocalAlarmCmd::AutoOff: report.auto_enabled = false; break;
        case LocalAlarmCmd::AutoOn:
        case LocalAlarmCmd::Clear:
        case LocalAlarmCmd::Rezero:
            if (cmd == LocalAlarmCmd::AutoOn) report.auto_enabled = true;
            if (cmd == LocalAlarmCmd::Clear) manual = State::Normal;
            baseline_start_us = active ? now_us : 0;
            monitor = {};
            acked = false;
            break;
        default: break;
        }

        sandbox_tilt::Alarm measured{};
        report.tilt_valid_mask = 0;
        if (active) measured = monitor.update(snap, baseline_start_us, now_us, report);
        const auto automatic = report.auto_enabled ? measured : sandbox_tilt::Alarm{};
        const bool manual_active = manual != State::Normal;
        const auto output = manual_active ? manual : automatic.state;
        if (output != previous_output) acked = false;
        const bool warning = output == State::Led || output == State::Buzzer;
        if (cmd == LocalAlarmCmd::Ack && warning) acked = true;
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
        comm::field_alarm::Token request{};
        portENTER_CRITICAL(&snapshot_lock);
        request = pending_field_mute;
        pending_field_mute = {};
        portEXIT_CRITICAL(&snapshot_lock);
        if (output != State::Buzzer || output != previous_output || cmd == LocalAlarmCmd::Clear ||
            cmd == LocalAlarmCmd::Rezero || cmd == LocalAlarmCmd::AutoOn || cmd == LocalAlarmCmd::TestOn)
            report.buzzer_episode = {};
        if (comm::field_alarm::can_mute(report.buzzer_episode, request, output == State::Buzzer)) acked = true;
#endif
        const auto pins = sandbox_alarm_output::for_state(output, now_ms, acked,
                                                          manual == State::Unavailable);
        if (pins.led != report.led && board::set_siren_led_output(pins.led) == ESP_OK) report.led = pins.led;
        if (pins.buzzer != report.buzzer && board::set_buzzer_output(pins.buzzer) == ESP_OK) report.buzzer = pins.buzzer;
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
        if (output == State::Buzzer && pins.buzzer && report.buzzer && !report.buzzer_episode[0]) {
            std::uint8_t bytes[16]{};
            esp_fill_random(bytes, sizeof(bytes));
            for (unsigned i = 0; i < sizeof(bytes); ++i)
                std::snprintf(report.buzzer_episode.data() + i * 2, 3, "%02x", static_cast<unsigned>(bytes[i]));
        }
#endif
        const auto state = static_cast<std::uint8_t>(acked && warning ? 3 :
                            (output == State::Collecting ? 0 : static_cast<int>(output)));
        const std::uint8_t sources = manual_active ? 0 : automatic.sources;
        const std::uint8_t reason = warning ? (manual_active ? 3 : ((sources & 0x03U) ? 1 : 2)) :
                                     (output == State::Unavailable ? 4 : 0);
        const auto fault = (measured.unavailable & 0x03U) |
                           (((measured.unavailable & 0x04U) || manual == State::Unavailable) ? 0x80U : 0U);
        report.alarm_collecting_baseline = output == State::Collecting;
        report.acked = acked && warning;

        if (state != report.state || sources != report.sandbox_sources || reason != report.reason ||
            fault != report.fault_mask || output != previous_output) {
            ++report.seq;
            ESP_LOGI(tag, "LOCAL_ALARM_SHARED state=%s sources=0x%x unavailable=0x%x baseline=%d",
                     alarm_state_name(state), static_cast<unsigned>(sources),
                     static_cast<unsigned>(measured.unavailable), report.alarm_collecting_baseline);
        }
        report.state = state;
        report.reason = reason;
        report.sandbox_sources = sources;
        report.fault_mask = fault;
        previous_output = output;
        const auto wetting = wetting_samples(snap, now_us);
        for (unsigned c = 0; c < wetting.size(); ++c)
            report.soil_wet[c] = std::clamp(wetting[c].value_or(0.0f), 0.0f, 100.0f);
        portENTER_CRITICAL(&snapshot_lock);
        local_alarm_report = report;
        portEXIT_CRITICAL(&snapshot_lock);

        if (cmd == LocalAlarmCmd::Status) {
            ESP_LOGI(tag, "ALARM_STATUS profile=SHARED_RELATIVE_WETTING_TILT state=%s reason=%s auto=%d manual=%d acked=%d led=%d buzzer=%d sources=0x%x baseline=%d tilt_valid=0x%x",
                     alarm_state_name(report.state), alarm_reason_name(report.reason), report.auto_enabled,
                     manual_active, report.acked, report.led, report.buzzer,
                     static_cast<unsigned>(report.sandbox_sources), report.alarm_collecting_baseline,
                     static_cast<unsigned>(report.tilt_valid_mask));
        }
        mark_progress(TaskId::Alarm);
        const auto delayed = xTaskDelayUntil(&wake, pdMS_TO_TICKS(100));
        if (delayed != pdTRUE) {
            vTaskDelay(1);
            wake = xTaskGetTickCount();
        }
    }
}
#endif

void alarm_task(void*) {
#if defined(CONFIG_NODE01_SANDBOX_WETTING_DEMO) || defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
    shared_alarm_task();
#else
    await_start();
    alarm::Controller controller;
    risk_runtime::Snapshot input;
    board::set_siren_led_output(false);
    board::set_buzzer_output(false);

    if (events) {
        xEventGroupWaitBits(
            events, imu_initialized | startup_aborted, pdFALSE, pdFALSE,
            drivers::timing::guarded_wait_ticks(config::startup_timeout_ms + 3000U, configTICK_RATE_HZ));
    }

    struct ImuBaseline {
        bool ready = false;
        unsigned count = 0;
        double sum[3]{};
        float unit[3]{};
        float tilt_deg = 0.0f;
    };
    std::array<ImuBaseline, 2> baselines{};
    std::array<float, 3> soil_wet_pct{};

    constexpr float warn_tilt_deg = 10.0f;
    constexpr float danger_tilt_deg = 20.0f;
    constexpr float clear_tilt_deg = 8.0f;
    constexpr float warn_soil_pct = 50.0f;
    constexpr float danger_soil_pct = 70.0f;
    constexpr float clear_soil_pct = 40.0f;
    constexpr std::uint64_t warn_tilt_dwell_ms = 1500;
    constexpr std::uint64_t danger_tilt_dwell_ms = 1000;
    constexpr std::uint64_t warn_soil_dwell_ms = 2000;
    constexpr std::uint64_t danger_soil_dwell_ms = 1500;
    constexpr std::uint64_t clear_dwell_ms = 2000;

    bool auto_enabled = true;
    std::uint8_t manual_mode = 0; // 0=none, 1=warn, 2=danger, 4=fault
    std::uint8_t auto_tier = 0;   // 0=none, 1=warning, 2=danger
    std::uint8_t trigger_reason = 0; // 0=NONE, 1=TILT, 2=SOIL_WET, 3=MANUAL
    bool acked = false;
    bool led_applied = false;
    bool buzzer_applied = false;
    std::uint8_t prev_report_state = 255;
    std::uint32_t prev_fault_mask = 0xFFFFFFFFU;
    std::uint64_t trigger_ms = 0;
    std::uint64_t warn_tilt_since = 0, danger_tilt_since = 0;
    std::uint64_t warn_soil_since = 0, danger_soil_since = 0;
    std::uint64_t clear_since_ms = 0;

    for (;;) {
        if (xQueueReceive(alarm_queue, &input, pdMS_TO_TICKS(100)) == pdTRUE) {
            controller.consume(input);
        }
        mark_progress(TaskId::Alarm);

        const auto now_ms = uptime_ms();
        const auto snap = sensor_snapshot();
        const auto ev_bits = events ? xEventGroupGetBits(events) : 0U;
        const bool monitor_faults = (ev_bits & (capture_ready | startup_aborted)) != 0U;
        std::uint32_t fault_mask = 0;

        for (unsigned i = 0; i < 2; ++i) {
            const auto& imu = snap.imu[i];
            auto& b = baselines[i];
            if (imu.validity != sampling::Validity::Valid) {
                b.tilt_deg = 0.0f;
                if (monitor_faults) fault_mask |= (1U << i);
                continue;
            }
            const float ax = imu.acceleration_mps2[0];
            const float ay = imu.acceleration_mps2[1];
            const float az = imu.acceleration_mps2[2];
            const float norm = std::sqrt(ax * ax + ay * ay + az * az);
            if (norm <= 1.0f) continue;
            if (!b.ready) {
                b.sum[0] += ax; b.sum[1] += ay; b.sum[2] += az;
                if (++b.count >= 20) {
                    const double mx = b.sum[0] / b.count, my = b.sum[1] / b.count, mz = b.sum[2] / b.count;
                    const double mnorm = std::sqrt(mx * mx + my * my + mz * mz);
                    if (mnorm > 1.0) {
                        b.unit[0] = static_cast<float>(mx / mnorm);
                        b.unit[1] = static_cast<float>(my / mnorm);
                        b.unit[2] = static_cast<float>(mz / mnorm);
                        b.ready = true;
                        ESP_LOGI(tag, "LOCAL_ALARM_BASELINE_READY site=%s ref=(%.3f,%.3f,%.3f)",
                                 i == 0 ? "TOP" : "TOE", b.unit[0], b.unit[1], b.unit[2]);
                    } else {
                        b.count = 0; b.sum[0] = b.sum[1] = b.sum[2] = 0.0;
                    }
                }
            } else {
                const float dot = std::clamp((ax / norm) * b.unit[0] + (ay / norm) * b.unit[1] + (az / norm) * b.unit[2],
                                             -1.0f, 1.0f);
                b.tilt_deg = std::acos(dot) * (180.0f / 3.14159265f);
            }
        }

        float max_wet = 0.0f;
        for (unsigned c = 0; c < 3; ++c) {
            const auto& s = snap.soil[c];
            if (s.validity == sampling::Validity::Valid && s.raw && *s.raw >= 5000) {
                const float pct = std::clamp(sandbox_wetting::relative_index(c, *s.raw),
                                             0.0f, 100.0f);
                soil_wet_pct[c] = pct;
                max_wet = std::max(max_wet, pct);
            } else {
                soil_wet_pct[c] = 0.0f;
                if (monitor_faults) fault_mask |= (1U << (2U + c));
            }
        }
        const float max_tilt = std::max(
            baselines[0].ready ? baselines[0].tilt_deg : 0.0f,
            baselines[1].ready ? baselines[1].tilt_deg : 0.0f);

        const auto cmd = static_cast<LocalAlarmCmd>(
            pending_alarm_cmd.exchange(static_cast<std::uint8_t>(LocalAlarmCmd::None), std::memory_order_acq_rel));
        if (cmd == LocalAlarmCmd::TestOn) {
            manual_mode = 2;
            acked = false;
            trigger_reason = 3; // MANUAL
            trigger_ms = now_ms;
            ESP_LOGW(tag, "LOCAL_ALARM_TRIGGER source=MANUAL_TEST tilt=%.1f soil_wet=%.1f", max_tilt, max_wet);
        } else if (cmd == LocalAlarmCmd::TestWarn) {
            manual_mode = 1;
            acked = false;
            trigger_reason = 3; // MANUAL
            trigger_ms = now_ms;
            ESP_LOGW(tag, "LOCAL_ALARM_TRIGGER source=MANUAL_WARN tilt=%.1f soil_wet=%.1f", max_tilt, max_wet);
        } else if (cmd == LocalAlarmCmd::TestFault) {
            manual_mode = 4;
            acked = false;
            trigger_reason = 4; // SENSOR_FAULT
            trigger_ms = now_ms;
            ESP_LOGW(tag, "LOCAL_ALARM_TRIGGER source=MANUAL_FAULT tilt=%.1f soil_wet=%.1f", max_tilt, max_wet);
        } else if (cmd == LocalAlarmCmd::Ack) {
            if ((manual_mode == 1 || manual_mode == 2 || auto_tier > 0) && !acked) {
                acked = true;
                ESP_LOGI(tag, "LOCAL_ALARM_ACK buzzer=SILENCED led=ON");
            }
        } else if (cmd == LocalAlarmCmd::Clear) {
            manual_mode = 0;
            auto_tier = 0;
            trigger_reason = 0;
            acked = false;
            warn_tilt_since = danger_tilt_since = warn_soil_since = danger_soil_since = clear_since_ms = 0;
            ESP_LOGI(tag, "LOCAL_ALARM_CLEARED source=MANUAL_CLEAR");
        } else if (cmd == LocalAlarmCmd::Rezero) {
            for (auto& b : baselines) b = ImuBaseline{};
            ESP_LOGI(tag, "LOCAL_ALARM_REZERO capturing new 20-sample resting baseline");
        } else if (cmd == LocalAlarmCmd::AutoOn) {
            auto_enabled = true;
            ESP_LOGI(tag, "LOCAL_ALARM_AUTO enabled=1");
        } else if (cmd == LocalAlarmCmd::AutoOff) {
            auto_enabled = false;
            auto_tier = 0;
            if (manual_mode == 0) { acked = false; trigger_reason = 0; }
            warn_tilt_since = danger_tilt_since = warn_soil_since = danger_soil_since = clear_since_ms = 0;
            ESP_LOGI(tag, "LOCAL_ALARM_AUTO enabled=0");
        }

        if (auto_enabled && manual_mode == 0) {
            const bool any_imu_ready = baselines[0].ready || baselines[1].ready;
            const bool tilt_danger_now = any_imu_ready && max_tilt >= danger_tilt_deg;
            const bool tilt_warn_now = any_imu_ready && max_tilt >= warn_tilt_deg;
            const bool soil_danger_now = max_wet >= danger_soil_pct;
            const bool soil_warn_now = max_wet >= warn_soil_pct;

            danger_tilt_since = tilt_danger_now ? (danger_tilt_since ? danger_tilt_since : now_ms) : 0;
            warn_tilt_since = tilt_warn_now ? (warn_tilt_since ? warn_tilt_since : now_ms) : 0;
            danger_soil_since = soil_danger_now ? (danger_soil_since ? danger_soil_since : now_ms) : 0;
            warn_soil_since = soil_warn_now ? (warn_soil_since ? warn_soil_since : now_ms) : 0;

            const bool hit_danger_tilt = danger_tilt_since && (now_ms - danger_tilt_since >= danger_tilt_dwell_ms);
            const bool hit_danger_soil = danger_soil_since && (now_ms - danger_soil_since >= danger_soil_dwell_ms);
            const bool hit_warn_tilt = warn_tilt_since && (now_ms - warn_tilt_since >= warn_tilt_dwell_ms);
            const bool hit_warn_soil = warn_soil_since && (now_ms - warn_soil_since >= warn_soil_dwell_ms);

            if ((hit_danger_tilt || hit_danger_soil) && auto_tier < 2) {
                auto_tier = 2;
                acked = false;
                trigger_reason = hit_danger_tilt ? 1 : 2;
                trigger_ms = now_ms;
                clear_since_ms = 0;
                ESP_LOGW(tag, "LOCAL_ALARM_TRIGGER tier=DANGER reason=%s tilt=%.1f/%.1f soil_wet=%.1f/%.1f/%.1f",
                         alarm_reason_name(trigger_reason), baselines[0].tilt_deg, baselines[1].tilt_deg,
                         soil_wet_pct[0], soil_wet_pct[1], soil_wet_pct[2]);
            } else if ((hit_warn_tilt || hit_warn_soil) && auto_tier == 0) {
                auto_tier = 1;
                acked = false;
                trigger_reason = hit_warn_tilt ? 1 : 2;
                trigger_ms = now_ms;
                clear_since_ms = 0;
                ESP_LOGW(tag, "LOCAL_ALARM_TRIGGER tier=WARNING reason=%s tilt=%.1f/%.1f soil_wet=%.1f/%.1f/%.1f",
                         alarm_reason_name(trigger_reason), baselines[0].tilt_deg, baselines[1].tilt_deg,
                         soil_wet_pct[0], soil_wet_pct[1], soil_wet_pct[2]);
            }

            if (auto_tier > 0) {
                const bool safe = max_tilt < clear_tilt_deg && max_wet < clear_soil_pct;
                clear_since_ms = safe ? (clear_since_ms ? clear_since_ms : now_ms) : 0;
                if (clear_since_ms && (now_ms - clear_since_ms >= clear_dwell_ms)) {
                    auto_tier = 0;
                    trigger_reason = 0;
                    acked = false;
                    clear_since_ms = 0;
                    ESP_LOGI(tag, "LOCAL_ALARM_CLEARED source=AUTO_RECOVER tilt=%.1f/%.1f soil_wet=%.1f/%.1f/%.1f",
                             baselines[0].tilt_deg, baselines[1].tilt_deg,
                             soil_wet_pct[0], soil_wet_pct[1], soil_wet_pct[2]);
                }
            }
        }

        const std::uint8_t active_tier = (manual_mode == 1 || manual_mode == 2) ? manual_mode : auto_tier;
        const std::uint32_t effective_fault_mask = (manual_mode == 4) ? (fault_mask | 0x80U) : fault_mask;
        std::uint8_t state_code = 0; // NORMAL
        std::uint8_t reason_code = 0;
        bool want_led = false;
        bool want_buzzer = false;

        if (active_tier > 0 && acked) {
            state_code = 3; // ACKED
            reason_code = trigger_reason;
            want_led = true;
            want_buzzer = false;
        } else if (active_tier == 2) {
            state_code = 2; // DANGER
            reason_code = trigger_reason;
            want_led = true;
            want_buzzer = ((now_ms - trigger_ms) % 700ULL) < 300ULL;
        } else if (active_tier == 1) {
            state_code = 1; // WARNING (slow blink, quiet)
            reason_code = trigger_reason;
            want_led = (now_ms % 2000ULL) < 500ULL;
            want_buzzer = false;
        } else if (effective_fault_mask != 0) {
            state_code = 4; // FAULT (double short blink, quiet)
            reason_code = 4;
            const auto phase = now_ms % 2400ULL;
            want_led = phase < 120ULL || (phase >= 220ULL && phase < 340ULL);
            want_buzzer = false;
        }

        if (want_led != led_applied) {
            if (board::set_siren_led_output(want_led) == ESP_OK) led_applied = want_led;
        }
        if (want_buzzer != buzzer_applied) {
            if (board::set_buzzer_output(want_buzzer) == ESP_OK) buzzer_applied = want_buzzer;
        }

        const bool report_changed = (state_code != prev_report_state) || (effective_fault_mask != prev_fault_mask);
        prev_report_state = state_code;
        prev_fault_mask = effective_fault_mask;
        portENTER_CRITICAL(&snapshot_lock);
        local_alarm_report.state = state_code;
        local_alarm_report.reason = reason_code;
        local_alarm_report.led = led_applied;
        local_alarm_report.buzzer = buzzer_applied;
        local_alarm_report.acked = acked;
        local_alarm_report.auto_enabled = auto_enabled;
        local_alarm_report.fault_mask = effective_fault_mask;
        local_alarm_report.tilt_deg[0] = baselines[0].tilt_deg;
        local_alarm_report.tilt_deg[1] = baselines[1].tilt_deg;
        for (unsigned c = 0; c < 3; ++c) local_alarm_report.soil_wet[c] = soil_wet_pct[c];
        if (report_changed) ++local_alarm_report.seq;
        portEXIT_CRITICAL(&snapshot_lock);

        if (cmd == LocalAlarmCmd::Status) {
            ESP_LOGI(tag, "ALARM_STATUS state=%s reason=%s auto=%d active=%d manual=%d acked=%d led=%d buzzer=%d fault_mask=0x%lx baseline=%d/%d tilt=%.1f/%.1f soil_wet=%.1f/%.1f/%.1f",
                     alarm_state_name(state_code), alarm_reason_name(reason_code), auto_enabled,
                     active_tier > 0, manual_mode != 0, acked, led_applied, buzzer_applied,
                     static_cast<unsigned long>(effective_fault_mask),
                     baselines[0].ready, baselines[1].ready, baselines[0].tilt_deg, baselines[1].tilt_deg,
                     soil_wet_pct[0], soil_wet_pct[1], soil_wet_pct[2]);
        }
    }
#endif
}
#if defined(CONFIG_NODE01_NETWORK_ENABLE) || defined(CONFIG_NODE01_WIFI_ONLY) || defined(CONFIG_NODE01_MQTT_ONLY)
void comm_task(void*) {
    await_start();
#if defined(CONFIG_NODE01_NETWORK_ENABLE) && !defined(CONFIG_NODE01_DIAG_TOE_BENCH)
    // Let IMU, ADS1115, and initial SD mount finish before Wi-Fi RF init draws peak current.
    if (events) {
        xEventGroupWaitBits(
            events, capture_ready | startup_aborted, pdFALSE, pdFALSE,
            drivers::timing::guarded_wait_ticks(config::startup_timeout_ms + 2000U, configTICK_RATE_HZ));
    }
#endif
#ifdef CONFIG_NODE01_RELIABILITY_OTA
    while (!reliability::network_allowed()) vTaskDelay(pdMS_TO_TICKS(100));
#endif
    static comm::Network network;
#ifdef CONFIG_NODE01_NETWORK_ENABLE
    network.set_command_handler(handle_alarm_command);
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
    network.set_field_mute_handler(receive_field_mute);
#endif
#endif
    const auto init = network.start();
    if (init != ESP_OK) ESP_LOGE(tag, "COMM_BLOCKED %s; network remains disabled; sampling continues", esp_err_to_name(init));
    unsigned cycles = 0;
#ifdef CONFIG_NODE01_NETWORK_ENABLE
#if !defined(CONFIG_NODE01_FIELD_GATEWAY) || !defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
    std::uint32_t last_alarm_seq = 0xFFFFFFFFU;
#endif
#endif
    for (;;) {
#if defined(CONFIG_NODE01_REAL_TEST_ONLY)
        const auto capture_status = []() -> comm::MqttOnly::CapturePermit {
            const auto bits = xEventGroupGetBits(events);
            if (!(bits & capture_ready) || !(bits & event::SD_OK) || (bits & startup_aborted)) return {};
            const auto capture = capture_observation();
            if (!capture.started || capture.stop_requested) return {};
            return {capture.started_us, capture.started_us + config::capture_seconds * 1'000'000ULL};
        };
        const auto sd_ready = (system_events() & event::SD_OK) != 0;
        if (const auto limit = publish_request.load()) {
            const auto rc = sd_ready ? network.authorize_publish(limit) : ESP_ERR_INVALID_STATE;
            ESP_LOGI(tag, "REAL_PUBLISH_GRANT rc=%d limit=%u", static_cast<int>(rc), limit);
            publish_request.store(0);
        }
        network.poll(sensor_snapshot(), sd_ready, capture_status);
#elif defined(CONFIG_NODE01_WIFI_ONLY) || defined(CONFIG_NODE01_MQTT_ONLY)
        network.poll({}, false);
#else
#ifdef CONFIG_NODE01_NETWORK_ENABLE
#if defined(CONFIG_NODE01_FIELD_GATEWAY) && defined(CONFIG_NODE01_FIELD_SANDBOX_ALARM)
        LocalAlarmReport alarm_copy{};
        portENTER_CRITICAL(&snapshot_lock);
        alarm_copy = local_alarm_report;
        portEXIT_CRITICAL(&snapshot_lock);
        network.queue_field_alarm(alarm_copy.buzzer_episode, alarm_copy.acked && !alarm_copy.buzzer);
#else
        {
            LocalAlarmReport alarm_copy{};
            std::uint64_t sd_errs = 0;
            portENTER_CRITICAL(&snapshot_lock);
            alarm_copy = local_alarm_report;
            sd_errs = storage_observation.stats.errors;
            portEXIT_CRITICAL(&snapshot_lock);
            const bool changed = (alarm_copy.seq != last_alarm_seq);
            last_alarm_seq = alarm_copy.seq;
#ifdef CONFIG_NODE01_CORE_DUMP
            const bool cd_present = reliability::coredump_present();
#else
            const bool cd_present = false;
#endif
            char status_json[448]{};
            const int sn = std::snprintf(
                status_json, sizeof(status_json),
                "{\"schema\":\"zhifang.status.v1\",\"alarm_state\":\"%s\",\"reason\":\"%s\","
                "\"led\":%s,\"buzzer\":%s,\"acked\":%s,\"auto\":%s,"
                "\"tilt_deg\":[%.1f,%.1f],\"soil_wet_pct\":[%.1f,%.1f,%.1f],"
                "\"fault_mask\":%lu,\"i2c_errors\":%lu,\"sd_errors\":%lu,"
                "\"coredump_present\":%s,\"uptime_ms\":%" PRIu64 "}",
                alarm_state_name(alarm_copy.state), alarm_reason_name(alarm_copy.reason),
                alarm_copy.led ? "true" : "false", alarm_copy.buzzer ? "true" : "false",
                alarm_copy.acked ? "true" : "false", alarm_copy.auto_enabled ? "true" : "false",
                static_cast<double>(alarm_copy.tilt_deg[0]), static_cast<double>(alarm_copy.tilt_deg[1]),
                static_cast<double>(alarm_copy.soil_wet[0]), static_cast<double>(alarm_copy.soil_wet[1]),
                static_cast<double>(alarm_copy.soil_wet[2]),
                static_cast<unsigned long>(alarm_copy.fault_mask),
                static_cast<unsigned long>(i2c_errors.load()),
                static_cast<unsigned long>(sd_errs),
                cd_present ? "true" : "false", uptime_ms());
            if (sn > 0 && static_cast<unsigned>(sn) < sizeof(status_json)) {
                network.queue_status_json(status_json, changed);
            }
        }
#endif
#endif
        network.poll(sensor_snapshot(), (system_events() & event::SD_OK) != 0);
#endif
#ifdef CONFIG_NODE01_RELIABILITY_OTA
        telemetry_enqueued.store(network.enqueued() >= 1);
#endif
        set_observed(event::WIFI_UP, network.wifi_up());
        set_observed(event::MQTT_UP, network.mqtt_up());
        if (++cycles % 40 == 0) ESP_LOGI(tag,
#ifdef CONFIG_NODE01_REAL_TEST_ONLY
            "COMM_REAL_TEST_ONLY wifi=%d mqtt=%d local_qos0_returns=%lu rejected=%lu edge_online=false; no durable receipt",
#else
            "COMM wifi=%d mqtt=%d enqueued=%lu rejected=%lu edge_online=false; no durable receipt",
#endif
            network.wifi_up(), network.mqtt_up(), static_cast<unsigned long>(network.enqueued()),
            static_cast<unsigned long>(network.rejected()));
        mark_progress(TaskId::CommSupervisor);
        vTaskDelay(pdMS_TO_TICKS(250));
    }
}
#endif
void storage_task(void*) {
    await_start();
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
    if (!wait_startup_stage(slow_initialized,"QUEUE_SD_WAIT_ADS") ||
        slow_startup.load()!=startup::InitState::Ready) {
        abort_startup("QUEUE_SD_SENSOR_PREREQUISITE");
        park_startup(TaskId::Storage,"QUEUE_SD_SENSOR_PREREQUISITE");
    }
#endif
    if constexpr (config::startup_plan == startup::Plan::ImuFirst) {
        if (!wait_startup_stage(slow_initialized, "SENSORS_INIT_NOT_COMPLETED") ||
            startup::storage_gate(config::startup_plan, imu_startup[0].load(), imu_startup[1].load(), slow_startup.load()) != startup::Gate::Proceed) {
            abort_startup("SENSOR_PREREQUISITE_FAILED");
            ESP_LOGW(tag, "STARTUP_ABORT_NO_SD_IO; SD mount/open never started, capture not begun");
            park_startup(TaskId::Storage, "SENSOR_PREREQUISITE_FAILED");
        }
    }
    // Fixed batch writer/reader buffers stay off the task stack.
    static storage::SdCard card;
    static storage::DiagnosticLog log([]() -> std::uint64_t { return esp_timer_get_time(); });
    static char metadata[1280];
    char elf_hash[65]{};
    const auto* app = esp_app_get_description();
    for (unsigned i = 0; i < sizeof(app->app_elf_sha256); ++i)
        std::snprintf(elf_hash + 2*i, 3, "%02x", app->app_elf_sha256[i]);
    const int metadata_size = std::snprintf(metadata, sizeof(metadata),
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
        "# diagnostic_default_seconds=%u; actual_experiment_duration=SEE_BEG_END_SIDECARS; verification=%s; imu_acquisition=%s; sd_clock_hardware=NEED_HARDWARE_RETEST\n"
#else
        "# capture_seconds=%u; verification=%s; imu_acquisition=%s; sd_clock_hardware=NEED_HARDWARE_RETEST\n"
#endif
        "# mode=%s; source=%s; purpose=ENGINEERING_DIAGNOSTIC_TEST_ONLY; app_elf_sha256=%s\n"
        "# flush_rows=%u; segment_rows=%u; write_buffer_bytes=%u; read_quantum_bytes=%u; queue_rows=%u; power_loss_safety=NOT_VERIFIED\n"
        "# firmware=%s; idf=%s; device=NODE-01; boot_id=unavailable; coordinate=sensor_axes_unmapped\n"
        "# i2c_hz=%d; sd_khz=%d; imu_odr_hz=%u; accel_fs_g=16; gyro_fs_dps=2000; gravity=9.80665; gyro_lsb_per_dps=16.4\n"
        "# gyro_config1=0x16; gyro_accel_config0=0x11; accel_config1=0x0d; factory_AAF; filter_not_calibrated\n"
        "# ads_pga_mv=%u; ads_sps=%u; soil_period_ms=%u; per_channel_time=%s; utc=unavailable\n",
        config::capture_seconds, config::capture_seconds ? "POST_CAPTURE_SINGLE_FILE" : "INTERLEAVED_SEGMENTS",
        config::imu_drdy_enabled ? "DRDY_WITH_EXPLICIT_FALLBACK" : "POLLING_OR_SYNTHETIC",
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        config::bench_queue_mode,
#else
        diagnostic::name(config::diagnostic_mode),
#endif
        diagnostic::source(config::diagnostic_mode), elf_hash,
        config::storage_flush_rows, config::effective_storage_segment_rows,
        static_cast<unsigned>(storage::DiagnosticLog::write_buffer_bytes), static_cast<unsigned>(storage::IncrementalVerifier::read_quantum),
        static_cast<unsigned>(config::storage_queue_length),
        app->version, app->idf_ver, CONFIG_NODE01_I2C_HZ, CONFIG_NODE01_SD_KHZ,
        drivers::imu_odr_hz, drivers::ads_pga_mv, drivers::ads_sps, config::soil_period_ms,
        diagnostic::time_source(config::diagnostic_mode));
    if (metadata_size < 0 || static_cast<std::size_t>(metadata_size) >= sizeof(metadata)) {
        ESP_LOGE(tag, "STORAGE_BLOCKED diagnostic metadata overflow; no unlabelled file created");
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
        abort_startup("CSV_HEADER_METADATA_OVERFLOW");
        park_startup(TaskId::Storage,"CSV_HEADER_METADATA_OVERFLOW"); // valid task handle for Health
#else
        vTaskDelete(nullptr); return;
#endif
    }
    class SdBackend final : public storage::Backend {
    public:
        SdBackend(storage::SdCard& card, storage::DiagnosticLog& log, const char* metadata)
            : card_(card), log_(log), metadata_(metadata) {}
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        void set_premounted() { premounted_ = true; }
#endif
        bool recover() override {
            mount_timeout_retriable_ = false;
            const auto started = begin_io(StorageIo::Recover);
            abort_verification();
            log_.abandon();
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
            if (premounted_) {
                premounted_ = false;
                const bool opened = open_next();
                end_io(StorageIo::Recover, opened, started);
                return opened;
            }
#endif
            const auto reset = card_.reset();
            if (reset != ESP_OK) {
                error_ = reset; error_domain_ = "esp_err_t"; error_path_ = storage::SdCard::mount_point;
                end_io(StorageIo::Recover, false, started); return false;
            }
            startup_phase_begin(StartupStage::SdMount);
            const auto mount = card_.mount();
            startup_phase_end(StartupStage::SdMount, card_.last_error());
            if (mount != PortStatus::Ready) {
                mount_timeout_retriable_ = card_.mount_timeout_retriable();
                error_ = card_.last_error(); error_domain_ = "esp_err_t"; error_path_ = storage::SdCard::mount_point;
                end_io(StorageIo::Recover, false, started); return false;
            }
            log_.reset_directory_cache();
            if (!open_next()) {
                end_io(StorageIo::Recover, false, started); return false;
            }
            if (!log_.flush()) {
                error_ = log_.last_error();
                error_domain_ = "errno";
                error_path_ = log_.path();
                log_.abandon();
                end_io(StorageIo::Recover, false, started); return false;
            }
            end_io(StorageIo::Recover, true, started); return true;
        }
        bool open_next() override {
            const auto started = begin_io(StorageIo::Open);
            startup_phase_begin(StartupStage::SdOpen);
            const bool opened = log_.open_new(storage::SdCard::mount_point, metadata_);
            startup_phase_end(StartupStage::SdOpen, log_.last_error());
            error_ = log_.last_error();
            error_domain_ = "errno";
            error_path_ = log_.path();
            end_io(StorageIo::Open, opened, started);
            if (opened) ESP_LOGI(tag, "SD_FILE %s engineering diagnostic; replay may retain acquisition_index", log_.path());
            return opened;
        }
        bool append(const sampling::AcquisitionRecord& value) override {
            const auto started = begin_io(StorageIo::Append);
            const auto format_before = log_.timings()[static_cast<unsigned>(storage::LogPhase::Format)].total_us;
            const auto write_before = log_.timings()[static_cast<unsigned>(storage::LogPhase::Write)];
            const bool ok = observe(log_.append(value));
            const auto& timing = log_.timings();
            policy::StoragePhaseDelta phases;
            phases.available = true;
            phases.format_us = timing[static_cast<unsigned>(storage::LogPhase::Format)].total_us - format_before;
            phases.fwrite_us = timing[static_cast<unsigned>(storage::LogPhase::Write)].total_us - write_before.total_us;
            phases.accepted_bytes = timing[static_cast<unsigned>(storage::LogPhase::Write)].bytes - write_before.bytes;
            end_io(StorageIo::Append, ok, started, phases); return ok;
        }
        bool flush() override {
            const auto started = begin_io(StorageIo::Flush);
            const auto flush_before = log_.timings()[static_cast<unsigned>(storage::LogPhase::Flush)].total_us;
            const auto sync_before = log_.timings()[static_cast<unsigned>(storage::LogPhase::Sync)].total_us;
            const bool ok = observe(log_.flush());
            policy::StoragePhaseDelta phases;
            phases.available = true;
            phases.fflush_us = log_.timings()[static_cast<unsigned>(storage::LogPhase::Flush)].total_us - flush_before;
            phases.fsync_us = log_.timings()[static_cast<unsigned>(storage::LogPhase::Sync)].total_us - sync_before;
            end_io(StorageIo::Flush, ok, started, phases); return ok;
        }
        bool close_and_verify() override { // compatibility path; production selects deferred verification below
            const auto started = begin_io(StorageIo::Close);
            const bool ok = observe(log_.close_and_verify()); end_io(StorageIo::Close, ok, started); return ok;
        }
        bool deferred_verification() const override { return true; }
        bool begin_verify() override {
            const auto started = begin_io(StorageIo::Close);
            bool ok = observe(log_.close_for_verification(checking_));
            std::size_t subread = storage::IncrementalVerifier::read_quantum;
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
            subread = bench_verify_subread.load();
#endif
            if (ok) {
                ok = verifier_.begin(checking_, subread);
                error_ = ok ? 0 : (verifier_.last_error() ? verifier_.last_error() : errno);
                error_path_ = checking_.path;
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
                if (ok) sdspi_host_get_diag_stats(&verify_start_diag_);
#endif
            }
            end_io(StorageIo::Close, ok, started);
            if (ok) ESP_LOGI(tag, "SD_VERIFY_BEGIN path=%s rows=%u bytes=%u crc32=%08lx quantum=%u subread=%u; not VERIFIED yet",
                checking_.path, checking_.rows, static_cast<unsigned>(checking_.bytes), static_cast<unsigned long>(checking_.crc32),
                static_cast<unsigned>(storage::IncrementalVerifier::read_quantum), static_cast<unsigned>(verifier_.subread_bytes()));
            return ok;
        }
        storage::VerifyResult verify_step() override {
            const auto started = begin_io(StorageIo::VerifyChunk);
            const auto result = verifier_.step();
            error_ = verifier_.last_error(); error_domain_ = "errno";
            error_path_ = checking_.path;
            end_io(StorageIo::VerifyChunk, result != storage::VerifyResult::Failed, started);
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
            if (result == storage::VerifyResult::Failed) {
                sdspi_diag_stats_t now{};
                sdspi_host_get_diag_stats(&now);
                ESP_LOGE(tag, "SD_VERIFY_FAIL path=%s offset=%u expected_bytes=%u rows_read=%u expected_rows=%u crc_so_far=%08lx subread=%u errno=%d"
                         " cmd17=%lu/%lu cmd18=%lu/%lu cmd12=%lu/%lu cmd13=%lu/%lu last_cmd=%d last_stage=%s last_arg=0x%08" PRIx32 " last_blk=%lu last_r1=0x%02x last_rc=0x%x",
                         checking_.path, static_cast<unsigned>(verifier_.bytes_read()), static_cast<unsigned>(verifier_.expected_bytes()),
                         verifier_.rows_read(), verifier_.expected_rows(), static_cast<unsigned long>(verifier_.crc32_so_far()),
                         static_cast<unsigned>(verifier_.subread_bytes()), error_,
                         static_cast<unsigned long>(now.cmd17_ok - verify_start_diag_.cmd17_ok),
                         static_cast<unsigned long>(now.cmd17_err - verify_start_diag_.cmd17_err),
                         static_cast<unsigned long>(now.cmd18_ok - verify_start_diag_.cmd18_ok),
                         static_cast<unsigned long>(now.cmd18_err - verify_start_diag_.cmd18_err),
                         static_cast<unsigned long>(now.cmd12_ok - verify_start_diag_.cmd12_ok),
                         static_cast<unsigned long>(now.cmd12_err - verify_start_diag_.cmd12_err),
                         static_cast<unsigned long>(now.cmd13_ok - verify_start_diag_.cmd13_ok),
                         static_cast<unsigned long>(now.cmd13_err - verify_start_diag_.cmd13_err),
                         now.last_fail_cmd, now.last_fail_stage[0] ? now.last_fail_stage : "none",
                         now.last_fail_arg, static_cast<unsigned long>(now.last_fail_blk_idx),
                         now.last_fail_r1, now.last_fail_rc);
            } else if (result == storage::VerifyResult::Passed) {
                sdspi_diag_stats_t now{};
                sdspi_host_get_diag_stats(&now);
                ESP_LOGI(tag, "SD_VERIFY_STATS path=%s subread=%u cmd17=%lu/%lu cmd18=%lu/%lu cmd12=%lu/%lu cmd13=%lu/%lu sec1=%lu secN=%lu",
                         checking_.path, static_cast<unsigned>(verifier_.subread_bytes()),
                         static_cast<unsigned long>(now.cmd17_ok - verify_start_diag_.cmd17_ok),
                         static_cast<unsigned long>(now.cmd17_err - verify_start_diag_.cmd17_err),
                         static_cast<unsigned long>(now.cmd18_ok - verify_start_diag_.cmd18_ok),
                         static_cast<unsigned long>(now.cmd18_err - verify_start_diag_.cmd18_err),
                         static_cast<unsigned long>(now.cmd12_ok - verify_start_diag_.cmd12_ok),
                         static_cast<unsigned long>(now.cmd12_err - verify_start_diag_.cmd12_err),
                         static_cast<unsigned long>(now.cmd13_ok - verify_start_diag_.cmd13_ok),
                         static_cast<unsigned long>(now.cmd13_err - verify_start_diag_.cmd13_err),
                         static_cast<unsigned long>(now.sectors_read_single - verify_start_diag_.sectors_read_single),
                         static_cast<unsigned long>(now.sectors_read_multi - verify_start_diag_.sectors_read_multi));
            }
#endif
            if (result == storage::VerifyResult::Passed) verified_ = checking_;
            return result;
        }
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        storage::VerifyResult run_readonly_pass(const storage::ClosedSegment& seg, std::size_t subread,
                                                unsigned& out_steps, int& out_errno,
                                                sdspi_diag_stats_t& out_diag, std::uint64_t& out_elapsed_us) {
            verifier_.cancel();
            sdspi_host_reset_diag_stats();
            const auto t0 = static_cast<std::uint64_t>(esp_timer_get_time());
            out_steps = 0;
            out_errno = 0;
            if (!verifier_.begin(seg, subread)) {
                out_errno = verifier_.last_error();
                out_elapsed_us = static_cast<std::uint64_t>(esp_timer_get_time()) - t0;
                sdspi_host_get_diag_stats(&out_diag);
                return storage::VerifyResult::Failed;
            }
            auto result = storage::VerifyResult::Pending;
            auto last_yield_us = static_cast<std::uint64_t>(esp_timer_get_time());
            while (result == storage::VerifyResult::Pending) {
                result = verifier_.step();
                ++out_steps;
                const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
                if (now - last_yield_us >= 50000ULL) {
                    mark_progress(TaskId::Storage);
                    vTaskDelay(1);
                    last_yield_us = static_cast<std::uint64_t>(esp_timer_get_time());
                }
            }
            out_errno = verifier_.last_error();
            out_elapsed_us = static_cast<std::uint64_t>(esp_timer_get_time()) - t0;
            sdspi_host_get_diag_stats(&out_diag);
            return result;
        }
        const storage::IncrementalVerifier& verifier() const { return verifier_; }
#endif
        const storage::ClosedSegment& last_verified_segment() const { return verified_; }
        void abort_verification() override { verifier_.cancel(); }
        void abandon() override { verifier_.cancel(); log_.abandon(); }
        bool last_write_uncertain() const override { return log_.last_write_uncertain(); }
        int last_error() const override { return error_; }
        const char* error_domain() const { return error_domain_; }
        bool mount_timeout_retriable() const { return mount_timeout_retriable_; }
        const char* error_path() const { return error_path_; }
        std::uint64_t completed_at_ms(std::uint64_t) const override { return uptime_ms(); }
    private:
        bool observe(bool value) {
            error_ = log_.last_error(); error_domain_ = "errno"; error_path_ = log_.path(); return value;
        }
        storage::SdCard& card_; storage::DiagnosticLog& log_; const char* metadata_;
        storage::IncrementalVerifier verifier_;
        storage::ClosedSegment checking_{}, verified_{};
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        sdspi_diag_stats_t verify_start_diag_{};
        bool premounted_ = false;
#endif
        int error_ = 0; // SDK esp_err_t for mount/reset; errno for file operations, operation is logged
        const char* error_domain_ = "none";
        bool mount_timeout_retriable_ = false;
        const char* error_path_ = storage::SdCard::mount_point;
    };
    static SdBackend backend(card, log, metadata); // fixed reader buffer does not consume the task stack
    storage::RecoveryWriter writer(backend, config::storage_flush_rows, config::effective_storage_segment_rows,
        config::storage_readback_stride_rows, storage_sync_journal ? storage_sync_journal->data() : nullptr);
    sampling::AcquisitionRecord record;
    policy::StorageServiceBudget service_budget(config::storage_append_yield_rows, config::storage_work_budget_us);
    bool completion_reported = false;
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
    bool bench_file_ready=false;
    bool bench_sd_mounted = false;
    unsigned bench_mount_attempts = 0;
    std::uint64_t bench_next_mount_ms = 0;
#endif
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    static storage::ExperimentMetadata experiment_metadata;
    static storage::ExperimentRecord experiment_record;
    bool experiment_sd_prepared = false, experiment_begin_written = false, experiment_begin_ok = false;
    experiment_record.elf_sha256 = elf_hash;
    experiment_record.experiment_id = experiment_id;
    experiment_record.csv_path = experiment_csv;
#endif
    std::uint64_t startup_abort_seen_us = 0;
    for (;;) {
        // Stop dequeuing during Recovery. The writer retries its unsynced
        // suffix before accepting any newer records.
        const auto capture = capture_observation();
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        if (!bench_sd_mounted && !capture.started && !(xEventGroupGetBits(events) & startup_aborted)) {
            if (uptime_ms() >= bench_next_mount_ms) {
                ++bench_mount_attempts;
                startup_phase_begin(StartupStage::SdMount);
                const auto mount = card.mount();
                startup_phase_end(StartupStage::SdMount, card.last_error());
                if (mount == PortStatus::Ready) {
                    bench_sd_mounted = true;
                    backend.set_premounted();
                    ESP_LOGW(tag, "TOE_QUEUE_SD_MOUNTED sd=1 sd_khz=%d mode=READONLY_UNTIL_START", CONFIG_NODE01_SD_KHZ);
                    set_observed(event::SD_OK, !(xEventGroupGetBits(events) & startup_aborted));
                } else if (startup::retry_sd_startup_mount(card.mount_timeout_retriable(),
                                                            (xEventGroupGetBits(events) & startup_aborted) != 0,
                                                            bench_mount_attempts)) {
                    bench_next_mount_ms = uptime_ms() + 1000ULL;
                    ESP_LOGW(tag, "TOE_QUEUE_SD_MOUNT_RETRY attempt=%u limit=%u rc=%d retry_ms=1000",
                             bench_mount_attempts, startup::sd_startup_mount_attempts, card.last_error());
                } else {
                    ESP_LOGE(tag, "TOE_QUEUE_STARTUP_ERROR domain=esp_err_t rc=%d path=%s",
                             card.last_error(), storage::SdCard::mount_point);
                    abort_startup("QUEUE_SD_MOUNT_FAILED");
                }
            }
            mark_progress(TaskId::Storage);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
        if (const auto readab_order = bench_readab_request.load()) {
            if (!capture.started) {
                set_observed(event::SD_OK, false);
                backend.abandon();
                static storage::ClosedSegment target{};
                std::snprintf(target.path, sizeof(target.path), "%s/N0000195.CSV", storage::SdCard::mount_point);
                target.bytes = 3434953U;
                target.rows = 24653U;
                target.crc32 = 0xbbb7508eU;
                const esp_err_t init_status_rc = card.check_status();
                ESP_LOGW(tag, "TOE_READAB_BEGIN order=%u target=%s expected_bytes=%u expected_rows=%u expected_crc32=%08lx initial_status_rc=%d",
                         readab_order, target.path, static_cast<unsigned>(target.bytes), target.rows,
                         static_cast<unsigned long>(target.crc32), static_cast<int>(init_status_rc));
                const struct {
                    unsigned pass_idx;
                    const char* label;
                    std::size_t subread;
                } passes[2] = {
                    {1U, readab_order == 2U ? "single_512" : "multi_4096",
                     readab_order == 2U ? storage::IncrementalVerifier::sector_bytes : storage::IncrementalVerifier::read_quantum},
                    {2U, readab_order == 2U ? "multi_4096" : "single_512",
                     readab_order == 2U ? storage::IncrementalVerifier::read_quantum : storage::IncrementalVerifier::sector_bytes}
                };
                for (unsigned p = 0; p < 2; ++p) {
                    bool remounted = false;
                    esp_err_t remount_rc = ESP_OK;
                    if (p == 1U) {
                        const esp_err_t between_rc = card.check_status();
                        if (between_rc != ESP_OK) {
                            remounted = true;
                            remount_rc = card.reset();
                            if (remount_rc == ESP_OK) {
                                remount_rc = (card.mount() == PortStatus::Ready) ? ESP_OK : card.last_error();
                            }
                        }
                        ESP_LOGW(tag, "TOE_READAB_BETWEEN status_rc=%d remounted=%d remount_rc=%d",
                                 static_cast<int>(between_rc), remounted, static_cast<int>(remount_rc));
                    }
                    unsigned steps = 0;
                    int pass_errno = 0;
                    std::uint64_t elapsed_us = 0;
                    sdspi_diag_stats_t diag{};
                    auto res = storage::VerifyResult::Failed;
                    if (!remounted || remount_rc == ESP_OK) {
                        res = backend.run_readonly_pass(target, passes[p].subread, steps, pass_errno, diag, elapsed_us);
                    } else {
                        pass_errno = EIO;
                    }
                    const esp_err_t post_status_rc = (remounted && remount_rc != ESP_OK) ? remount_rc : card.check_status();
                    ESP_LOGW(tag, "TOE_READAB_PASS pass=%u label=%s subread=%u remounted=%d result=%s elapsed_us=%" PRIu64
                             " steps=%u bytes=%u rows=%u crc32=%08lx errno=%d"
                             " cmd17=%lu/%lu cmd18=%lu/%lu cmd12=%lu/%lu cmd13=%lu/%lu sec1=%lu secN=%lu"
                             " post_status_rc=%d fail_cmd=%d fail_stage=%s fail_lba=0x%08" PRIx32 " fail_blk=%lu"
                             " fail_r1=0x%02x fail_rc=0x%x",
                             passes[p].pass_idx, passes[p].label, static_cast<unsigned>(passes[p].subread),
                             remounted, res == storage::VerifyResult::Passed ? "PASS" : "FAIL",
                             elapsed_us, steps,
                             static_cast<unsigned>(backend.verifier().bytes_read()),
                             backend.verifier().rows_read(),
                             static_cast<unsigned long>(backend.verifier().crc32_so_far()),
                             pass_errno,
                             static_cast<unsigned long>(diag.cmd17_ok), static_cast<unsigned long>(diag.cmd17_err),
                             static_cast<unsigned long>(diag.cmd18_ok), static_cast<unsigned long>(diag.cmd18_err),
                             static_cast<unsigned long>(diag.cmd12_ok), static_cast<unsigned long>(diag.cmd12_err),
                             static_cast<unsigned long>(diag.cmd13_ok), static_cast<unsigned long>(diag.cmd13_err),
                             static_cast<unsigned long>(diag.sectors_read_single),
                             static_cast<unsigned long>(diag.sectors_read_multi),
                             static_cast<int>(post_status_rc),
                             diag.last_fail_cmd,
                             diag.last_fail_stage[0] ? diag.last_fail_stage : "none",
                             diag.last_fail_arg,
                             static_cast<unsigned long>(diag.last_fail_blk_idx),
                             diag.last_fail_r1,
                             diag.last_fail_rc);
                }
                const auto unmount_rc = card.reset();
                ESP_LOGW(tag, "TOE_READAB_END order=%u unmount_rc=%d", readab_order, static_cast<int>(unmount_rc));
                bench_readab_done.store(true);
                park_startup(TaskId::Storage, "TOE_READAB_COMPLETE");
            }
        }
        if (const auto wr_cycles = bench_wrstress_request.load()) {
            if (!capture.started) {
                set_observed(event::SD_OK, false);
                backend.abandon();
                alignas(4) static std::uint8_t wr_buf[4096];
                alignas(4) static std::uint8_t rd_buf[4096];
                static constexpr std::uint32_t crc_nibble[16] = {
                    0x00000000U, 0x1db71064U, 0x3b6e20c8U, 0x26d930acU,
                    0x76dc4190U, 0x6b6b51f4U, 0x4db26158U, 0x5005713cU,
                    0xedb88320U, 0xf00f9344U, 0xd6d6a3e8U, 0xcb61b38cU,
                    0x9b64c2b0U, 0x86d3d2d4U, 0xa00ae278U, 0xbdbdf21cU
                };
                auto crc_update = [&](std::uint32_t crc, const std::uint8_t* p, std::size_t n) {
                    for (std::size_t i = 0; i < n; ++i) {
                        crc ^= p[i];
                        crc = (crc >> 4) ^ crc_nibble[crc & 15U];
                        crc = (crc >> 4) ^ crc_nibble[crc & 15U];
                    }
                    return crc;
                };
                char tmp_path[64]{};
                std::snprintf(tmp_path, sizeof(tmp_path), "%s/WRSTRESS.TMP", storage::SdCard::mount_point);
                const esp_err_t init_status_rc = card.check_status();
                ESP_LOGW(tag, "TOE_WRSTRESS_BEGIN cycles=%u target=%s size_bytes=1048576 sync_every_bytes=32768 initial_status_rc=%d",
                         wr_cycles, tmp_path, static_cast<int>(init_status_rc));
                unsigned passed_cycles = 0;
                unsigned failed_cycles = 0;
                for (unsigned c = 1; c <= wr_cycles; ++c) {
                    sdspi_host_reset_diag_stats();
                    int step_errno = 0;
                    const char* fail_phase = "none";
                    std::size_t wr_bytes = 0;
                    std::size_t rd_bytes = 0;
                    std::uint32_t expected_crc = 0xffffffffU;
                    std::uint32_t actual_crc = 0xffffffffU;
                    const auto t_wr0 = static_cast<std::uint64_t>(esp_timer_get_time());
                    auto last_yield = t_wr0;
                    bool ok = true;
                    const int wfd = ::open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
                    if (wfd < 0) {
                        ok = false;
                        step_errno = errno ? errno : EIO;
                        fail_phase = "open_write";
                    } else {
                        for (unsigned chunk = 0; chunk < 256U && ok; ++chunk) {
                            for (std::size_t i = 0; i < sizeof(wr_buf); ++i) {
                                wr_buf[i] = static_cast<std::uint8_t>((c * 73U + chunk * 17U + i * 31U) ^ (i >> 4));
                            }
                            expected_crc = crc_update(expected_crc, wr_buf, sizeof(wr_buf));
                            std::size_t off = 0;
                            while (off < sizeof(wr_buf)) {
                                errno = 0;
                                const ssize_t w = ::write(wfd, wr_buf + off, sizeof(wr_buf) - off);
                                if (w <= 0) {
                                    ok = false;
                                    step_errno = errno ? errno : EIO;
                                    fail_phase = "write";
                                    break;
                                }
                                off += static_cast<std::size_t>(w);
                                wr_bytes += static_cast<std::size_t>(w);
                            }
                            if (ok && ((chunk + 1U) % 8U == 0U)) {
                                errno = 0;
                                if (::fsync(wfd) != 0) {
                                    ok = false;
                                    step_errno = errno ? errno : EIO;
                                    fail_phase = "fsync";
                                }
                            }
                            const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
                            if (now - last_yield >= 50000ULL) {
                                mark_progress(TaskId::Storage);
                                vTaskDelay(1);
                                last_yield = static_cast<std::uint64_t>(esp_timer_get_time());
                            }
                        }
                        errno = 0;
                        if (::close(wfd) != 0 && ok) {
                            ok = false;
                            step_errno = errno ? errno : EIO;
                            fail_phase = "close_write";
                        }
                    }
                    const auto wr_us = static_cast<std::uint64_t>(esp_timer_get_time()) - t_wr0;
                    const auto t_rd0 = static_cast<std::uint64_t>(esp_timer_get_time());
                    if (ok) {
                        errno = 0;
                        const int rfd = ::open(tmp_path, O_RDONLY);
                        if (rfd < 0) {
                            ok = false;
                            step_errno = errno ? errno : EIO;
                            fail_phase = "open_read";
                        } else {
                            while (ok && rd_bytes < 1048576U) {
                                errno = 0;
                                const ssize_t r = ::read(rfd, rd_buf, sizeof(rd_buf));
                                if (r < 0) {
                                    ok = false;
                                    step_errno = errno ? errno : EIO;
                                    fail_phase = "read";
                                    break;
                                }
                                if (r == 0) {
                                    ok = false;
                                    step_errno = EIO;
                                    fail_phase = "short_eof";
                                    break;
                                }
                                actual_crc = crc_update(actual_crc, rd_buf, static_cast<std::size_t>(r));
                                rd_bytes += static_cast<std::size_t>(r);
                                const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
                                if (now - last_yield >= 50000ULL) {
                                    mark_progress(TaskId::Storage);
                                    vTaskDelay(1);
                                    last_yield = static_cast<std::uint64_t>(esp_timer_get_time());
                                }
                            }
                            if (ok) {
                                errno = 0;
                                const ssize_t eof_probe = ::read(rfd, rd_buf, 1);
                                if (eof_probe != 0) {
                                    ok = false;
                                    step_errno = eof_probe < 0 ? (errno ? errno : EIO) : EFBIG;
                                    fail_phase = "eof_probe";
                                } else if (actual_crc != expected_crc) {
                                    ok = false;
                                    step_errno = EIO;
                                    fail_phase = "crc_mismatch";
                                }
                            }
                            errno = 0;
                            if (::close(rfd) != 0 && ok) {
                                ok = false;
                                step_errno = errno ? errno : EIO;
                                fail_phase = "close_read";
                            }
                        }
                    }
                    const auto rd_us = static_cast<std::uint64_t>(esp_timer_get_time()) - t_rd0;
                    sdspi_diag_stats_t diag{};
                    sdspi_host_get_diag_stats(&diag);
                    const esp_err_t post_status_rc = card.check_status();
                    ESP_LOGW(tag, "TOE_WRSTRESS_CYCLE cycle=%u result=%s phase=%s errno=%d wr_bytes=%u rd_bytes=%u"
                             " crc_ok=%d wr_us=%" PRIu64 " rd_us=%" PRIu64
                             " cmd17=%lu/%lu cmd18=%lu/%lu cmd12=%lu/%lu cmd13=%lu/%lu cmd24=%lu/%lu cmd25=%lu/%lu"
                             " post_cs=%lu/%lu/%lu wr_busy_max_us=%lu last_wr_b0=%lu last_fail=%d:%s:0x%08" PRIx32 ":r1=0x%02x:rc=0x%x status_rc=%d",
                             c, ok ? "PASS" : "FAIL", fail_phase, step_errno,
                             static_cast<unsigned>(wr_bytes), static_cast<unsigned>(rd_bytes),
                             (ok && actual_crc == expected_crc) ? 1 : 0, wr_us, rd_us,
                             static_cast<unsigned long>(diag.cmd17_ok), static_cast<unsigned long>(diag.cmd17_err),
                             static_cast<unsigned long>(diag.cmd18_ok), static_cast<unsigned long>(diag.cmd18_err),
                             static_cast<unsigned long>(diag.cmd12_ok), static_cast<unsigned long>(diag.cmd12_err),
                             static_cast<unsigned long>(diag.cmd13_ok), static_cast<unsigned long>(diag.cmd13_err),
                             static_cast<unsigned long>(diag.cmd24_ok), static_cast<unsigned long>(diag.cmd24_err),
                             static_cast<unsigned long>(diag.cmd25_ok), static_cast<unsigned long>(diag.cmd25_err),
                             static_cast<unsigned long>(diag.post_cs_busy_waits),
                             static_cast<unsigned long>(diag.post_cs_busy_bytes),
                             static_cast<unsigned long>(diag.post_cs_busy_err),
                             static_cast<unsigned long>(diag.write_busy_max_us),
                             static_cast<unsigned long>(diag.write_busy_zeros_last),
                             diag.last_fail_cmd, diag.last_fail_stage[0] ? diag.last_fail_stage : "none",
                             diag.last_fail_arg, diag.last_fail_r1, diag.last_fail_rc, static_cast<int>(post_status_rc));
                    if (!ok) {
                        ++failed_cycles;
                        const esp_err_t fail_status_rc = card.check_status();
                        const esp_err_t reset_rc = card.reset();
                        const esp_err_t mount_rc = (reset_rc == ESP_OK) ? ((card.mount() == PortStatus::Ready) ? ESP_OK : card.last_error()) : reset_rc;
                        const esp_err_t remount_status_rc = (mount_rc == ESP_OK) ? card.check_status() : mount_rc;
                        ESP_LOGW(tag, "TOE_WRSTRESS_SOFT_REMOUNT cycle=%u fail_status_rc=%d reset_rc=%d mount_rc=%d post_status_rc=%d",
                                 c, static_cast<int>(fail_status_rc), static_cast<int>(reset_rc),
                                 static_cast<int>(mount_rc), static_cast<int>(remount_status_rc));
                        break;
                    }
                    ++passed_cycles;
                }
                const int unlink_rc = (card.status() == PortStatus::Ready) ? ::unlink(tmp_path) : -1;
                const auto unmount_rc = card.reset();
                ESP_LOGW(tag, "TOE_WRSTRESS_END cycles=%u passed=%u failed=%u unlink_rc=%d unmount_rc=%d",
                         wr_cycles, passed_cycles, failed_cycles, unlink_rc, static_cast<int>(unmount_rc));
                bench_wrstress_done.store(true);
                park_startup(TaskId::Storage, "TOE_WRSTRESS_COMPLETE");
            }
        }
#endif
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
        if (!capture.started && !experiment_begin_written && experiment_observation().state == experiment::State::StartPending) {
            const auto session = experiment_observation();
            experiment_record.requested_seconds = session.seconds;
            experiment_record.start_us = 0; // durable START_INTENT, never fabricate an epoch
            experiment_begin_ok = experiment_metadata.save(experiment_record,false);
            experiment_begin_written = true;
            if (experiment_begin_ok)
                ESP_LOGI(tag,"EXPERIMENT_METADATA_VERIFIED stage=START_INTENT path=%s bytes=%u crc32=%08lx",experiment_metadata.path(),static_cast<unsigned>(experiment_metadata.bytes()),static_cast<unsigned long>(experiment_metadata.crc32()));
            else {
                ESP_LOGE(tag,"EXPERIMENT_METADATA_FAILED stage=START_INTENT error=%d; no epoch/no samples",experiment_metadata.last_error());
                abort_startup("EXPERIMENT_START_METADATA_FAILED");
            }
            if (experiment_begin_ok && !(xEventGroupGetBits(events)&startup_aborted)) experiment_start_storage_ok = true;
        }
#endif
        const auto abort_action = capture.started ? startup::AbortAction::None : startup::abort_action(false,
            (xEventGroupGetBits(events) & startup_aborted) != 0, writer.active(), writer.verification_active(), writer.finished());
        if (abort_action != startup::AbortAction::None) {
            // Startup only: never touch a running capture or steal FILE ownership.
            // A late successful mount/open closes and verifies its zero-row file
            // through the unchanged writer. Failed cleanup is never called PASS.
            set_observed(event::SD_OK, false);
            if (!startup_abort_seen_us) startup_abort_seen_us = esp_timer_get_time();
            if (abort_action == startup::AbortAction::FinishEmptyFile &&
                    static_cast<std::uint64_t>(esp_timer_get_time()) - startup_abort_seen_us < 120000000ULL) {
                writer.request_finish();
                writer.step(uptime_ms());
                portENTER_CRITICAL(&snapshot_lock);
                storage_observation = {writer.stats(), writer.active(), writer.has_pending(), writer.verification_active(), writer.finished(), log.timings()};
                portEXIT_CRITICAL(&snapshot_lock);
                vTaskDelay(1); continue;
            }
            const bool verified = abort_action == startup::AbortAction::ParkVerified;
            if (!verified) backend.abandon();
            const auto cleanup = card.reset();
            if (verified && cleanup == ESP_OK)
                ESP_LOGW(tag, "STARTUP_ABORT_FINALIZED verified_rows=%" PRIu64 " verified_files=%" PRIu64 "; no capture epoch, no sensor data; closed/unmounted",
                    writer.stats().verified_rows, writer.stats().verified_files);
            else ESP_LOGE(tag, "CAPTURE_FINALIZE_BLOCKED reason=STARTUP_ABORT cleanup=%s file_verified=%d; no acquisition started, retain log/card; no further SD retries",
                    esp_err_to_name(cleanup), verified);
            park_startup(TaskId::Storage, "STARTUP_ABORT_CLEANUP_COMPLETE_OR_BLOCKED");
        }
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
        if (!capture.started && !bench_open_request.load()) {
            set_observed(event::SD_OK, bench_sd_mounted && !(xEventGroupGetBits(events) & startup_aborted));
            mark_progress(TaskId::Storage);
            vTaskDelay(pdMS_TO_TICKS(20));
            continue;
        }
#endif
        if (capture.stop_requested && uptime_ms() - capture.requested_stop_us / 1000 > 120000 && !writer.finished()) {
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
            experiment_fail("FINALIZE_TIMEOUT_CSV_NOT_VERIFIED");
#endif
            ESP_LOGE(tag, "CAPTURE_FINALIZE_BLOCKED timeout=120s q=%u pending=%d accepted=%" PRIu64 " verified=%" PRIu64 "; tail NOT_VERIFIED; retain log/card",
                static_cast<unsigned>(uxQueueMessagesWaiting(storage_queue)), writer.has_pending(), writer.stats().append_accepted, writer.stats().verified_rows);
            set_observed(event::SD_OK, false);
            for (;;) vTaskDelay(pdMS_TO_TICKS(1000));
        }
        bool received = false, queue_waited = false;
        if (writer.can_take_record()) {
            received = xQueueReceive(storage_queue, &record, 0) == pdTRUE;
            if (!received && !writer.verification_active()) {
                // A blocking queue wait already gives the CPU to other tasks.
                // Do not charge idle time to the next operation's service quota.
                service_budget.reset(); queue_waited = true;
                const auto wait_start = begin_io(StorageIo::QueueWait);
                received = xQueueReceive(storage_queue, &record, pdMS_TO_TICKS(100)) == pdTRUE;
                end_io(StorageIo::QueueWait, true, wait_start); // timeout is normal idle, not an I/O failure
            }
        }
        const auto service_start = static_cast<std::uint64_t>(esp_timer_get_time());
        if (received) {
            records_dequeued.fetch_add(1);
            if (!writer.take_record(record)) {
                storage_internal_drops.fetch_add(1);
                ESP_LOGE(tag, "STORAGE_INTERNAL_DROP unexpected rejected dequeued record index=%" PRIu64, record.acquisition_index);
            }
        }
        if (capture.stop_requested && (capture.producers_done & producer_mask) == producer_mask &&
                uxQueueMessagesWaiting(storage_queue) == 0 && !writer.has_pending()) {
            writer.finish_drained_capture();
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
            portENTER_CRITICAL(&snapshot_lock); experiment_session.finalizing(true,true,false); portEXIT_CRITICAL(&snapshot_lock);
#endif
        }
#ifdef CONFIG_NODE01_RELIABILITY_OTA
        if (capture.stop_requested && !config::storage_required_for_capture &&
                !writer.active() && !writer.has_pending() && !writer.verification_active() &&
                writer.stats().append_accepted == 0) {
            portENTER_CRITICAL(&snapshot_lock);
            storage_observation = {writer.stats(), writer.active(), writer.has_pending(), writer.verification_active(), writer.finished(), log.timings()};
            portEXIT_CRITICAL(&snapshot_lock);
            mark_progress(TaskId::Storage);
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
#endif
        const auto prior_errors = writer.stats().errors;
        writer.step(uptime_ms());
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
        if (!experiment_sd_prepared && writer.active()) {
            // Startup only, before publishing SD_OK or releasing producers.
            // This is not a change to the in-capture 256-row sync policy.
            if (writer.stats().errors || !log.flush()) {
                abort_startup("EXPERIMENT_INITIAL_CSV_SYNC_FAILED");
            } else {
                const int path_len = std::snprintf(experiment_csv,sizeof(experiment_csv),"%s",log.path());
                const int id_len = std::snprintf(experiment_id,sizeof(experiment_id),"NODE01-%08lx%08lx-%s",static_cast<unsigned long>(esp_random()),static_cast<unsigned long>(esp_random()),log.path()+std::strlen(storage::SdCard::mount_point)+1);
                if (path_len < 0 || static_cast<unsigned>(path_len) >= sizeof(experiment_csv) || id_len < 0 || static_cast<unsigned>(id_len) >= sizeof(experiment_id))
                    abort_startup("EXPERIMENT_ID_PATH_OVERFLOW");
                else experiment_sd_prepared = true;
            }
        }
        set_observed(event::SD_OK,writer.active() && experiment_sd_prepared && !(xEventGroupGetBits(events)&startup_aborted));
#elif defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
        if (!capture.started && !bench_file_ready && !(xEventGroupGetBits(events) & startup_aborted)) {
            // Errors are cumulative. Only a new recovery error can drive
            // the startup gate while the writer waits out its backoff.
            const bool mount_or_open_error = writer.stats().errors != prior_errors;
            const bool sync_error = writer.active() && !log.flush();
            if (mount_or_open_error && startup::retry_sd_startup_mount(
                    backend.mount_timeout_retriable(),
                    (xEventGroupGetBits(events) & startup_aborted) != 0,
                    static_cast<unsigned>(writer.stats().recovery_attempts))) {
                ESP_LOGW(tag, "TOE_QUEUE_SD_MOUNT_RETRY attempt=%u limit=%u rc=%d retry_ms=%" PRIu64,
                         static_cast<unsigned>(writer.stats().recovery_attempts),
                         startup::sd_startup_mount_attempts, backend.last_error(), writer.next_retry_ms());
            } else if (mount_or_open_error || sync_error) {
                ESP_LOGE(tag,"TOE_QUEUE_STARTUP_ERROR domain=%s rc=%d path=%s",
                         mount_or_open_error ? backend.error_domain() : "errno",
                         mount_or_open_error ? backend.last_error() : log.last_error(),
                         mount_or_open_error ? backend.error_path() : log.path());
                abort_startup("QUEUE_SD_MOUNT_OPEN_OR_SYNC_FAILED");
            } else if (writer.active() && !(xEventGroupGetBits(events) & startup_aborted)) {
                ESP_LOGW(tag,"TOE_QUEUE_FILE_READY path=%s queue=1 queue_capacity=%u storage_task=1 sd=1 sd_khz=%d network=0 sync=1",
                         log.path(),static_cast<unsigned>(config::storage_queue_length),CONFIG_NODE01_SD_KHZ);
                bench_file_ready=true;
                bench_file_ready_atomic.store(true);
            }
        }
        set_observed(event::SD_OK,bench_file_ready && writer.active() && !(xEventGroupGetBits(events)&startup_aborted));
#else
        set_observed(event::SD_OK, writer.active());
#endif
        if (writer.stats().errors != prior_errors) {
            ESP_LOGE(tag, "SD_RECOVERY operation=%d error=%d domain=%s error_path=%s current_writer=%s pending=%d last_dequeued_index=%" PRIu64 " retry_ms=%" PRIu64 "; partial file retained; potential replay != proven loss",
                static_cast<int>(writer.last_operation()), backend.last_error(), backend.error_domain(), backend.error_path(), log.path(),
                writer.has_pending(), record.acquisition_index, writer.next_retry_ms());
        }
        if (writer.last_operation() == storage::Operation::FileVerified) {
            const auto& verified = backend.last_verified_segment();
            ESP_LOGI(tag, "SD_READBACK verified path=%s rows=%u bytes=%u crc32=%08lx checks=length,actual_rows,crc,eof (verified != power-loss proof)",
                verified.path, verified.rows, static_cast<unsigned>(verified.bytes), static_cast<unsigned long>(verified.crc32));
        }
        portENTER_CRITICAL(&snapshot_lock);
        storage_observation = {writer.stats(), writer.active(), writer.has_pending(), writer.verification_active(), writer.finished(), log.timings()};
        portEXIT_CRITICAL(&snapshot_lock);
        observe_storage_queue(uxQueueMessagesWaiting(storage_queue), false, false);
        mark_progress(TaskId::Storage);
        if (writer.finished()) {
            if (!completion_reported) {
                const auto& s = writer.stats();
                const bool clean = !storage_queue_drops.load() && !storage_internal_drops.load() && !acquisition_exhausted.load() &&
                    !s.errors && !s.uncertain_records && !s.replayed_records && !s.retried_records && !s.verification_abandoned &&
                    !writer.has_pending() && uxQueueMessagesWaiting(storage_queue) == 0 &&
                    records_dequeued.load() == records_enqueued.load() && s.verified_rows == s.append_accepted &&
                    s.append_accepted == records_enqueued.load() && records_enqueued.load() == records_produced.load();
                ESP_LOGW(tag,
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
                    "CAPTURE_CSV_VERIFIED source=%s storage_quality=%s produced=%lu queue_drop=%lu accepted=%" PRIu64 " verified_rows=%" PRIu64 " errors=%" PRIu64 " uncertain=%" PRIu64 " replay=%" PRIu64 "; metadata pending, WAIT EXPERIMENT_FINALIZED/EXPERIMENT_FINALIZE_FAILED",
#else
                    "CAPTURE_FINALIZED source=%s storage_quality=%s produced=%lu queue_drop=%lu accepted=%" PRIu64 " verified_rows=%" PRIu64 " errors=%" PRIu64 " uncertain=%" PRIu64 " replay=%" PRIu64 "; storage completion != hardware/integration PASS",
#endif
                    diagnostic::source(config::diagnostic_mode), clean ? "NO_RECORDED_STORAGE_LOSS" : "QUALITY_LIMITED",
                    static_cast<unsigned long>(records_produced.load()), static_cast<unsigned long>(storage_queue_drops.load()),
                    s.append_accepted, s.verified_rows, s.errors, s.uncertain_records, s.replayed_records);
                completion_reported = true;
#ifdef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
                const auto& verified=backend.last_verified_segment();
                const auto remaining=uxQueueMessagesWaiting(storage_queue);
                const auto unmount=card.reset();
                ESP_LOGW(tag,"TOE_QUEUE_RESULT path=%s produced=%lu enqueued=%lu dequeued=%lu appended=%" PRIu64
                    " verified_rows=%" PRIu64 " verified_files=%" PRIu64 " bytes=%u crc32=%08lx clean=%d"
                    " queue_drop=%lu internal_drop=%lu index_exhausted=%lu peak=%lu remaining=%u pending=%d"
                    " errors=%" PRIu64 " uncertain=%" PRIu64 " replay=%" PRIu64 " retried=%" PRIu64
                    " verify_failures=%" PRIu64 " unmount_rc=%d",
                    verified.path[0] ? verified.path : log.path(),static_cast<unsigned long>(records_produced.load()),
                    static_cast<unsigned long>(records_enqueued.load()),static_cast<unsigned long>(records_dequeued.load()),
                    s.append_accepted,s.verified_rows,s.verified_files,static_cast<unsigned>(verified.bytes),
                    static_cast<unsigned long>(verified.crc32),clean,static_cast<unsigned long>(storage_queue_drops.load()),
                    static_cast<unsigned long>(storage_internal_drops.load()),static_cast<unsigned long>(acquisition_exhausted.load()),
                    static_cast<unsigned long>(storage_queue_peak.load()),static_cast<unsigned>(remaining),writer.has_pending(),
                    s.errors,s.uncertain_records,s.replayed_records,s.retried_records,s.verify_failures,unmount);
                xEventGroupSetBits(events,bench_queue_done);
                for (;;) vTaskDelay(pdMS_TO_TICKS(1000));
#endif
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
                const auto session = experiment_observation();
                const auto& verified = backend.last_verified_segment();
                experiment_record.start_us = session.start_us;
                experiment_record.stop_us = session.stop_us;
                portENTER_CRITICAL(&snapshot_lock); experiment_record.last_producer_ack_us = experiment_producers_done_us; portEXIT_CRITICAL(&snapshot_lock);
                experiment_record.stop_reason = experiment::reason(session.stopped_by);
                experiment_record.produced = records_produced.load(); experiment_record.enqueued = records_enqueued.load();
                experiment_record.dequeued = records_dequeued.load(); experiment_record.accepted = s.append_accepted; experiment_record.verified_rows = s.verified_rows;
                experiment_record.queue_drop = storage_queue_drops.load(); experiment_record.internal_drop = storage_internal_drops.load();
                experiment_record.errors = s.errors; experiment_record.uncertain = s.uncertain_records; experiment_record.replay = s.replayed_records;
                experiment_record.csv_verified = s.verified_files == 1 && !s.verify_failures && verified.rows == s.verified_rows && !std::strcmp(verified.path,experiment_csv);
                experiment_record.csv_bytes = experiment_record.csv_verified ? verified.bytes : 0;
                experiment_record.csv_crc = experiment_record.csv_verified ? verified.crc32 : 0;
                experiment_record.storage_clean = clean;
                experiment_record.i2c_errors = i2c_errors.load(); experiment_record.lock_timeouts = i2c_timeouts.load();
                experiment_record.top_valid = imu_valid[0].load(); experiment_record.toe_valid = imu_valid[1].load();
                experiment_record.sensor_errors = static_cast<std::uint64_t>(imu_failed[0].load())+imu_failed[1].load();
                for (unsigned i = 0; i < 3; ++i) { experiment_record.soil_valid[i] = soil_valid[i].load(); experiment_record.sensor_errors += soil_failed[i].load(); }
                const auto metadata_start = static_cast<std::uint64_t>(esp_timer_get_time());
                const bool metadata_ok = experiment_metadata.save(experiment_record,true);
                // Metadata is extra file I/O, included in the same finite stop budget.
                const bool within_budget = static_cast<std::uint64_t>(esp_timer_get_time())-capture.requested_stop_us <= 120000000ULL;
                const bool sensors_clean = !i2c_errors.load() && !i2c_timeouts.load() && !imu_failed[0].load() && !imu_failed[1].load() &&
                    !soil_failed[0].load() && !soil_failed[1].load() && !soil_failed[2].load() && imu_valid[0].load() && imu_valid[1].load() &&
                    soil_valid[0].load() && soil_valid[1].load() && soil_valid[2].load();
                portENTER_CRITICAL(&snapshot_lock);
                const bool transitioned = experiment_session.complete(clean && sensors_clean,experiment_begin_ok && metadata_ok && within_budget);
                portEXIT_CRITICAL(&snapshot_lock);
                const bool accepted = transitioned && clean && sensors_clean && experiment_begin_ok && metadata_ok && within_budget;
                ESP_LOGW(tag,"EXPERIMENT_%s id=%s reason=%s requested_s=%u actual_duration_us=%" PRIu64 " last_producer_ack_us=%" PRIu64 " csv_verified=%d metadata_verified=%d metadata_path=%s metadata_error=%d metadata_bytes=%u metadata_crc32=%08lx metadata_wall_us=%" PRIu64 " within_stop_budget=%d storage_clean=%d sensors_clean=%d; no hardware/calibration PASS",
                    accepted ? "FINALIZED" : "FINALIZE_FAILED",experiment_id,experiment::reason(session.stopped_by),session.seconds,session.stop_us-session.start_us,
                    experiment_record.last_producer_ack_us,experiment_record.csv_verified,metadata_ok && experiment_begin_ok,experiment_metadata.path(),experiment_metadata.last_error(),
                    static_cast<unsigned>(experiment_metadata.bytes()),static_cast<unsigned long>(experiment_metadata.crc32()),static_cast<std::uint64_t>(esp_timer_get_time())-metadata_start,within_budget,clean,sensors_clean);
#endif
            }
            vTaskDelay(pdMS_TO_TICKS(1000)); continue;
        }
        service_budget.observe(static_cast<std::uint64_t>(esp_timer_get_time()) - service_start,
            writer.last_operation() == storage::Operation::AppendAccepted);
        if (writer.recovering()) {
            service_budget.reset(); vTaskDelay(pdMS_TO_TICKS(50));
        } else {
            const auto action = writer.last_operation() == storage::Operation::None && !queue_waited
                ? policy::StorageServiceAction::Yield
                : service_budget.action(uxQueueMessagesWaiting(storage_queue), config::storage_catchup_queue_rows);
            portENTER_CRITICAL(&storage_trace_lock);
            storage_latency.attach_action(1U + static_cast<unsigned>(action));
            portEXIT_CRITICAL(&storage_trace_lock);
            if (action == policy::StorageServiceAction::CatchUp) storage_catchup_grants.fetch_add(1);
            if (action == policy::StorageServiceAction::Yield) {
                service_budget.reset();
                const auto sleep_start = static_cast<std::uint64_t>(esp_timer_get_time());
                vTaskDelay(1); // real blocked yield remains, even during sustained backlog
                storage_service_yields.fetch_add(1);
                storage_service_sleep_us.fetch_add(bounded_us(esp_timer_get_time() - sleep_start));
            }
        }
    }
}
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
void print_toe_request(const char* window, const drivers::toe_trace::Request& r) {
    ESP_LOGI(tag, "TOE_TRACE_READ window=%s seq=%lu task=ImuTask origin=%c address=0x69 reg=0x2d len=1"
        " request_us=%" PRIu64 " sdk_begin_us=%" PRIu64 " sdk_end_us=%" PRIu64 " end_us=%" PRIu64
        " sdk_entered=%d result=%ld status_present=%d status=0x%02x data_ready=%d"
        " last_edge_us=%" PRIu64 " last_valid_us=%" PRIu64,
        window, static_cast<unsigned long>(r.seq), r.origin, r.request_us, r.sdk_begin_us, r.sdk_end_us, r.end_us,
        r.sdk_entered, static_cast<long>(r.result), r.status_present, r.status,
        r.status_present ? ((r.status & 0x08) ? 1 : 0) : -1, r.last_edge_us, r.last_valid_us);
    vTaskDelay(1); // let idle run between lines; exporter runs after storage terminal
}
void export_toe_trace(const policy::CaptureObservation& capture, const IrqObservation& irq) {
    std::uint64_t start_request_us;
    portENTER_CRITICAL(&snapshot_lock);
    start_request_us = toe_start_request_us;
    portEXIT_CRITICAL(&snapshot_lock);
    const auto elapsed = capture.requested_stop_us - capture.started_us;
    const auto abnormal = drivers::toe_trace::Trace::rate_abnormal(irq.capture_edges, elapsed);
    ESP_LOGI(tag, "TOE_TRACE_BEGIN schema=1 experiment_id=%s start_request_us=%" PRIu64
        " begin_us=%" PRIu64 " stop_us=%" PRIu64 " rising=%lu falling=NOT_CAPTURED"
        " gpio_irq_total=%lu capture_rising=%lu saved_edges=%u requests=%lu first=%u before=%u after=%u"
        " first_sdk_error_seq=%lu threshold_hz=500 rate_abnormal=%d",
        experiment_id, start_request_us, capture.started_us, capture.requested_stop_us,
        static_cast<unsigned long>(irq.edges), static_cast<unsigned long>(irq.edges),
        static_cast<unsigned long>(irq.capture_edges), static_cast<unsigned>(toe_status_trace.edge_count),
        static_cast<unsigned long>(toe_status_trace.total_requests), static_cast<unsigned>(toe_status_trace.first_count),
        static_cast<unsigned>(toe_status_trace.before_count), static_cast<unsigned>(toe_status_trace.after_count),
        static_cast<unsigned long>(toe_status_trace.first_error_seq), abnormal);
    vTaskDelay(1);
    if (abnormal) {
        ESP_LOGW(tag, "TOE_IRQ_RATE_ABNORMAL capture_rising=%lu window_us=%" PRIu64 " threshold_hz=500",
            static_cast<unsigned long>(irq.capture_edges), elapsed);
        vTaskDelay(1);
    }
    for (std::size_t i = 0; i < toe_status_trace.edge_count; ++i) {
        const auto& row = toe_status_trace.edges[i];
        ESP_LOGI(tag, "TOE_TRACE_IRQ irq=%lu us=%" PRIu64 " gpio=5 trigger=RISING sampled_level=%d",
            static_cast<unsigned long>(row.irq_number), row.us, row.level_high);
        vTaskDelay(1);
    }
    for (std::size_t i = 0; i < toe_status_trace.first_count; ++i) print_toe_request("first", toe_status_trace.first[i]);
    for (std::size_t i = 0; i < toe_status_trace.before_count; ++i) print_toe_request("before", toe_status_trace.before[i]);
    if (toe_status_trace.first_error_seq) print_toe_request("error", toe_status_trace.first_error);
    for (std::size_t i = 0; i < toe_status_trace.after_count; ++i) print_toe_request("after", toe_status_trace.after[i]);
    ESP_LOGI(tag, "TOE_TRACE_END schema=1 experiment_id=%s", experiment_id);
}
#endif
#ifdef CONFIG_NODE01_RELIABILITY_OTA
std::atomic<bool> task_stalled{false};
bool maintenance_stop() {
    const auto now = static_cast<uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL(&snapshot_lock);
    const bool ok = capture_window.request_stop(now) || capture_window.observation().stop_requested;
    portEXIT_CRITICAL(&snapshot_lock);
    return ok;
}
bool storage_closed() {
    portENTER_CRITICAL(&snapshot_lock);
    const bool drained_producers = capture_window.drained_producers(producer_mask);
    const auto obs = storage_observation;
    portEXIT_CRITICAL(&snapshot_lock);
    if (!drained_producers) return false;
    const bool strict_sd_done = obs.finished && !obs.active && !obs.pending && !obs.verifying &&
        !obs.stats.verification_abandoned && !obs.stats.errors;
    if (strict_sd_done && uxQueueMessagesWaiting(storage_queue) == 0) return true;
    return !config::storage_required_for_capture && !obs.active &&
        !obs.pending && !obs.verifying && obs.stats.append_accepted == 0;
}
void sample_health() {
    if (!reliability::pending()) return;
    const auto bits = xEventGroupGetBits(events);
    constexpr auto mask = event::IMU_TOP_OK | event::IMU_TOE_OK | event::SOIL_OK;
    reliability::Health h{};
    h.sensors = (bits & mask) == mask;
    h.aborted = bits & startup_aborted;
#ifdef CONFIG_NODE01_NETWORK_ENABLE
    h.network_required = true;
#endif
    h.wifi = bits & event::WIFI_UP;
    h.mqtt = bits & event::MQTT_UP;
    h.enqueued = telemetry_enqueued.load();
    h.heap = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    h.stack = UINT32_MAX;
    for (const auto handle : handles) {
        if (handle) h.stack = std::min<unsigned>(h.stack, uxTaskGetStackHighWaterMark(handle));
    }
    static std::array<uint32_t, count> last_count{};
    static std::array<uint64_t, count> last_change{};
    const auto now = uptime_ms();
    for (unsigned i = 0; i < count; ++i) {
        if (!handles[i] || i == index(TaskId::Alarm) || i == index(TaskId::UiHealth)) continue;
        const auto current = progress[i].load();
        if (!last_change[i] || current != last_count[i]) { last_change[i] = now; last_count[i] = current; }
        if (now - last_change[i] >= config::progress_stall_ms) h.stalled = true;
    }
    h.stalled = h.stalled || task_stalled.load();
    reliability::observe(h);
}
#endif
void service_tft(drivers::TftSt7735& tft, bool& tft_inited, std::uint64_t& next_tft_us) {
    if (!events) return;
    const auto bits_now = xEventGroupGetBits(events);
    if (!(bits_now & (capture_ready | startup_aborted))) return;
    if (!tft_inited) {
        tft_inited = true;
        tft.init();
        next_tft_us = 0;
    }
    if (!tft.ready()) return;
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    if (next_tft_us != 0 && now < next_tft_us) return;
    next_tft_us = now + 1000000ULL;

    LocalAlarmReport alarm_copy{};
    portENTER_CRITICAL(&snapshot_lock);
    alarm_copy = local_alarm_report;
    portEXIT_CRITICAL(&snapshot_lock);

    const auto sys = system_events();
    drivers::TftDashboard dash{};
    dash.alarm_state = alarm_copy.state;
    dash.alarm_reason = alarm_copy.reason;
    dash.sandbox_sources = alarm_copy.sandbox_sources;
    dash.tilt_valid_mask = alarm_copy.tilt_valid_mask;
    dash.wifi_up = (sys & event::WIFI_UP) != 0;
    dash.mqtt_up = (sys & event::MQTT_UP) != 0;
    dash.sd_ok = (sys & event::SD_OK) != 0;
    dash.led_on = alarm_copy.led;
    dash.buzzer_on = alarm_copy.buzzer;
    dash.fault_mask = alarm_copy.fault_mask;
    dash.tilt_top = alarm_copy.tilt_deg[0];
    dash.tilt_toe = alarm_copy.tilt_deg[1];
    dash.sandbox = config::shared_alarm_rules || config::diagnostic_mode == diagnostic::Mode::SandboxExperiment;
    dash.alarm_collecting_baseline = alarm_copy.alarm_collecting_baseline;
    const auto snap = sensor_snapshot();
    const auto samples = wetting_samples(snap, static_cast<std::uint64_t>(esp_timer_get_time()));
    for (unsigned channel = 0; channel < samples.size(); ++channel) {
        if (samples[channel]) {
            dash.soil_wet[channel] = std::clamp(*samples[channel], 0.0f, 100.0f);
            dash.soil_valid_mask |= 1U << channel;
            if (*samples[channel] < 0.0f || *samples[channel] > 100.0f)
                dash.soil_clipped_mask |= 1U << channel;
        }
    }
    dash.i2c_errors = i2c_errors.load();
    tft.render(dash);
}

void health_task(void*) {
    await_start();
    drivers::TftSt7735 tft;
    bool tft_inited = false;
    std::uint64_t next_tft_us = 0;
    const auto observation_start = uptime_ms();
    std::array<policy::ProgressWatch, count> watches{
        policy::ProgressWatch(observation_start), policy::ProgressWatch(observation_start),
        policy::ProgressWatch(observation_start), policy::ProgressWatch(observation_start),
        policy::ProgressWatch(observation_start), policy::ProgressWatch(observation_start),
        policy::ProgressWatch(observation_start), policy::ProgressWatch(observation_start)};
    std::array<std::uint32_t, 2> previous_valid{};
    std::array<bool, 2> fallback_notice_printed{}, error_notice_printed{};
    std::uint32_t previous_loops = 0, previous_produced = 0, previous_enqueued = 0, previous_dequeued = 0, previous_queue_drop = 0, previous_event_wakes = 0;
    std::array<std::uint32_t, 2> previous_edges{};
    std::uint64_t previous_us = 0, previous_appended = 0;
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
    bool toe_trace_exported = false;
#endif
    // Single HealthTask owns these fixed snapshots. Keep the larger diagnostic
    // copies off its stack; no I/O is performed while snapshot_lock is held.
    static StorageObservation observed_storage;
    static StorageIoObservation io;
    static policy::StoragePressureSnapshot pressure;
    static policy::StorageLatency latency;
    static policy::I2cLockTrace lock_trace;
    std::uint64_t printed_io_event = 0, printed_lock_timeouts = 0;
    std::uint64_t printed_pressure_entries = 0, printed_pressure_drops = 0, printed_long_io = 0;
    static std::array<drivers::I2cDeviceDiagnostics, 3> device;
    static std::array<drivers::ImuDiagnostic, 2> imu_debug;
    static std::array<IrqObservation, 2> irq_debug;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
    std::uint64_t next_health_us = 0;
#endif
    for (;;) {
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        const auto service_now = static_cast<std::uint64_t>(esp_timer_get_time());
        if (finite_trace_printed && next_health_us && service_now < next_health_us) {
            if (finite_output.pending()) {
                service_finite_i2c_trace(); // <=4 complete lines, <=20ms between-line budget
                vTaskDelay(1); // real Blocked state allows IDLE0; taskYIELD is insufficient
            } else {
                const auto left_ms = static_cast<unsigned>((next_health_us-service_now+999)/1000);
                vTaskDelay(drivers::timing::guarded_wait_ticks(left_ms, configTICK_RATE_HZ));
            }
            continue;
        }
#endif
        mark_progress(TaskId::UiHealth);
        // Capture counters BEFORE UART output. The old print-by-print reads
        // drifted across hundreds of milliseconds of logging. This is a short
        // diagnostic observation window, not an atomic transaction with producers.
        const auto now_us = static_cast<std::uint64_t>(esp_timer_get_time());
        const auto interval = previous_us ? now_us - previous_us : 0;
        const auto observed_risk = risk_snapshot();
        const auto observed_sensors = sensor_snapshot();
        const auto capture = capture_observation();
        const auto event_wakes = imu_event_wakes.load();
        std::array<std::uint32_t, 2> consumed{}, stale{}, deferred{}, services{}, irq_empty{}, fallbacks{}, coalesced{};
        for (unsigned i = 0; i < 2; ++i) {
            // Copy before UART output. Read consumed before raw edges so the
            // pending subtraction cannot underflow if acquisition advances.
            consumed[i] = imu_irq_consumed[i].load(); stale[i] = imu_irq_stale[i].load();
            deferred[i] = imu_irq_deferred[i].load(); services[i] = imu_irq_services[i].load();
            irq_empty[i] = imu_irq_empty[i].load(); fallbacks[i] = imu_irq_fallbacks[i].load();
            coalesced[i] = imu_irq_coalesced[i].load(); irq_debug[i] = irq_observation(i);
        }
        sensor_bus.copy_diagnostics(device); // fixed static destination, no large by-value stack temporary
        std::array<std::uint32_t, 2> valid{}, errors{}, empty{}, gap{}, read_max{};
        std::array<std::uint32_t, 3> soil_good{}, soil_bad{};
        std::array<std::uint32_t, count> cycles{};
        std::array<unsigned, count> stack{};
        for (unsigned i = 0; i < 2; ++i) {
            valid[i] = imu_valid[i].load(); errors[i] = imu_failed[i].load(); empty[i] = imu_no_data[i].load();
            gap[i] = imu_max_gap_us[i].load(); read_max[i] = imu_read_max_us[i].load();
        }
        for (unsigned i = 0; i < 3; ++i) { soil_good[i] = soil_valid[i].load(); soil_bad[i] = soil_failed[i].load(); }
        for (unsigned i = 0; i < count; ++i) if (handles[i]) {
            cycles[i] = progress[i].load(); stack[i] = uxTaskGetStackHighWaterMark(handles[i]);
        }
        const auto produced = records_produced.load(), enqueued = records_enqueued.load(), dequeued = records_dequeued.load();
        const auto drops = storage_queue_drops.load(), internal_drops = storage_internal_drops.load();
        const auto storage_disabled = records_storage_disabled.load();
        const auto service_yields = storage_service_yields.load(), service_sleep = storage_service_sleep_us.load();
        const auto exhausted = acquisition_exhausted.load();
        const auto queue_depth = uxQueueMessagesWaiting(storage_queue);
        const auto queue_peak = storage_queue_peak.load();
        const auto lock_wait = i2c_lock_wait_us.exchange(0), lock_wait_max = i2c_lock_wait_max_us.load();
        const auto held = i2c_busy_us.exchange(0), held_max = i2c_max_transfer_us.load();
        const auto bus_errors = i2c_errors.load(), lock_timeouts = i2c_timeouts.load();
        const auto tick_no_delay = imu_tick_no_delay.load(), boundaries = imu_boundary_hits.load();
        const auto misses = imu_deadline_misses.load(), over_budget = imu_cycle_over_budget.load();
        const auto risk_misses = risk_deadline_misses.load(), alarm_drops = queue_overflows.load();
        const auto cycle_max = imu_cycle_max_us.load(), period_max = imu_start_period_max_us.load();
        portENTER_CRITICAL(&snapshot_lock);
        observed_storage = storage_observation;
        io = storage_io;
        storage_pressure.copy_snapshot(pressure, esp_timer_get_time());
        imu_debug = imu_diagnostic_observation;
        portEXIT_CRITICAL(&snapshot_lock);
        portENTER_CRITICAL(&storage_trace_lock);
        storage_latency.copy_into(latency);
        portEXIT_CRITICAL(&storage_trace_lock);
        portENTER_CRITICAL(&i2c_trace_lock);
        i2c_lock_trace.copy_into(lock_trace);
        portEXIT_CRITICAL(&i2c_trace_lock);
        auto rate = [&](std::uint64_t delta) { return interval ? delta * 1000000.0 / interval : 0.0; };
        const auto active_us = policy::capture_overlap_us(previous_us, now_us, capture);
        auto active_rate = [&](std::uint64_t delta) { return active_us ? delta * 1000000.0 / active_us : 0.0; };
        for (unsigned i = 0; i < 2; ++i) {
            const auto& sample = observed_sensors.imu[i];
            if (sample.validity != sampling::Validity::Valid ||
                !policy::fresh(sample.acquired_uptime_us, now_us, config::imu_liveness_us))
                set_observed(i ? event::IMU_TOE_OK : event::IMU_TOP_OK, false);
        }
        for (const auto& sample : observed_sensors.soil)
            if (sample.validity != sampling::Validity::Valid ||
                !policy::fresh(sample.acquired_uptime_us, now_us, config::soil_liveness_us)) set_observed(event::SOIL_OK, false);

        ESP_LOGI(tag, "DIAG_V6 mode=%s source=%s observed_us=%" PRIu64 " window_us=%" PRIu64 " risk=%s calibration=NOT_READY event_bits=0x%lx heap_free=%lu",
            diagnostic::name(config::diagnostic_mode), diagnostic::source(config::diagnostic_mode),
            now_us, interval, observed_risk.risk.sensor_score ? "VALID" : "null",
            static_cast<unsigned long>(system_events()), static_cast<unsigned long>(esp_get_free_heap_size()));
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
        const unsigned reported_seconds = experiment_observation().seconds;
#else
        constexpr unsigned reported_seconds = config::capture_seconds;
#endif
        ESP_LOGI(tag, "CAPTURE started=%d stop_requested=%d producers_done=0x%lx start_us=%" PRIu64 " requested_stop_us=%" PRIu64 " duration_s=%u storage_finished=%d; do not disconnect before finalized/explicit blocked",
            capture.started, capture.stop_requested, static_cast<unsigned long>(capture.producers_done), capture.started_us,
            capture.requested_stop_us, reported_seconds, observed_storage.finished);
        for (unsigned i = 0; i < 2; ++i)
            ESP_LOGI(tag, "IMU_%s valid=%lu error=%lu no_new_data=%lu observed_hz=%.2f max_gap_us=%lu read_max_us=%lu rate_basis=HEALTH_INTERVAL",
                i ? "TOE" : "TOP", static_cast<unsigned long>(valid[i]), static_cast<unsigned long>(errors[i]),
                static_cast<unsigned long>(empty[i]), rate(static_cast<std::uint32_t>(valid[i] - previous_valid[i])),
                static_cast<unsigned long>(gap[i]), static_cast<unsigned long>(read_max[i]));
        for (unsigned i = 0; i < 2; ++i) {
            const auto& d = imu_debug[i];
            ESP_LOGI(tag, "IMU_READ_STAGE site=%s latest=%s status_seen=%d status=0x%02x attempts=%" PRIu64 " status_fail=%" PRIu64 " ready_raw_fail=%" PRIu64 " invalid_raw=%" PRIu64 " empty=%" PRIu64,
                i ? "TOE" : "TOP", drivers::imu_stage_name(d.stage), d.status_observed, d.status,
                d.attempts, d.status_failures, d.ready_data_read_failures, d.invalid_raw_codes, d.empty_polls);
            ESP_LOGI(tag, "IMU_IRQ site=%s enabled=%d observed_edges=%lu startup_edges=%lu capture_edges=%lu suppressed_unarmed=%lu edge_hz=%.2f serviced=%lu irq_empty=%lu fallback=%lu coalesced_edges=%lu last_edge_us=%" PRIu64 "; disabled GPIO edges unobservable; latched edges cannot count hidden overruns",
                i ? "TOE" : "TOP", irq_debug[i].enabled, static_cast<unsigned long>(irq_debug[i].edges),
                static_cast<unsigned long>(irq_debug[i].startup_edges), static_cast<unsigned long>(irq_debug[i].capture_edges),
                static_cast<unsigned long>(irq_debug[i].suppressed_unarmed),
                rate(static_cast<std::uint32_t>(irq_debug[i].capture_edges - previous_edges[i])),
                static_cast<unsigned long>(services[i]), static_cast<unsigned long>(irq_empty[i]),
                static_cast<unsigned long>(fallbacks[i]), static_cast<unsigned long>(coalesced[i]), irq_debug[i].last_edge_us);
            ESP_LOGI(tag, "IMU_IRQ_BUDGET site=%s notify_claims=%lu notify_coalesced=%lu stale_notifications=%lu deferred_notifications=%lu consumed_edges=%lu pending_edges=%lu; raw ISR edges retained, one read/site/frame including fallback",
                i ? "TOE" : "TOP", static_cast<unsigned long>(irq_debug[i].notify_claims),
                static_cast<unsigned long>(irq_debug[i].notify_coalesced), static_cast<unsigned long>(stale[i]),
                static_cast<unsigned long>(deferred[i]), static_cast<unsigned long>(consumed[i]),
                static_cast<unsigned long>(static_cast<std::uint32_t>(irq_debug[i].capture_edges - consumed[i])));
            ESP_LOGI(tag, "IMU_CAPTURE_RATE site=%s active_overlap_us=%" PRIu64 " health_interval_us=%" PRIu64 " valid_count_hz=%.2f irq_count_hz=%.2f; count/window estimate, zero active denominator means unavailable",
                i ? "TOE" : "TOP", active_us, interval,
                active_rate(static_cast<std::uint32_t>(valid[i] - previous_valid[i])),
                active_rate(static_cast<std::uint32_t>(irq_debug[i].capture_edges - previous_edges[i])));
        }
        for (unsigned i = 0; i < 2; ++i) {
            policy::ImuNotice notice;
            if (!fallback_notice_printed[i] && imu_first_fallback[i].read(imu_notice_critical, notice)) {
                fallback_notice_printed[i] = true;
                ESP_LOGW(tag, "IMU_IRQ_FALLBACK site=%s init_ok=%d observed_us=%" PRIu64 " deferred=UiHealthTask; inspect init/status/IRQ evidence; polling is not event acceptance",
                    i ? "TOE" : "TOP", notice.initialized, notice.observed_us);
            }
            if (!error_notice_printed[i] && imu_first_read_error[i].read(imu_notice_critical, notice)) {
                error_notice_printed[i] = true;
                ESP_LOGE(tag, "IMU_%s_READ %s init_ok=%d attempt_us=%" PRIu64 " deferred=UiHealthTask; see stage/SDK diagnostics",
                    i ? "TOE" : "TOP", esp_err_to_name(notice.error), notice.initialized, notice.observed_us);
            }
        }
        ESP_LOGI(tag, "IMU_SERVICE event_wakes=%lu wake_hz=%.2f rate_basis=HEALTH_INTERVAL; loops below are 100Hz supervisory frames, not task wake count; cycle work excludes notification wait",
            static_cast<unsigned long>(event_wakes), rate(static_cast<std::uint32_t>(event_wakes - previous_event_wakes)));
        ESP_LOGI(tag, "%s loops=%lu loop_hz=%.2f tick_no_delay=%lu boundary=%lu imu_deadline_misses=%lu work_over_10ms=%lu cycle_max_us=%lu start_period_max_us=%lu",
            config::sensors_enabled ? "IMU_TIMING" : "STORAGE_TEST_TIMING_SYNTHETIC",
            static_cast<unsigned long>(cycles[index(TaskId::Imu)]),
            rate(static_cast<std::uint32_t>(cycles[index(TaskId::Imu)] - previous_loops)),
            static_cast<unsigned long>(tick_no_delay), static_cast<unsigned long>(boundaries),
            static_cast<unsigned long>(misses), static_cast<unsigned long>(over_budget),
            static_cast<unsigned long>(cycle_max), static_cast<unsigned long>(period_max));
        ESP_LOGI(tag, "IMU_FRAME_CAPTURE_RATE active_overlap_us=%" PRIu64 " loop_count_hz=%.2f; not an ODR or deadline guarantee",
            active_us, active_rate(static_cast<std::uint32_t>(cycles[index(TaskId::Imu)] - previous_loops)));
        ESP_LOGI(tag, "SOIL valid=%lu/%lu/%lu error=%lu/%lu/%lu",
            static_cast<unsigned long>(soil_good[0]), static_cast<unsigned long>(soil_good[1]), static_cast<unsigned long>(soil_good[2]),
            static_cast<unsigned long>(soil_bad[0]), static_cast<unsigned long>(soil_bad[1]), static_cast<unsigned long>(soil_bad[2]));
        ESP_LOGI(tag, "I2C errors=%lu lock_timeout=%lu wait_interval_us=%lu wait_max_us=%lu held_interval_us=%lu held_max_us=%lu",
            static_cast<unsigned long>(bus_errors), static_cast<unsigned long>(lock_timeouts),
            static_cast<unsigned long>(lock_wait), static_cast<unsigned long>(lock_wait_max),
            static_cast<unsigned long>(held), static_cast<unsigned long>(held_max));
        for (const auto& d : device)
            ESP_LOGI(tag, "I2C_DEVICE addr=0x%02x req=%" PRIu64 " sdk=%" PRIu64 " err=%" PRIu64 " timeout=%" PRIu64 " state=%" PRIu64
                " max_call_us=%" PRIu64 " last_fail=%s/0x%02x/%u err=%d sdk_entered=%d fail_us=%" PRIu64,
                d.address, d.transfers, d.sdk_calls, d.errors, d.timeouts, d.invalid_states, d.max_wall_us,
                d.last_failed_read ? "R" : "W", d.last_failed_reg, static_cast<unsigned>(d.last_failed_size),
                d.last_failed_error, d.last_failed_executed, d.last_failed_wall_us);
        for (const auto& d : device)
            ESP_LOGI(tag, "I2C_CAUSE addr=0x%02x sdk_err=%" PRIu64 " local_err=%" PRIu64 " sdk_state=%" PRIu64 " local_state=%" PRIu64 " pads_before=%d/%d pads_after=%d/%d probe=%" PRIu64 " probe_error=%d; pads are not a waveform",
                d.address, d.sdk_errors, d.local_errors, d.sdk_invalid_states, d.local_invalid_states,
                d.last_failed_lines.before_sda, d.last_failed_lines.before_scl,
                d.last_failed_lines.after_sda, d.last_failed_lines.after_scl, d.probes, d.last_probe_error);
        // Low-rate Health only. SDK recovery != conversion/sample recovery;
        // read-to-clear IMU status/sample reads and all writes are NOT retried.
        for (const auto& d : device)
            ESP_LOGI(tag, "I2C_RETRY addr=0x%02x first_errors=%" PRIu64 " first_259=%" PRIu64
                " attempts=%" PRIu64 " recovered=%" PRIu64 " failed=%" PRIu64 " retry_sdk=%" PRIu64
                " last=R/0x%02x/%u original=%d result=%d policy=SAFE_READ_ONCE; recovered is SDK read, not sample PASS",
                d.address, d.first_errors, d.first_invalid_states, d.retry_attempts, d.retry_recovered, d.retry_failed,
                d.retry_sdk_calls, d.last_retry_reg, static_cast<unsigned>(d.last_retry_size),
                d.last_retry_original_error, d.last_retry_error);
        const auto& st = observed_storage.stats;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(capture.started && capture.stop_requested && (capture.producers_done & producer_mask)==producer_mask && observed_storage.finished)
            start_finite_i2c_trace();
#endif
        ESP_LOGI(tag, "FLOW produced=%lu enqueued=%lu dequeued=%lu queue_drop=%lu index_exhausted=%lu internal_drop=%lu storage_disabled=%lu q=%u peak=%lu rate_produced=%.2f rate_enqueued=%.2f rate_dequeued=%.2f rate_appended=%.2f",
            static_cast<unsigned long>(produced), static_cast<unsigned long>(enqueued), static_cast<unsigned long>(dequeued),
            static_cast<unsigned long>(drops), static_cast<unsigned long>(exhausted), static_cast<unsigned long>(internal_drops),
            static_cast<unsigned long>(storage_disabled), static_cast<unsigned>(queue_depth),
            static_cast<unsigned long>(queue_peak), rate(static_cast<std::uint32_t>(produced-previous_produced)),
            rate(static_cast<std::uint32_t>(enqueued-previous_enqueued)),
            rate(static_cast<std::uint32_t>(dequeued-previous_dequeued)), rate(st.append_accepted-previous_appended));
        if (drops != previous_queue_drop)
            ESP_LOGE(tag, "STORAGE_QUEUE_OVERFLOW drop_delta=%lu total=%lu; RAM buffer exhausted; samples remain nonblocking",
                static_cast<unsigned long>(drops-previous_queue_drop), static_cast<unsigned long>(drops));
        ESP_LOGI(tag, "SD active=%d pending=%d verifying=%d append_accepted=%" PRIu64 " flush_accepted=%" PRIu64 " files_verified=%" PRIu64
            " errors=%" PRIu64 " uncertain=%" PRIu64 " replay=%" PRIu64 " verify_backpressure=%" PRIu64 " (verified != power-loss proof)",
            observed_storage.active, observed_storage.pending, observed_storage.verifying,
            st.append_accepted, st.flush_accepted, st.verified_files, st.errors, st.uncertain_records, st.replayed_records,
            st.verification_backpressure_steps);
        ESP_LOGI(tag, "SD_FAILURE write=%" PRIu64 " flush=%" PRIu64 " verify=%" PRIu64 " open=%" PRIu64 " recovery=%" PRIu64 " unavailable_drop=0",
            st.write_failures, st.flush_failures, st.verify_failures, st.open_failures, st.recovery_failures);
        {
            sdspi_diag_stats_t spi_diag{};
            sdspi_host_get_diag_stats(&spi_diag);
            ESP_LOGI(tag, "SD_SPI_DIAG cmd24=%lu/%lu cmd18=%lu/%lu cmd17=%lu/%lu cmd13=%lu/%lu cmd12=%lu/%lu post_cs=%lu/%lu wr_busy_max_us=%lu last_fail=(cmd=%d stage=%s r1=0x%02x rx=%02x%02x%02x%02x rc=0x%x)",
                static_cast<unsigned long>(spi_diag.cmd24_ok), static_cast<unsigned long>(spi_diag.cmd24_err),
                static_cast<unsigned long>(spi_diag.cmd18_ok), static_cast<unsigned long>(spi_diag.cmd18_err),
                static_cast<unsigned long>(spi_diag.cmd17_ok), static_cast<unsigned long>(spi_diag.cmd17_err),
                static_cast<unsigned long>(spi_diag.cmd13_ok), static_cast<unsigned long>(spi_diag.cmd13_err),
                static_cast<unsigned long>(spi_diag.cmd12_ok), static_cast<unsigned long>(spi_diag.cmd12_err),
                static_cast<unsigned long>(spi_diag.post_cs_busy_waits), static_cast<unsigned long>(spi_diag.post_cs_busy_err),
                static_cast<unsigned long>(spi_diag.write_busy_max_us),
                spi_diag.last_fail_cmd, spi_diag.last_fail_stage[0] ? spi_diag.last_fail_stage : "NONE",
                static_cast<unsigned>(spi_diag.last_fail_r1),
                static_cast<unsigned>(spi_diag.last_fail_rx[0]), static_cast<unsigned>(spi_diag.last_fail_rx[1]),
                static_cast<unsigned>(spi_diag.last_fail_rx[2]), static_cast<unsigned>(spi_diag.last_fail_rx[3]),
                static_cast<unsigned>(spi_diag.last_fail_rc));
        }
        ESP_LOGI(tag, "STORAGE_SCHED explicit_yields=%lu sleep_us=%lu append_budget=%u wall_budget_us=%u flush_rows=%u segment_rows=%u queue_capacity=%u readback_stride_rows=%u; budget excludes queue wait, checked AFTER each I/O",
            static_cast<unsigned long>(service_yields), static_cast<unsigned long>(service_sleep),
            config::storage_append_yield_rows, config::storage_work_budget_us, config::storage_flush_rows, config::effective_storage_segment_rows,
            static_cast<unsigned>(config::storage_queue_length), config::storage_readback_stride_rows);
        constexpr const char* io_names[]{"recover_inclusive", "open", "append", "flush", "close_begin", "verify_4KiB", "queue_wait"};
        // Fixed histograms provide intervals, not invented exact percentiles.
        auto print_histogram = [&](const char* operation, const policy::LatencyHistogram& histogram) {
            if (!histogram.samples()) return;
            const auto p50 = histogram.quantile(50), p95 = histogram.quantile(95), p99 = histogram.quantile(99);
            ESP_LOGI(tag, "SD_LATENCY op=%s n=%" PRIu64 " p50_us=%" PRIu64 "..%" PRIu64 " p95_us=%" PRIu64 "..%" PRIu64 " p99_us=%" PRIu64 "..%" PRIu64 " unbounded50_95_99=%d/%d/%d max_us=%" PRIu64 " over100ms=%" PRIu64 " over300ms=%" PRIu64 " over500ms=%" PRIu64 "; histogram intervals; CPU time unavailable",
                operation, histogram.samples(), p50.lower_us, p50.upper_us, p95.lower_us, p95.upper_us,
                p99.lower_us, p99.upper_us, p50.unbounded, p95.unbounded, p99.unbounded, histogram.maximum(), histogram.over100(), histogram.over300(), histogram.over500());
        };
        print_histogram("append", latency.append()); print_histogram("flush_periodic", latency.flush());
        const auto oldest_event = latency.total_events() > policy::StorageLatency::capacity ? latency.total_events() - policy::StorageLatency::capacity + 1 : 1;
        if (printed_io_event + 1 < oldest_event) {
            ESP_LOGW(tag, "SD_LONG_EVENT_GAP unseen=%" PRIu64 " oldest_retained=%" PRIu64 "; bounded ring, retain max/histograms", oldest_event-printed_io_event-1, oldest_event);
            printed_io_event = oldest_event-1;
        }
        // At most four events per Health interval; no per-record UART output.
        for (unsigned emitted=0; emitted<4 && printed_io_event<latency.total_events(); ++emitted) {
            const auto* event = latency.event(++printed_io_event);
            if (!event) continue;
            ESP_LOGW(tag, "SD_LONG_EVENT seq=%" PRIu64 " op=%s start_us=%" PRIu64 " end_us=%" PRIu64 " wall_us=%" PRIu64 " q_before=%u q_after=%u rows=%u bytes=%" PRIu64 " phase_seen=%d format_us=%" PRIu64 " fwrite_us=%" PRIu64 " fflush_us=%" PRIu64 " fsync_us=%" PRIu64 " catchups_before=%" PRIu64 " next_action=%u core=%u priority=%u ok=%d cpu_time_available=0; queue endpoints sampled, nested recover overlaps open",
                event->sequence, io_names[event->operation], event->started_us, event->finished_us, event->wall_us,
                event->queue_before, event->queue_after, event->rows, event->phases.accepted_bytes, event->phases.available,
                event->phases.format_us, event->phases.fwrite_us, event->phases.fflush_us, event->phases.fsync_us,
                event->catchups, event->action, event->core, event->priority, event->success);
        }
        if (latency.total_events()) ESP_LOGI(tag, "SD_EVENT_RING total=%" PRIu64 " historical_evictions=%" PRIu64 " context_errors=%" PRIu64 " capacity=16; eviction != unseen gap", latency.total_events(), latency.overwritten_history(), latency.context_errors());
        if (capture.started && lock_trace.acquisitions()) ESP_LOGI(tag, "I2C_LOCK_OWNERSHIP takes=%" PRIu64 " gives=%" PRIu64 " local_timeouts=%" PRIu64 " observed_acquire_to_before_give_max_us=%" PRIu64 " give_failures=%" PRIu64 " metadata_errors=%" PRIu64 "; legacy held_max is SDK callback wall, not whole ownership; FreeRTOS priority inheritance enabled, runtime effect requires trace",
            lock_trace.acquisitions(), lock_trace.releases(), lock_trace.timeouts(), lock_trace.max_observed_hold_us(), lock_trace.give_failures(), lock_trace.metadata_errors());
        auto task_name = [&](std::uintptr_t token) {
            if (!token) return "NONE";
            for (unsigned i=0;i<count;++i) if (reinterpret_cast<std::uintptr_t>(handles[i])==token) return config::tasks[i].name;
            return "OTHER";
        };
        auto print_lock_failure = [&](const char* which, const policy::LockFailure& failure) {
            const auto& waiter=failure.wait;
            ESP_LOGE(tag, "I2C_LOCK_TIMEOUT which=%s start_us=%" PRIu64 " observed_end_us=%" PRIu64 " waiter=%s waiter_priority=%u owner_before=%s owner_priority=%u owner_acquired_us=%" PRIu64 " owner_after=%s kernel_holder_after=%s last_give_task=%s last_give_us=%" PRIu64 "; SDK_NOT_ENTERED; holder observations are not an atomic wait history",
                which, waiter.started_us, failure.finished_us, task_name(waiter.waiter), waiter.priority,
                task_name(waiter.owner_before.task), waiter.owner_before.priority, waiter.owner_before.acquired_us,
                task_name(failure.owner_after.task), task_name(failure.kernel_holder_after),
                task_name(failure.last_give_attempt.task), failure.last_give_attempt.before_give_us);
        };
        if (lock_trace.timeouts()!=printed_lock_timeouts) {
            if (!printed_lock_timeouts) print_lock_failure("first",lock_trace.first());
            if (lock_trace.timeouts()>1) print_lock_failure("last",lock_trace.last());
            printed_lock_timeouts=lock_trace.timeouts();
        }
        ESP_LOGI(tag, "STORAGE_PRESSURE sampled_high=%d threshold=%u resume=%u entries=%" PRIu64 " recoveries=%" PRIu64 " high_total_us=%" PRIu64 " high_max_us=%" PRIu64 " drops=%" PRIu64 " late_samples=%" PRIu64 " catchup_grants=%lu catchup_at=%u; at most one extra 32-row/50ms quota before blocked tick yield",
            pressure.high, config::storage_pressure_high_rows, config::storage_pressure_low_rows,
            pressure.high_entries, pressure.recoveries, pressure.high_total_us, pressure.high_max_us, pressure.drops, pressure.late_samples,
            static_cast<unsigned long>(storage_catchup_grants.load()), config::storage_catchup_queue_rows);
        auto print_pressure_event = [&](const char* which, const policy::StorageQueueSample& value) {
            const char* op = value.io_operation < static_cast<unsigned>(StorageIo::Count) ? io_names[value.io_operation] : "none";
            ESP_LOGW(tag, "STORAGE_Q_EVENT which=%s observed_us=%" PRIu64 " depth_after_op=%lu has_index=%d acquisition_index=%" PRIu64 " dropped=%d io=%s io_start_us=%" PRIu64 " io_age_us=%" PRIu64 "; sampled after queue op, not atomic queue history",
                which, value.observed_us, static_cast<unsigned long>(value.depth), value.has_index, value.acquisition_index,
                value.dropped, op, value.io_started_us,
                value.io_started_us && value.observed_us >= value.io_started_us ? value.observed_us - value.io_started_us : 0);
        };
        if (pressure.high_entries != printed_pressure_entries) print_pressure_event("last_high", pressure.last_high);
        if (pressure.drops != printed_pressure_drops) {
            if (!printed_pressure_drops) print_pressure_event("first_drop", pressure.first_drop);
            if (pressure.last_drop.acquisition_index != pressure.first_drop.acquisition_index) print_pressure_event("last_drop", pressure.last_drop);
        }
        printed_pressure_entries = pressure.high_entries; printed_pressure_drops = pressure.drops;
        if (io.long_calls != printed_long_io) {
            ESP_LOGW(tag, "SD_LAST_LONG_IO calls=%" PRIu64 " op=%s started_us=%" PRIu64 " finished_us=%" PRIu64 " wall_us=%" PRIu64 "; last completed >=100ms, includes scheduling/wait; not full I/O history",
                io.long_calls, io_names[static_cast<unsigned>(io.last_long_operation)], io.last_long_started_us,
                io.last_long_finished_us, io.last_long_wall_us);
            printed_long_io = io.long_calls;
        }

        for (unsigned i = 0; i < io.timing.size(); ++i) {
            const auto& t = io.timing[i];
            ESP_LOGI(tag, "SD_IO op=%s calls=%" PRIu64 " fail=%" PRIu64 " total_us=%" PRIu64 " max_us=%lu",
                io_names[i], t.calls, t.failures, t.total_us, static_cast<unsigned long>(t.max_us));
        }
        if (io.in_flight != StorageIo::Count)
            ESP_LOGW(tag, "SD_IO_IN_FLIGHT op=%s age_us=%" PRIu64, io_names[static_cast<unsigned>(io.in_flight)],
                now_us >= io.started_us ? now_us-io.started_us : 0);
        constexpr const char* phase_names[]{"format", "fwrite", "crc", "fflush", "fsync"};
        for (unsigned i = 0; i < observed_storage.phases.size(); ++i) {
            const auto& t = observed_storage.phases[i];
            ESP_LOGI(tag, "SD_PHASE op=%s calls=%" PRIu64 " fail=%" PRIu64 " total_us=%" PRIu64 " max_us=%" PRIu64 " bytes=%" PRIu64 "; wall includes preemption/wait, not pure card or CPU time",
                phase_names[i], t.calls, t.failures, t.total_us, t.max_us, t.bytes);
        }
        ESP_LOGI(tag, "TASK_PROGRESS imu=%lu risk=%lu alarm=%lu slow=%lu comm=%lu storage=%lu health=%lu risk_miss=%lu alarm_qdrop=%lu",
            static_cast<unsigned long>(cycles[index(TaskId::Imu)]), static_cast<unsigned long>(cycles[index(TaskId::Risk)]),
            static_cast<unsigned long>(cycles[index(TaskId::Alarm)]), static_cast<unsigned long>(cycles[index(TaskId::SlowSensor)]),
            static_cast<unsigned long>(cycles[index(TaskId::CommSupervisor)]), static_cast<unsigned long>(cycles[index(TaskId::Storage)]),
            static_cast<unsigned long>(cycles[index(TaskId::UiHealth)]), static_cast<unsigned long>(risk_misses),
            static_cast<unsigned long>(alarm_drops));
        ESP_LOGI(tag, "STACK_HWM_BYTES imu=%u risk=%u alarm=%u slow=%u comm=%u storage=%u health=%u (TBD-15)",
            stack[index(TaskId::Imu)], stack[index(TaskId::Risk)], stack[index(TaskId::Alarm)], stack[index(TaskId::SlowSensor)],
            stack[index(TaskId::CommSupervisor)], stack[index(TaskId::Storage)], stack[index(TaskId::UiHealth)]);
        for (unsigned i = 0; i < count; ++i) if (handles[i] && !(startup_parked.load() & (1U << i)) &&
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
            (capture.started || (i != index(TaskId::Imu) && i != index(TaskId::SlowSensor))) &&
#endif
            !(i == index(TaskId::Imu) && (capture.producers_done & producer_imu)) &&
            !(i == index(TaskId::SlowSensor) && (capture.producers_done & producer_slow)) &&
            watches[i].observe(cycles[i], now_us/1000, config::progress_stall_ms, i == index(TaskId::Alarm))) {
#ifdef CONFIG_NODE01_RELIABILITY_OTA
                task_stalled = true;
#endif
                ESP_LOGE(tag, "TASK_NO_PROGRESS task=%s; liveness only, no unconditional watchdog feed", config::tasks[i].name);
            }
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
        const auto toe_state = experiment_observation().state;
        if (!toe_trace_exported && capture.started && capture.requested_stop_us >= capture.started_us &&
            (capture.producers_done & producer_imu) && !irq_debug[1].enabled &&
            (toe_state == experiment::State::Finalized || toe_state == experiment::State::Failed)) {
            toe_trace_exported = true;
            export_toe_trace(capture, irq_debug[1]);
        }
#endif
        previous_valid = valid; previous_loops = cycles[index(TaskId::Imu)];
        previous_produced = produced; previous_enqueued = enqueued; previous_dequeued = dequeued; previous_appended = st.append_accepted;
        previous_queue_drop = drops; previous_us = now_us;
        previous_event_wakes = event_wakes;
        for (unsigned i = 0; i < 2; ++i) previous_edges[i] = irq_debug[i].capture_edges;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if (finite_trace_printed) { // post-finalization only; capture-time Health cadence unchanged
            next_health_us = static_cast<std::uint64_t>(esp_timer_get_time()) + config::health_period_ms*1000ULL;
            if (finite_output.pending()) { vTaskDelay(1); continue; }
        }
#endif
        service_tft(tft, tft_inited, next_tft_us);
#ifdef CONFIG_NODE01_RELIABILITY_OTA
        for (unsigned elapsed = 0; elapsed < config::health_period_ms;) {
            const bool ota_pending = reliability::pending();
            const unsigned step_ms = std::min(ota_pending ? 200U : 1000U, config::health_period_ms - elapsed);
            if (ota_pending) sample_health();
            vTaskDelay(pdMS_TO_TICKS(step_ms));
            elapsed += step_ms;
            service_tft(tft, tft_inited, next_tft_us);
        }
#else
        for (unsigned elapsed = 0; elapsed < config::health_period_ms; elapsed += 1000U) {
            const unsigned step_ms = std::min(1000U, config::health_period_ms - elapsed);
            vTaskDelay(pdMS_TO_TICKS(step_ms));
            service_tft(tft, tft_inited, next_tft_us);
        }
#endif
    }
}
void cleanup_failed_start() {
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    if (experiment_console_handle) { vTaskDelete(experiment_console_handle); experiment_console_handle = nullptr; }
#endif
    if (imu_irqs_ready || gpio_service_owned) cleanup_imu_irqs();
    // Created tasks are still at startup gate, before resource access.
    for (auto& handle : handles) if (handle) { vTaskDelete(handle); handle = nullptr; }
    if (alarm_queue) { vQueueDelete(alarm_queue); alarm_queue = nullptr; }
    if (storage_queue) { vQueueDelete(storage_queue); storage_queue = nullptr; }
    if (storage_queue_payload) { heap_caps_free(storage_queue_payload); storage_queue_payload = nullptr; }
    if (storage_sync_journal) {
        storage_sync_journal->~StorageSyncJournal();
        heap_caps_free(storage_sync_journal);
        storage_sync_journal = nullptr;
    }
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
    if (bench_ads_samples) { heap_caps_free(bench_ads_samples); bench_ads_samples=nullptr; }
#endif
    sensor_bus.close();
    if (i2c_mutex) { vSemaphoreDelete(i2c_mutex); i2c_mutex = nullptr; }
    if (events) { vEventGroupDelete(events); events = nullptr; }
}
} // namespace

esp_err_t start() {
    if (started || events) return ESP_ERR_INVALID_STATE;
    events = xEventGroupCreate();
    i2c_mutex = xSemaphoreCreateMutex();
#if defined(CONFIG_NODE01_DIAG_TOE_BENCH) && !defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
    if (!events || !i2c_mutex) { cleanup_failed_start(); return ESP_ERR_NO_MEM; }
#else
#ifndef CONFIG_NODE01_TOE_BENCH_QUEUE_SD
    alarm_queue = xQueueCreate(config::alarm_queue_length, sizeof(risk_runtime::Snapshot));
#endif
    const auto queue_internal_before = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    const auto queue_largest_before = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if constexpr (config::storage_recovery_buffer) {
        constexpr auto caps = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
        storage_queue_payload = static_cast<std::uint8_t*>(heap_caps_malloc(
            config::storage_queue_length * sizeof(sampling::AcquisitionRecord), caps));
        auto* memory = heap_caps_malloc(sizeof(StorageSyncJournal), caps);
        if (memory) storage_sync_journal = new (memory) StorageSyncJournal{};
        if (storage_queue_payload && storage_sync_journal) {
            storage_queue = xQueueCreateStatic(config::storage_queue_length,
                sizeof(sampling::AcquisitionRecord), storage_queue_payload, &storage_queue_control);
        }
    } else {
        storage_queue = xQueueCreate(config::storage_queue_length, sizeof(sampling::AcquisitionRecord));
    }
    ESP_LOGI(tag, "STORAGE_QUEUE_ALLOC rows=%u record_bytes=%u payload_bytes=%u internal_free_before=%u internal_largest_before=%u internal_free_after=%u internal_largest_after=%u allocated=%d payload_memory=%s sync_journal_rows=%u",
        static_cast<unsigned>(config::storage_queue_length), static_cast<unsigned>(sizeof(sampling::AcquisitionRecord)),
        static_cast<unsigned>(config::storage_queue_length * sizeof(sampling::AcquisitionRecord)),
        static_cast<unsigned>(queue_internal_before), static_cast<unsigned>(queue_largest_before),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)),
        static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)), storage_queue != nullptr,
        config::storage_recovery_buffer ? "PSRAM" : "INTERNAL",
        storage_sync_journal ? config::storage_flush_rows : 0U);
    if (!events || !i2c_mutex || (!config::toe_bench_enabled && !alarm_queue) || !storage_queue) {
        cleanup_failed_start(); return ESP_ERR_NO_MEM;
    }
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
    if (!prepare_bench_ads_trace()) { cleanup_failed_start(); return ESP_ERR_NO_MEM; }
#endif
    ESP_LOGW(tag, "DIAGNOSTIC_MODE mode=%s source=%s sensors=%d storage=%d; not experiment/algorithm data",
#if defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
        config::bench_queue_mode,
#elif defined(CONFIG_NODE01_TOE_BENCH_SD)
        "TOE_ADS_SD_BENCH_TEST_ONLY",
#else
        config::toe_bench_ads_enabled ? "TOE_ADS_BENCH_TEST_ONLY" : diagnostic::name(config::diagnostic_mode),
#endif
        diagnostic::source(config::diagnostic_mode), config::sensors_enabled, config::storage_enabled);
    if constexpr (config::diagnostic_mode == diagnostic::Mode::SensorsOnly) {
        // The SDK's I2C_ENABLE_DEBUG_LOG compiles its NACK details and has its
        // own log-level constructor. Restrict this tag to DEBUG, not VERBOSE.
        esp_log_level_set("i2c.master", ESP_LOG_DEBUG);
        ESP_LOGW(tag, "I2C_ISOLATION SDK NACK details enabled; extra error-log overhead is TEST_ONLY");
    }
    constexpr const char* startup_name = config::startup_plan == startup::Plan::Probe ? "A_PROBE" :
        config::startup_plan == startup::Plan::ImuFirst ? "B_IMU_FIRST" : "CONCURRENT";
    ESP_LOGW(tag, "STARTUP_EXPERIMENT plan=%s probes=%d duration_s=%u; TEST_ONLY, no root-cause claim",
        startup_name, config::startup_probe, config::capture_seconds);
    ESP_LOGW(tag, "IMU_SERVICE_POLICY revision=R9 read_limit_per_site_per_frame=1 notification_claims_per_site_per_frame=1; raw GPIO ISR counts retained, pending latched edges carried to next frame; physical storm cause NOT_CONFIRMED");
    const auto bus_error = config::sensors_enabled ? sensor_bus.initialize(with_i2c_transaction) : ESP_OK;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
    if(bus_error==ESP_OK) sensor_bus.set_diagnostic_executor(finite_i2c_executor);
#endif
    if (bus_error != ESP_OK) ESP_LOGE(tag, "I2C_BUS_UNAVAILABLE %s; readings fail explicitly; no concurrent bus rebuild; local diagnostics/storage continue", esp_err_to_name(bus_error));
    if constexpr (config::startup_probe) {
        if (bus_error == ESP_OK) {
            // Bounded probes run before ANY sensor task starts, avoiding extra
            // traffic during sampling. The three addresses are frozen, no scan.
            constexpr std::array<std::uint8_t, 3> addresses{board::bus::imu_top_address, board::bus::imu_toe_address, board::bus::ads1115_address};
            startup::run_probes(true, addresses, [](std::uint8_t address) {
                ESP_LOGI(tag, "I2C_ISOLATION_PROBE addr=0x%02x result=%s TEST_ONLY; not a sample",
                    address, esp_err_to_name(sensor_bus.probe(address)));
            });
        }
    }
    const std::array<TaskFunction_t, count> entries{
        config::sensors_enabled ? imu_task : storage_test_producer, risk_task, alarm_task, slow_task,
#if defined(CONFIG_NODE01_NETWORK_ENABLE) || defined(CONFIG_NODE01_WIFI_ONLY) || defined(CONFIG_NODE01_MQTT_ONLY)
        comm_task,
#else
        nullptr,
#endif
        nullptr, storage_task, health_task};
    for (unsigned i = 0; i < count; ++i) {
        const auto& spec = config::tasks[i];
        if (!spec.enabled) {
            ESP_LOGI(tag, "%s DISABLED by capability/configuration/diagnostic mode (LoRa NOT_IMPLEMENTED)", spec.name);
            continue;
        }
        if (!entries[i] || xTaskCreatePinnedToCore(entries[i], spec.name, spec.stack_bytes,
                nullptr, spec.priority, &handles[i], spec.core) != pdPASS) {
            ESP_LOGE(tag, "task creation failed: %s", spec.name);
            cleanup_failed_start();
            return ESP_ERR_NO_MEM;
        }
        ESP_LOGI(tag, "%s CREATED core=%d priority=%u stack_bytes=%" PRIu32 " PROVISIONAL/TBD-15",
                 spec.name, static_cast<int>(spec.core), static_cast<unsigned>(spec.priority), spec.stack_bytes);
    }
#ifdef CONFIG_NODE01_SANDBOX_EXPERIMENT
    if (xTaskCreatePinnedToCore(experiment_console_task,"ExperimentConsole",4096,nullptr,2,&experiment_console_handle,0) != pdPASS) {
        cleanup_failed_start(); return ESP_ERR_NO_MEM;
    }
    ESP_LOGW(tag,"SANDBOX_EXPERIMENT_CAPTURE mode_enabled=1 auto_start=0 range_s=30..300 one_per_boot=1 calibration=NOT_READY");
#endif
#if defined(CONFIG_NODE01_TOE_BENCH_SD) && !defined(CONFIG_NODE01_TOE_BENCH_QUEUE_SD)
    static_assert(!config::storage_enabled && config::toe_bench_ads_enabled && !config::tasks[index(TaskId::CommSupervisor)].enabled);
    if (xTaskCreatePinnedToCore(bench_sd_task,"SdBenchTask",6144,nullptr,3,nullptr,0)!=pdPASS) {
        cleanup_failed_start();
        return ESP_ERR_NO_MEM;
    }
#endif
    if constexpr (config::imu_drdy_enabled) {
        const auto irq_result = setup_imu_irqs();
        ESP_LOGW(tag, "IMU_DRDY_SETUP %s GPIO_TOP=%d GPIO_TOE=%d; ODR100; registered pins remain disabled until per-site init/readback/status clear; IRQ rate != sample rate; fallback=%s",
            esp_err_to_name(irq_result), board::pin::imu_top_int1, board::pin::imu_toe_int1, imu_irqs_ready ? "timeout_counted" : "POLLING_ONLY");
    }
#ifdef CONFIG_NODE01_RELIABILITY_OTA
    if (reliability::start_console({maintenance_stop, storage_closed, handle_alarm_command}) != ESP_OK) { cleanup_failed_start(); return ESP_ERR_NO_MEM; }
#elif defined(CONFIG_NODE01_FAULT_INJECT_TEST_ONLY)
    if (reliability::start_console({nullptr, nullptr, handle_alarm_command}) != ESP_OK) { cleanup_failed_start(); return ESP_ERR_NO_MEM; }
#endif
    started = true;
    xEventGroupSetBits(events, runtime_ready);
    return ESP_OK;
}
EventBits_t system_events() { return events ? (xEventGroupGetBits(events) & ~private_runtime_bits) : 0; }
static esp_err_t i2c_transaction_impl(I2cTransaction transaction, void* context
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
    , const drivers::I2cTraceOperation* operation=nullptr, const bool* sdk_entered=nullptr
#endif
) {
    if (!i2c_mutex) return ESP_ERR_INVALID_STATE;
    if (!transaction) return ESP_ERR_INVALID_ARG;
    static_assert(configUSE_MUTEXES == 1 && INCLUDE_uxTaskPriorityGet == 1 && INCLUDE_xSemaphoreGetMutexHolder == 1);
    const auto task = reinterpret_cast<std::uintptr_t>(xTaskGetCurrentTaskHandle());
    const auto initial_priority = uxTaskPriorityGet(nullptr);
    bool acquired = false;
    std::uint64_t generation = 0;
    policy::LockWait wait;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
    lock_diagnostic::Request finite_request;
#endif
    const auto result = policy::locked_transaction([&] {
        portENTER_CRITICAL(&i2c_trace_lock);
        wait = i2c_lock_trace.before_wait(esp_timer_get_time(), task, initial_priority);
        portEXIT_CRITICAL(&i2c_trace_lock);
        const auto wait_started = esp_timer_get_time();
        wait.started_us = wait_started;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(operation) {
            const auto stamp=finite_stamp();
            // 1=start-conversion, 2=poll/result; reg/op further identify phase.
            const auto stage=stamp.task==static_cast<std::uint8_t>(TaskId::SlowSensor)?finite_ads_stage:0;
            finite_locked([&]{finite_request=finite_i2c_trace.request(stamp,*operation,
                drivers::timing::guarded_wait_ticks(config::i2c_mutex_timeout_ms,configTICK_RATE_HZ),stage);});
        }
#endif
        acquired = xSemaphoreTake(i2c_mutex,
            drivers::timing::guarded_wait_ticks(config::i2c_mutex_timeout_ms, configTICK_RATE_HZ)) == pdTRUE;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(operation) {
            const auto stamp=finite_stamp();finite_locked([&]{finite_i2c_trace.returned(finite_request,stamp,acquired);});
        }
#endif
        const auto waited = bounded_us(esp_timer_get_time() - wait_started);
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
        if (xTaskGetCurrentTaskHandle()==handles[index(TaskId::Imu)]) bench_lock_wait_us=waited;
#endif
#ifdef CONFIG_NODE01_TOE_BENCH_ADS
        if (xTaskGetCurrentTaskHandle()==handles[index(TaskId::SlowSensor)]) bench_ads_lock_wait_us=waited;
#endif
        i2c_lock_wait_us.fetch_add(waited); update_max(i2c_lock_wait_max_us, waited);
        if (!acquired) {
            i2c_timeouts.fetch_add(1);
            const auto holder = reinterpret_cast<std::uintptr_t>(xSemaphoreGetMutexHolder(i2c_mutex));
            portENTER_CRITICAL(&i2c_trace_lock);
            i2c_lock_trace.timeout(wait, esp_timer_get_time(), holder);
            portEXIT_CRITICAL(&i2c_trace_lock);
        } else {
            const auto priority = uxTaskPriorityGet(nullptr);
            portENTER_CRITICAL(&i2c_trace_lock);
            generation = i2c_lock_trace.acquired(esp_timer_get_time(), task, priority);
            portEXIT_CRITICAL(&i2c_trace_lock);
        }
        return acquired;
    }, [&] {
        const auto priority = uxTaskPriorityGet(nullptr);
        portENTER_CRITICAL(&i2c_trace_lock);
        i2c_lock_trace.before_give(generation, esp_timer_get_time(), priority);
        portEXIT_CRITICAL(&i2c_trace_lock);
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(operation) {
            const auto stamp=finite_stamp();finite_locked([&]{finite_i2c_trace.give_begin(finite_request,stamp);});
        }
#endif
        const bool gave = xSemaphoreGive(i2c_mutex) == pdTRUE;
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(operation) {
            const auto stamp=finite_stamp();finite_locked([&]{finite_i2c_trace.give_end(finite_request,stamp,gave);});
        }
#endif
        portENTER_CRITICAL(&i2c_trace_lock);
        i2c_lock_trace.released(generation, gave);
        portEXIT_CRITICAL(&i2c_trace_lock);
    }, [&] {
        const auto begin = esp_timer_get_time();
        const auto sdk_result = transaction(context);
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
        if(operation) {
            const auto stamp=finite_stamp();finite_locked([&]{finite_i2c_trace.sdk_return(finite_request,stamp,sdk_result,sdk_entered && *sdk_entered);});
        }
#endif
        const auto elapsed = static_cast<std::uint32_t>(esp_timer_get_time() - begin);
        i2c_busy_us.fetch_add(elapsed); update_max(i2c_max_transfer_us, elapsed);
        return sdk_result;
    }, ESP_ERR_TIMEOUT);
    if (acquired && result != ESP_OK) i2c_errors.fetch_add(1);
    return result;
}
esp_err_t with_i2c_transaction(I2cTransaction transaction, void* context) {
    return i2c_transaction_impl(transaction,context);
}
#ifdef CONFIG_NODE01_I2C_LOCK_DIAG_TRACE
namespace {
esp_err_t finite_i2c_executor(I2cTransaction transaction,void* context,const drivers::I2cTraceOperation& operation,const bool* entered) {
    return i2c_transaction_impl(transaction,context,&operation,entered);
}
}
#endif
void publish_imus(const std::array<sampling::ImuSample, 2>& group) {
    sensor_store.commit_imus(group);
}
void publish_soils(const std::array<sampling::SoilSample, 3>& group) {
    sensor_store.commit_soils(group);
}
sampling::SensorSnapshot sensor_snapshot() {
    return sensor_store.read();
}
risk_runtime::Snapshot risk_snapshot() {
    portENTER_CRITICAL(&snapshot_lock);
    const auto copy = risk_state;
    portEXIT_CRITICAL(&snapshot_lock);
    return copy;
}
void imu_notify_from_isr(void* context) {
    const auto site = reinterpret_cast<std::uintptr_t>(context);
    if (site > 1) return;
    const auto now = static_cast<std::uint64_t>(esp_timer_get_time());
    portENTER_CRITICAL_ISR(&irq_lock);
    ++imu_irqs[site].edges; imu_irqs[site].last_edge_us = now;
#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
    if (site == 1 && toe_trace_armed && toe_status_trace.wants_edge()) {
        toe_status_trace.note_edge({now, imu_irqs[site].edges,
                             gpio_get_level(static_cast<gpio_num_t>(board::pin::imu_toe_int1)) != 0});
    }
#endif
#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
    if (bench_armed && bench_trace[site].wants_edge())
        bench_trace[site].note_edge({now,imu_irqs[site].edges,gpio_get_level(bench_pins[site])!=0});
#endif
    const bool armed = imu_irq_gates[site].may_notify();
    const bool notify = imu_irq_gates[site].claim_notification();
    if (!armed) ++imu_irqs[site].suppressed_unarmed;
    else if (!notify) ++imu_irqs[site].notify_coalesced;
    else ++imu_irqs[site].notify_claims;
    portEXIT_CRITICAL_ISR(&irq_lock);
    if (!notify) return; // every raw edge counted; notifications explicitly coalesced per frame
    const auto handle = handles[index(TaskId::Imu)];
    if (!handle) return;
    BaseType_t wake = pdFALSE;
    xTaskNotifyFromISR(handle, 1U << site, eSetBits, &wake);
    portYIELD_FROM_ISR(wake);
}
} // namespace node::runtime

#ifdef CONFIG_NODE01_TOE_STATUS_TRACE
void node::drivers::toe_trace::observe_status_read(Request record) {
    using namespace node::runtime;
    if (xTaskGetCurrentTaskHandle() != handles[index(TaskId::Imu)] || !toe_trace_armed) return;
    record.last_edge_us = toe_previous_edge_us;
    record.last_valid_us = toe_previous_valid_us;
    record.origin = toe_read_origin;
    toe_status_trace.note_request(record);
}
#endif

#ifdef CONFIG_NODE01_DIAG_TOE_BENCH
void node::drivers::toe_trace::observe_status_read(Request record) {
    using namespace node::runtime;
    if (xTaskGetCurrentTaskHandle()!=handles[index(TaskId::Imu)]) {
        if (record.reg==0x2d) ++bench_foreign_reads;
        return;
    }
    if (!bench_armed) return;
    if (record.reg==0x2d) {
        bench_pending=record;
        bench_pending.last_edge_us=bench_last_edge_us;
        bench_pending.last_valid_us=bench_last_valid_us;
        bench_pending.lock_wait_us=bench_lock_wait_us;
        bench_pending.origin=bench_origin;
        bench_status_pending=true;
    } else if (bench_status_pending) {
        bench_pending.raw_begin_us=record.sdk_begin_us;
        bench_pending.raw_end_us=record.sdk_end_us;
        bench_pending.raw_entered=record.sdk_entered;
        bench_pending.raw_result=record.result;
    }
}
#endif

#ifdef CONFIG_NODE01_TOE_BENCH_ADS
std::uint32_t node::drivers::bench_bus::lock_wait_us() {
    using namespace node::runtime;
    return xTaskGetCurrentTaskHandle()==handles[index(TaskId::SlowSensor)] ? bench_ads_lock_wait_us : bench_lock_wait_us;
}
void node::drivers::bench_bus::observe(const Transaction& transaction) {
    node::runtime::bench_note_bus(transaction);
}
#endif
