/*
 * SANDBOX-01 降雨主控程序 (ESP32-WROOM-32E)
 * ------------------------------------------------------------
 * 硬件约束：
 *   - 主控: ESP32-WROOM-32E (与 NODE-01 完全独立)
 *   - 水泵 PWM 引脚: GPIO25 -> MOSFET IO/PWM -> 12V 直流水泵
 *   - PWM 参数: 1000 Hz, 8-bit (0..255)
 *   - 当前硬件无 YF-S401 流量传感器、无独立硬件急停输入
 *
 * 实验流程 (总计 120 秒):
 *   1. BASELINE  (雨前静止): 30 秒, 水泵关闭 (PWM = 0)
 *   2. SPRAYING  (降雨阶段): 30 秒, 按选定档位输出 PWM
 *   3. POST_RAIN (雨后静止): 60 秒, 水泵关闭 (PWM = 0)
 *   4. 结束自动停泵并回到 IDLE
 *
 * 档位 (仅为沙盘相对喷水强度，非自然界降雨量标定):
 *   0 = NONE   (不降雨, 0%,   duty = 0)
 *   1 = LIGHT  (小雨,   50%,  duty = 128, 历史实测 0.894 L/min)
 *   2 = MEDIUM (中雨,   70%,  duty = 179, 称重折算约 1.392 L/min)
 *   3 = HEAVY  (大雨,   100%, duty = 255, 历史实测 1.872 L/min)
 *
 * 串口命令 (115200 bps):
 *   0 / 1 / 2 / 3 : 选择档位 (仅在 IDLE 状态允许切换)
 *   S             : 启动 120s 实验 (30s 雨前 + 30s 降雨 + 60s 雨后)
 *   X             : 立即软件停止水泵并中止本场实验 (非硬件急停)
 *   P             : 查询当前状态
 */

#include <Arduino.h>

// ======================== 硬件与 PWM 参数 ========================
static constexpr uint8_t  PUMP_PWM_PIN      = 25;
static constexpr uint32_t PUMP_PWM_FREQ_HZ  = 1000;
static constexpr uint8_t  PUMP_PWM_RES_BITS = 8;
static constexpr uint8_t  PUMP_PWM_CHANNEL  = 0;      // 仅 ESP32 Arduino Core 2.x 使用
static constexpr uint32_t SERIAL_BAUD       = 115200;

// ======================== 阶段时长配置 (ms) ========================
static constexpr uint32_t BASELINE_MS       = 30000UL; // 雨前静止 30s
static constexpr uint32_t SPRAYING_MS       = 30000UL; // 降雨 30s
static constexpr uint32_t POST_RAIN_MS      = 60000UL; // 雨后静止 60s
static constexpr uint32_t PROGRESS_STEP_MS  = 5000UL;  // 每 5s 打印一次进度

// ======================== 档位定义 ========================
struct RainProfile {
  uint8_t     levelId;
  const char* name;
  uint8_t     percent;
  uint8_t     duty;       // 8-bit (0..255)
  const char* flowNote;
};

static constexpr RainProfile kProfiles[] = {
  {0, "NONE",   0,   0,   "0.000 L/min (dry baseline)"},
  {1, "LIGHT",  50,  128, "0.894 L/min (2026-10-31 measured, ~60% coverage)"},
  {2, "MEDIUM", 70,  179, "approx. 1.392 L/min (2026-12-09 tank mass loss: 696 g / 30 s, N0001560)"},
  {3, "HEAVY",  100, 255, "1.872 L/min (2026-10-31 measured)"}
};
static constexpr size_t kProfileCount = sizeof(kProfiles) / sizeof(kProfiles[0]);

// ======================== 状态机定义 ========================
enum class RunState : uint8_t {
  IDLE = 0,
  BASELINE,
  SPRAYING,
  POST_RAIN
};

static RunState gState              = RunState::IDLE;
static uint8_t  gSelectedProfileIdx = 1; // 默认选中 LIGHT (50%)，上电绝不自动启动
static uint8_t  gCurrentDuty        = 0;
static uint32_t gRunCounter         = 0;
static uint32_t gRunStartMs         = 0;
static uint32_t gPhaseStartMs       = 0;
static uint32_t gLastProgressMs     = 0;

// ======================== LEDC 兼容封装 (Core 2.x / 3.x) ========================
static void pumpPwmInitSafeOff() {
  // 先强制拉低，避免 PWM 初始化前出现高电平毛刺
  pinMode(PUMP_PWM_PIN, OUTPUT);
  digitalWrite(PUMP_PWM_PIN, LOW);

#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcAttach(PUMP_PWM_PIN, PUMP_PWM_FREQ_HZ, PUMP_PWM_RES_BITS);
  ledcWrite(PUMP_PWM_PIN, 0);
#else
  ledcSetup(PUMP_PWM_CHANNEL, PUMP_PWM_FREQ_HZ, PUMP_PWM_RES_BITS);
  ledcAttachPin(PUMP_PWM_PIN, PUMP_PWM_CHANNEL);
  ledcWrite(PUMP_PWM_CHANNEL, 0);
#endif
  gCurrentDuty = 0;
}

static void pumpSetDuty(uint8_t duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
  ledcWrite(PUMP_PWM_PIN, duty);
#else
  ledcWrite(PUMP_PWM_CHANNEL, duty);
#endif
  gCurrentDuty = duty;
}

static void pumpOff() {
  pumpSetDuty(0);
}

// ======================== 状态与日志辅助函数 ========================
static const char* stateName(RunState st) {
  switch (st) {
    case RunState::IDLE:      return "IDLE";
    case RunState::BASELINE:  return "BASELINE";
    case RunState::SPRAYING:  return "SPRAYING";
    case RunState::POST_RAIN: return "POST_RAIN";
    default:                  return "UNKNOWN";
  }
}

static uint32_t currentPhaseDurationMs() {
  switch (gState) {
    case RunState::BASELINE:  return BASELINE_MS;
    case RunState::SPRAYING:  return SPRAYING_MS;
    case RunState::POST_RAIN: return POST_RAIN_MS;
    default:                  return 0;
  }
}

static void printStartupMenu() {
  Serial.println();
  Serial.println(F("========== SANDBOX-01 降雨主控 (30s+30s+60s=120s) =========="));
  Serial.println(F("硬件: ESP32-WROOM-32E | GPIO25 | PWM 1000Hz 8-bit | 无流量计/无硬件急停"));
  Serial.println(F("命令列表 (不区分大小写):"));
  Serial.println(F("  0 : 选择 [NONE]   不降雨 (0%,   duty=0)"));
  Serial.println(F("  1 : 选择 [LIGHT]  小雨   (50%,  duty=128)"));
  Serial.println(F("  2 : 选择 [MEDIUM] 中雨   (70%,  duty=179, 称重约 1.392 L/min)"));
  Serial.println(F("  3 : 选择 [HEAVY]  大雨   (100%, duty=255)"));
  Serial.println(F("  S : 启动 120s 实验 (30s雨前静止 -> 30s降雨 -> 60s雨后静止)"));
  Serial.println(F("  X : 立即软件停泵并中止实验 (注意: 非独立硬件急停)"));
  Serial.println(F("  P : 查看当前状态与选定档位"));
  Serial.println(F("============================================================"));
}

static void printStatus() {
  const RainProfile& prof = kProfiles[gSelectedProfileIdx];
  const uint32_t nowMs = millis();

  Serial.print(F("[STATUS] uptime_ms="));
  Serial.print(nowMs);
  Serial.print(F(" state="));
  Serial.print(stateName(gState));
  Serial.print(F(" selected="));
  Serial.print(prof.levelId);
  Serial.print(F("("));
  Serial.print(prof.name);
  Serial.print(F(" "));
  Serial.print(prof.percent);
  Serial.print(F("%, duty="));
  Serial.print(prof.duty);
  Serial.print(F(") active_duty="));
  Serial.print(gCurrentDuty);

  if (gState != RunState::IDLE) {
    const uint32_t elapsedMs = nowMs - gPhaseStartMs;
    const uint32_t durMs = currentPhaseDurationMs();
    const uint32_t remainMs = (elapsedMs < durMs) ? (durMs - elapsedMs) : 0;
    Serial.print(F(" run_seq="));
    Serial.print(gRunCounter);
    Serial.print(F(" phase_elapsed_s="));
    Serial.print(elapsedMs / 1000UL);
    Serial.print(F(" phase_remain_s="));
    Serial.print((remainMs + 999UL) / 1000UL);
  }
  Serial.println();
}

// ======================== 状态转换函数 ========================
static void enterPhase(RunState nextState, uint32_t nowMs) {
  const RainProfile& prof = kProfiles[gSelectedProfileIdx];
  gState = nextState;
  gPhaseStartMs = nowMs;
  gLastProgressMs = nowMs;

  if (nextState == RunState::SPRAYING) {
    pumpSetDuty(prof.duty);
  } else {
    pumpOff();
  }

  Serial.print(F("[PHASE] uptime_ms="));
  Serial.print(nowMs);
  Serial.print(F(" run_seq="));
  Serial.print(gRunCounter);
  Serial.print(F(" phase="));
  Serial.print(stateName(nextState));
  Serial.print(F(" profile="));
  Serial.print(prof.name);
  Serial.print(F(" target_pct="));
  Serial.print(prof.percent);
  Serial.print(F(" active_duty="));
  Serial.print(gCurrentDuty);
  Serial.print(F(" duration_s="));
  Serial.println(currentPhaseDurationMs() / 1000UL);
}

static void startExperiment() {
  if (gState != RunState::IDLE) {
    Serial.println(F("[WARN] 实验正在运行中，不能重复启动；如需中止请先发送 X"));
    return;
  }

  const RainProfile& prof = kProfiles[gSelectedProfileIdx];
  const uint32_t nowMs = millis();
  gRunCounter++;
  gRunStartMs = nowMs;

  Serial.println();
  Serial.print(F("[RUN_START] uptime_ms="));
  Serial.print(nowMs);
  Serial.print(F(" run_seq="));
  Serial.print(gRunCounter);
  Serial.print(F(" rain_level="));
  Serial.print(prof.levelId);
  Serial.print(F(" profile="));
  Serial.print(prof.name);
  Serial.print(F(" pwm_pct="));
  Serial.print(prof.percent);
  Serial.print(F(" duty="));
  Serial.print(prof.duty);
  Serial.print(F(" flow_ref=\""));
  Serial.print(prof.flowNote);
  Serial.println(F("\""));

  enterPhase(RunState::BASELINE, nowMs);
}

static void softwareStopExperiment(const char* reason) {
  pumpOff();
  const uint32_t nowMs = millis();
  const RunState prev = gState;
  gState = RunState::IDLE;

  Serial.print(F("[SW_STOP] uptime_ms="));
  Serial.print(nowMs);
  Serial.print(F(" prev_state="));
  Serial.print(stateName(prev));
  Serial.print(F(" active_duty=0 reason="));
  Serial.print(reason);
  Serial.println(F(" (软件停泵已完成; 异常漏水/故障请直接断12V电源)"));
}

static void finishExperiment(uint32_t nowMs) {
  pumpOff();
  const RainProfile& prof = kProfiles[gSelectedProfileIdx];
  const uint32_t totalMs = nowMs - gRunStartMs;
  gState = RunState::IDLE;

  Serial.print(F("[RUN_FINISHED] uptime_ms="));
  Serial.print(nowMs);
  Serial.print(F(" run_seq="));
  Serial.print(gRunCounter);
  Serial.print(F(" profile="));
  Serial.print(prof.name);
  Serial.print(F(" total_ms="));
  Serial.print(totalMs);
  Serial.println(F(" active_duty=0"));
  Serial.println(F("[TIP] 请检查沙盘后方排水区水位，必要时先人工排水，等待泥土与传感器读数回稳后再开始下一场。"));
}

// ======================== 串口指令解析 ========================
static void handleSerialInput() {
  while (Serial.available() > 0) {
    const int raw = Serial.read();
    if (raw < 0) break;
    const char ch = static_cast<char>(raw);

    // 忽略回车、换行、空格和制表符
    if (ch == '\r' || ch == '\n' || ch == ' ' || ch == '\t') {
      continue;
    }

    if (ch == 'X' || ch == 'x') {
      softwareStopExperiment("USER_CMD_X");
      continue;
    }

    if (ch == 'S' || ch == 's') {
      startExperiment();
      continue;
    }

    if (ch == 'P' || ch == 'p') {
      printStatus();
      continue;
    }

    if (ch >= '0' && ch <= '3') {
      if (gState != RunState::IDLE) {
        Serial.println(F("[WARN] 运行中禁止切换档位，请先发送 X 停止当前实验"));
        continue;
      }
      const uint8_t idx = static_cast<uint8_t>(ch - '0');
      if (idx < kProfileCount) {
        gSelectedProfileIdx = idx;
        const RainProfile& prof = kProfiles[gSelectedProfileIdx];
        Serial.print(F("[SELECT] rain_level="));
        Serial.print(prof.levelId);
        Serial.print(F(" profile="));
        Serial.print(prof.name);
        Serial.print(F(" pwm="));
        Serial.print(prof.percent);
        Serial.print(F("% duty="));
        Serial.print(prof.duty);
        Serial.print(F(" | flow_ref: "));
        Serial.println(prof.flowNote);
        Serial.println(F("[READY] 确认沙盘与 NODE-01 就绪后，发送 S 开始本场 120s 实验。"));
      }
      continue;
    }

    Serial.print(F("[ERROR] 未知命令 '"));
    Serial.print(ch);
    Serial.println(F("'，请输入 0/1/2/3/S/X/P"));
  }
}

// ======================== 状态机推进 ========================
static void updateStateMachine() {
  if (gState == RunState::IDLE) {
    // 兜底确保空闲态绝对关闭水泵
    if (gCurrentDuty != 0) {
      pumpOff();
    }
    return;
  }

  const uint32_t nowMs = millis();
  const uint32_t phaseElapsedMs = nowMs - gPhaseStartMs;
  const uint32_t phaseDurMs = currentPhaseDurationMs();

  if (phaseElapsedMs >= phaseDurMs) {
    if (gState == RunState::BASELINE) {
      enterPhase(RunState::SPRAYING, nowMs);
    } else if (gState == RunState::SPRAYING) {
      enterPhase(RunState::POST_RAIN, nowMs);
    } else if (gState == RunState::POST_RAIN) {
      finishExperiment(nowMs);
    }
    return;
  }

  // 每 5 秒打印一次进度
  if (nowMs - gLastProgressMs >= PROGRESS_STEP_MS) {
    gLastProgressMs = nowMs;
    const uint32_t remainSec = (phaseDurMs - phaseElapsedMs + 999UL) / 1000UL;
    Serial.print(F("[PROGRESS] uptime_ms="));
    Serial.print(nowMs);
    Serial.print(F(" phase="));
    Serial.print(stateName(gState));
    Serial.print(F(" elapsed_s="));
    Serial.print(phaseElapsedMs / 1000UL);
    Serial.print(F(" remain_s="));
    Serial.print(remainSec);
    Serial.print(F(" active_duty="));
    Serial.println(gCurrentDuty);
  }
}

// ======================== Arduino 入口 ========================
void setup() {
  pumpPwmInitSafeOff(); // 第一时间确保水泵关闭

  Serial.begin(SERIAL_BAUD);
  // 短暂等待串口稳定，不阻塞启动
  const uint32_t t0 = millis();
  while (!Serial && (millis() - t0 < 500UL)) {
    delay(10);
  }

  Serial.println();
  Serial.println(F("[BOOT] SANDBOX-01 Rainfall Controller Ready (120s mode, Pump SAFE OFF, duty=0)"));
  printStartupMenu();
  printStatus();
}

void loop() {
  handleSerialInput();
  updateStateMachine();
}
