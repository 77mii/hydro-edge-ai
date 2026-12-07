#include "actuators.h"
#include "storage_nvs.h"
#include <esp_timer.h>
#include <string.h>
#include <strings.h>
#include <time.h>

namespace Actuators {

namespace {

constexpr uint8_t RELAY_PINS[ACT_COUNT] = {
    PIN_PUMP_AB_MIX,       // ACT_PUMP_AB_MIX
    PIN_PUMP_FRESHWATER,   // ACT_PUMP_FRESHWATER
    PIN_PUMP_PH_DOWN,      // ACT_PUMP_PH_DOWN
    PIN_FAN_INTAKE_RELAY,  // ACT_FAN_INTAKE
    PIN_FAN_EXHAUST_RELAY, // ACT_FAN_EXHAUST
    PIN_MIST_MAKER,        // ACT_MIST_MAKER
    PIN_GROW_LIGHT         // ACT_GROW_LIGHT
};

constexpr const char* ACTUATOR_NAMES[ACT_COUNT] = {
    "PUMP_AB_MIX",
    "PUMP_FRESHWATER",
    "PUMP_PH_DOWN",
    "FAN_INTAKE",
    "FAN_EXHAUST",
    "MIST_MAKER",
    "GROW_LIGHT"
};

struct RelayRuntime {
    bool     physical_on      = false;
    bool     is_pulsing       = false;
    int64_t  pulse_end_us     = 0;
    int64_t  lockout_until_us = 0;
    uint32_t last_duration_s  = 0;
    bool     override_active  = false;
    bool     override_on      = false;
    int64_t  override_end_us  = 0;
    uint32_t override_dur_s   = 0;
};

SemaphoreHandle_t s_mutex = nullptr;
RelayRuntime      s_relays[ACT_COUNT];

bool s_scheduleInitialized = false;
bool s_lastScheduledLight  = false;

// Tracks most recent AI/manual cycle actuation for the 10 s telemetry report
ActuationReport s_cycleNutrientReport = {"IDLE", "OFF", 0, "AI_AUTO"};
ActuationReport s_cycleClimateReport  = {"IDLE", "OFF", 0, "AI_AUTO"};

void writeRelayPin(ActuatorId id, bool turnOn) {
    digitalWrite(RELAY_PINS[id], turnOn ? RELAY_ON_LEVEL : RELAY_OFF_LEVEL);
    s_relays[id].physical_on = turnOn;
}

void writeFanPwmDuty(uint8_t duty) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcWrite(PIN_FAN_INTAKE_PWM, duty);
    ledcWrite(PIN_FAN_EXHAUST_PWM, duty);
#else
    ledcWrite(FAN_INTAKE_LEDC_CH, duty);
    ledcWrite(FAN_EXHAUST_LEDC_CH, duty);
#endif
}

bool isPump(ActuatorId id) {
    return (id == ACT_PUMP_AB_MIX || id == ACT_PUMP_FRESHWATER || id == ACT_PUMP_PH_DOWN);
}

uint32_t getPumpLockoutSec(ActuatorId id) {
    switch (id) {
        case ACT_PUMP_PH_DOWN:    return LOCKOUT_PH_DOWN_S;
        case ACT_PUMP_AB_MIX:     return LOCKOUT_AB_MIX_S;
        case ACT_PUMP_FRESHWATER: return LOCKOUT_FRESHWATER_S;
        default:                  return 0UL;
    }
}

void stopPumpImmediateLocked(ActuatorId id, int64_t nowUs, bool engagePostLockoutIfWasOn) {
    RelayRuntime& r = s_relays[id];
    bool wasActive = r.physical_on || r.is_pulsing;
    writeRelayPin(id, false);
    r.is_pulsing = false;
    r.pulse_end_us = 0;
    if (engagePostLockoutIfWasOn && wasActive) {
        int64_t newLockout = nowUs + static_cast<int64_t>(getPumpLockoutSec(id)) * 1000000LL;
        if (newLockout > r.lockout_until_us) {
            r.lockout_until_us = newLockout;
        }
    }
}

bool startPumpPulseLocked(ActuatorId id, uint32_t pulseSec, int64_t nowUs, bool isManual) {
    RelayRuntime& r = s_relays[id];

    // Chemical Mutual Exclusion:
    // 1. Never fire PUMP_AB_MIX and PUMP_PH_DOWN simultaneously.
    // 2. If PUMP_AB_MIX is dosing or inside its 300 s mixing lockout, block PUMP_PH_DOWN.
    if (id == ACT_PUMP_PH_DOWN) {
        const RelayRuntime& ab = s_relays[ACT_PUMP_AB_MIX];
        if (ab.physical_on || ab.is_pulsing || nowUs < ab.lockout_until_us) {
            return false;
        }
    } else if (id == ACT_PUMP_AB_MIX) {
        const RelayRuntime& phd = s_relays[ACT_PUMP_PH_DOWN];
        if (phd.physical_on || phd.is_pulsing) {
            return false;
        }
    }

    if (!isManual) {
        if (r.override_active || r.is_pulsing || nowUs < r.lockout_until_us) {
            return false;
        }
    }

    int64_t pulseEndUs   = nowUs + static_cast<int64_t>(pulseSec) * 1000000LL;
    int64_t lockoutEndUs = pulseEndUs + static_cast<int64_t>(getPumpLockoutSec(id)) * 1000000LL;

    r.is_pulsing       = true;
    r.pulse_end_us     = pulseEndUs;
    r.lockout_until_us = lockoutEndUs;
    r.last_duration_s  = pulseSec;
    writeRelayPin(id, true);
    return true;
}

bool parseActuatorName(const char* name, ActuatorId& outId, bool& outBothFans) {
    outBothFans = false;
    if (name == nullptr) {
        return false;
    }
    if (strcasecmp(name, "PUMP_AB_MIX") == 0) {
        outId = ACT_PUMP_AB_MIX;
        return true;
    }
    if (strcasecmp(name, "PUMP_FRESHWATER") == 0 || strcasecmp(name, "PUMP_FRESH_WATER") == 0) {
        outId = ACT_PUMP_FRESHWATER;
        return true;
    }
    if (strcasecmp(name, "PUMP_PH_DOWN") == 0) {
        outId = ACT_PUMP_PH_DOWN;
        return true;
    }
    if (strcasecmp(name, "FAN_INTAKE") == 0 || strcasecmp(name, "FAN_INTAKE_RELAY") == 0) {
        outId = ACT_FAN_INTAKE;
        return true;
    }
    if (strcasecmp(name, "FAN_EXHAUST") == 0 || strcasecmp(name, "FAN_EXHAUST_RELAY") == 0) {
        outId = ACT_FAN_EXHAUST;
        return true;
    }
    if (strcasecmp(name, "FANS") == 0 || strcasecmp(name, "FAN_BOTH") == 0) {
        outBothFans = true;
        outId = ACT_FAN_INTAKE;
        return true;
    }
    if (strcasecmp(name, "MIST_MAKER") == 0) {
        outId = ACT_MIST_MAKER;
        return true;
    }
    if (strcasecmp(name, "GROW_LIGHT") == 0) {
        outId = ACT_GROW_LIGHT;
        return true;
    }
    return false;
}

} // namespace

void initEarlyBootSafe() {
    // CRITICAL BOOT SAFETY: Set GPIO output register HIGH (OFF for Active-Low)
    // BEFORE enabling output driver so no relay chatters during reset.
    for (size_t i = 0; i < ACT_COUNT; ++i) {
        digitalWrite(RELAY_PINS[i], RELAY_OFF_LEVEL);
        pinMode(RELAY_PINS[i], OUTPUT);
        digitalWrite(RELAY_PINS[i], RELAY_OFF_LEVEL);
        s_relays[i] = RelayRuntime{};
    }

    // Configure 25 kHz, 8-bit fixed 50% duty cycle (128) on Fan PWM pins (GPIO 18 & 19)
#if defined(ESP_ARDUINO_VERSION_MAJOR) && (ESP_ARDUINO_VERSION_MAJOR >= 3)
    ledcAttach(PIN_FAN_INTAKE_PWM, FAN_PWM_FREQ_HZ, FAN_PWM_RES_BITS);
    ledcWrite(PIN_FAN_INTAKE_PWM, FAN_PWM_DUTY_50PCT);

    ledcAttach(PIN_FAN_EXHAUST_PWM, FAN_PWM_FREQ_HZ, FAN_PWM_RES_BITS);
    ledcWrite(PIN_FAN_EXHAUST_PWM, FAN_PWM_DUTY_50PCT);
#else
    ledcSetup(FAN_INTAKE_LEDC_CH, FAN_PWM_FREQ_HZ, FAN_PWM_RES_BITS);
    ledcAttachPin(PIN_FAN_INTAKE_PWM, FAN_INTAKE_LEDC_CH);
    ledcWrite(FAN_INTAKE_LEDC_CH, FAN_PWM_DUTY_50PCT);

    ledcSetup(FAN_EXHAUST_LEDC_CH, FAN_PWM_FREQ_HZ, FAN_PWM_RES_BITS);
    ledcAttachPin(PIN_FAN_EXHAUST_PWM, FAN_EXHAUST_LEDC_CH);
    ledcWrite(FAN_EXHAUST_LEDC_CH, FAN_PWM_DUTY_50PCT);
#endif
}

void attachMutex(SemaphoreHandle_t actuatorMutex) {
    s_mutex = actuatorMutex;
}

void tickSafetyStateMachine() {
    if (s_mutex == nullptr || xSemaphoreTake(s_mutex, pdMS_TO_TICKS(5)) != pdTRUE) {
        return;
    }

    const int64_t nowUs = esp_timer_get_time();

    for (size_t i = 0; i < ACT_COUNT; ++i) {
        ActuatorId id = static_cast<ActuatorId>(i);
        RelayRuntime& r = s_relays[i];

        // 1. Terminate completed peristaltic pump pulses at microsecond deadline
        if (r.is_pulsing && nowUs >= r.pulse_end_us) {
            writeRelayPin(id, false);
            r.is_pulsing   = false;
            r.pulse_end_us = 0;
        }

        // 2. Expire bounded MANUAL_OVERRIDE windows
        if (r.override_active && nowUs >= r.override_end_us) {
            bool wasOn = r.physical_on;
            r.override_active = false;
            r.override_end_us = 0;
            r.override_dur_s  = 0;

            if (isPump(id)) {
                stopPumpImmediateLocked(id, nowUs, wasOn);
            } else if (id != ACT_GROW_LIGHT) {
                writeRelayPin(id, false);
            } else {
                // Force schedule re-sync on next 1 Hz check for GROW_LIGHT
                s_scheduleInitialized = false;
            }
        }
    }

    xSemaphoreGive(s_mutex);
}

void applyNutrientDecision(int nutrientClass,
                           bool maintenanceMode,
                           bool nutrientFaulted,
                           bool nutrientAiReady) {
    if (s_mutex == nullptr || xSemaphoreTake(s_mutex, portMAX_DELAY) != pdTRUE) {
        return;
    }

    const int64_t nowUs = esp_timer_get_time();
    s_cycleNutrientReport = {"IDLE", "OFF", 0, "AI_AUTO"};

    // Stage 3 persistent fault OR Operator maintenance_mode forces pumps OFF immediately
    if (nutrientFaulted || maintenanceMode) {
        const ActuatorId pumps[3] = {ACT_PUMP_AB_MIX, ACT_PUMP_FRESHWATER, ACT_PUMP_PH_DOWN};
        for (size_t i = 0; i < 3; ++i) {
            ActuatorId pid = pumps[i];
            if (nutrientFaulted || !s_relays[pid].override_active) {
                s_relays[pid].override_active = false;
                stopPumpImmediateLocked(pid, nowUs, true);
            }
        }
        xSemaphoreGive(s_mutex);
        return;
    }

    // Stage 2 transient fault holds Nutrient domain in Safe Idle (no new AI dosing)
    if (!nutrientAiReady) {
        xSemaphoreGive(s_mutex);
        return;
    }

    // NutrientTree classes:
    // 0: idle, 1: dose_ab_mix (5s / 300s), 2: dose_ph_down (2s / 600s), 3: dose_fresh_water (30s / 300s)
    switch (nutrientClass) {
        case 1:
            if (startPumpPulseLocked(ACT_PUMP_AB_MIX, PULSE_AB_MIX_S, nowUs, false)) {
                s_cycleNutrientReport = {"PUMP_AB_MIX", "ON", PULSE_AB_MIX_S, "AI_AUTO"};
            }
            break;
        case 2:
            if (startPumpPulseLocked(ACT_PUMP_PH_DOWN, PULSE_PH_DOWN_S, nowUs, false)) {
                s_cycleNutrientReport = {"PUMP_PH_DOWN", "ON", PULSE_PH_DOWN_S, "AI_AUTO"};
            }
            break;
        case 3:
            if (startPumpPulseLocked(ACT_PUMP_FRESHWATER, PULSE_FRESHWATER_S, nowUs, false)) {
                s_cycleNutrientReport = {"PUMP_FRESHWATER", "ON", PULSE_FRESHWATER_S, "AI_AUTO"};
            }
            break;
        case 0:
        default:
            break;
    }

    xSemaphoreGive(s_mutex);
}

void applyClimateDecision(int climateClass,
                          bool maintenanceMode,
                          bool climateFaulted,
                          bool climateAiReady) {
    if (s_mutex == nullptr || xSemaphoreTake(s_mutex, portMAX_DELAY) != pdTRUE) {
        return;
    }

    s_cycleClimateReport = {"IDLE", "OFF", 0, "AI_AUTO"};
    writeFanPwmDuty(FAN_PWM_DUTY_50PCT);

    // Stage 3 persistent SHT20 fault, maintenance_mode, or Stage 2 Safe Idle -> Climate OFF
    if (climateFaulted || maintenanceMode || !climateAiReady) {
        const ActuatorId climActs[3] = {ACT_FAN_INTAKE, ACT_FAN_EXHAUST, ACT_MIST_MAKER};
        for (size_t i = 0; i < 3; ++i) {
            ActuatorId cid = climActs[i];
            if (climateFaulted) {
                s_relays[cid].override_active = false;
                writeRelayPin(cid, false);
            } else if (!s_relays[cid].override_active) {
                writeRelayPin(cid, false);
            }
        }
        xSemaphoreGive(s_mutex);
        return;
    }

    // ClimateTree classes:
    // 0: idle, 1: fan_needed (intake & exhaust ON at 50% PWM, mist OFF), 2: mist_needed (mist ON, fans OFF)
    bool wantFans = (climateClass == 1);
    bool wantMist = (climateClass == 2);

    if (!s_relays[ACT_FAN_INTAKE].override_active) {
        writeRelayPin(ACT_FAN_INTAKE, wantFans);
    }
    if (!s_relays[ACT_FAN_EXHAUST].override_active) {
        writeRelayPin(ACT_FAN_EXHAUST, wantFans);
    }
    if (!s_relays[ACT_MIST_MAKER].override_active) {
        writeRelayPin(ACT_MIST_MAKER, wantMist);
    }

    if (wantFans) {
        s_cycleClimateReport = {"FANS", "ON", CONTROL_CYCLE_MS / 1000UL, "AI_AUTO"};
    } else if (wantMist) {
        s_cycleClimateReport = {"MIST_MAKER", "ON", CONTROL_CYCLE_MS / 1000UL, "AI_AUTO"};
    }

    xSemaphoreGive(s_mutex);
}

void enforceMaintenanceSafeState(bool maintenanceEnabled) {
    if (!maintenanceEnabled || s_mutex == nullptr) {
        return;
    }
    if (xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        const int64_t nowUs = esp_timer_get_time();
        stopPumpImmediateLocked(ACT_PUMP_AB_MIX, nowUs, true);
        stopPumpImmediateLocked(ACT_PUMP_FRESHWATER, nowUs, true);
        stopPumpImmediateLocked(ACT_PUMP_PH_DOWN, nowUs, true);

        if (!s_relays[ACT_FAN_INTAKE].override_active) {
            writeRelayPin(ACT_FAN_INTAKE, false);
        }
        if (!s_relays[ACT_FAN_EXHAUST].override_active) {
            writeRelayPin(ACT_FAN_EXHAUST, false);
        }
        if (!s_relays[ACT_MIST_MAKER].override_active) {
            writeRelayPin(ACT_MIST_MAKER, false);
        }

        s_cycleNutrientReport = {"IDLE", "OFF", 0, "AI_AUTO"};
        s_cycleClimateReport  = {"IDLE", "OFF", 0, "AI_AUTO"};
        xSemaphoreGive(s_mutex);
    }
}

bool applyManualOverride(const char* actuatorTypeStr,
                         bool turnOn,
                         uint32_t durationSec,
                         ActuationReport& outLogEvent) {
    ActuatorId targetId = ACT_PUMP_AB_MIX;
    bool bothFans = false;
    if (!parseActuatorName(actuatorTypeStr, targetId, bothFans)) {
        return false;
    }

    if (durationSec > MAX_MANUAL_OVERRIDE_S) {
        durationSec = MAX_MANUAL_OVERRIDE_S;
    }
    // Bound manual ON pump pulses to safe ceiling (max 60 s)
    if (!bothFans && isPump(targetId) && turnOn) {
        if (durationSec == 0UL || durationSec > 60UL) {
            return false;
        }
    }

    if (s_mutex == nullptr || xSemaphoreTake(s_mutex, portMAX_DELAY) != pdTRUE) {
        return false;
    }

    const int64_t nowUs = esp_timer_get_time();
    bool applied = true;

    if (bothFans) {
        const ActuatorId fanIds[2] = {ACT_FAN_INTAKE, ACT_FAN_EXHAUST};
        writeFanPwmDuty(FAN_PWM_DUTY_50PCT);
        for (size_t i = 0; i < 2; ++i) {
            RelayRuntime& r = s_relays[fanIds[i]];
            if (durationSec > 0UL) {
                r.override_active = true;
                r.override_on     = turnOn;
                r.override_dur_s  = durationSec;
                r.override_end_us = nowUs + static_cast<int64_t>(durationSec) * 1000000LL;
            } else {
                r.override_active = false;
                r.override_end_us = 0;
                r.override_dur_s  = 0;
            }
            writeRelayPin(fanIds[i], turnOn);
        }
        outLogEvent = {"FANS", turnOn ? "ON" : "OFF", durationSec, "MANUAL_OVERRIDE"};
    } else if (isPump(targetId)) {
        RelayRuntime& r = s_relays[targetId];
        if (turnOn) {
            applied = startPumpPulseLocked(targetId, durationSec, nowUs, true);
            if (applied) {
                r.override_active = true;
                r.override_on     = true;
                r.override_dur_s  = durationSec;
                r.override_end_us = nowUs + static_cast<int64_t>(durationSec) * 1000000LL;
            }
        } else {
            stopPumpImmediateLocked(targetId, nowUs, true);
            if (durationSec > 0UL) {
                r.override_active = true;
                r.override_on     = false;
                r.override_dur_s  = durationSec;
                r.override_end_us = nowUs + static_cast<int64_t>(durationSec) * 1000000LL;
            } else {
                r.override_active = false;
                r.override_end_us = 0;
                r.override_dur_s  = 0;
            }
        }
        if (applied) {
            outLogEvent = {ACTUATOR_NAMES[targetId], turnOn ? "ON" : "OFF", durationSec, "MANUAL_OVERRIDE"};
        }
    } else {
        RelayRuntime& r = s_relays[targetId];
        if (targetId == ACT_FAN_INTAKE || targetId == ACT_FAN_EXHAUST) {
            writeFanPwmDuty(FAN_PWM_DUTY_50PCT);
        }
        if (durationSec > 0UL) {
            r.override_active = true;
            r.override_on     = turnOn;
            r.override_dur_s  = durationSec;
            r.override_end_us = nowUs + static_cast<int64_t>(durationSec) * 1000000LL;
        } else {
            r.override_active = false;
            r.override_end_us = 0;
            r.override_dur_s  = 0;
            if (targetId == ACT_GROW_LIGHT) {
                s_scheduleInitialized = false;
            }
        }
        writeRelayPin(targetId, turnOn);
        outLogEvent = {ACTUATOR_NAMES[targetId], turnOn ? "ON" : "OFF", durationSec, "MANUAL_OVERRIDE"};
    }

    xSemaphoreGive(s_mutex);
    return applied;
}

bool updateGrowLightSchedule(const char* timeOnHHMM,
                             const char* timeOffHHMM,
                             ActuationReport& outLogEvent) {
    int onMinutes  = 0;
    int offMinutes = 0;
    if (!StorageNVS::parseHHMM(timeOnHHMM, onMinutes) ||
        !StorageNVS::parseHHMM(timeOffHHMM, offMinutes)) {
        return false;
    }

    struct tm timeinfo{};
    if (!getLocalTime(&timeinfo, 0) || timeinfo.tm_year < (2024 - 1900)) {
        // Wait for valid NTP wall-clock sync before toggling 220V grow light
        return false;
    }

    int nowMinutes = timeinfo.tm_hour * 60 + timeinfo.tm_min;
    bool shouldBeOn = false;
    if (onMinutes < offMinutes) {
        shouldBeOn = (nowMinutes >= onMinutes && nowMinutes < offMinutes);
    } else if (onMinutes > offMinutes) {
        shouldBeOn = (nowMinutes >= onMinutes || nowMinutes < offMinutes);
    }

    bool transitioned = false;
    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        if (!s_relays[ACT_GROW_LIGHT].override_active) {
            if (!s_scheduleInitialized || shouldBeOn != s_lastScheduledLight ||
                s_relays[ACT_GROW_LIGHT].physical_on != shouldBeOn) {
                writeRelayPin(ACT_GROW_LIGHT, shouldBeOn);
                s_lastScheduledLight  = shouldBeOn;
                s_scheduleInitialized = true;
                outLogEvent = {"GROW_LIGHT", shouldBeOn ? "ON" : "OFF", 0UL, "SCHEDULED"};
                transitioned = true;
            }
        }
        xSemaphoreGive(s_mutex);
    }
    return transitioned;
}

ActuationReport getTelemetryActuationSummary(bool maintenanceMode) {
    ActuationReport summary = {"IDLE", "OFF", 0UL, "AI_AUTO"};
    if (s_mutex == nullptr || xSemaphoreTake(s_mutex, portMAX_DELAY) != pdTRUE) {
        return summary;
    }

    // 1. Report any active MANUAL_OVERRIDE first
    if (s_relays[ACT_FAN_INTAKE].override_active && s_relays[ACT_FAN_EXHAUST].override_active &&
        s_relays[ACT_FAN_INTAKE].override_on == s_relays[ACT_FAN_EXHAUST].override_on) {
        summary = {
            "FANS",
            s_relays[ACT_FAN_INTAKE].physical_on ? "ON" : "OFF",
            s_relays[ACT_FAN_INTAKE].override_dur_s,
            "MANUAL_OVERRIDE"
        };
        xSemaphoreGive(s_mutex);
        return summary;
    }

    for (size_t i = 0; i < ACT_COUNT; ++i) {
        if (s_relays[i].override_active) {
            summary = {
                ACTUATOR_NAMES[i],
                s_relays[i].physical_on ? "ON" : "OFF",
                s_relays[i].override_dur_s,
                "MANUAL_OVERRIDE"
            };
            xSemaphoreGive(s_mutex);
            return summary;
        }
    }

    if (maintenanceMode) {
        xSemaphoreGive(s_mutex);
        return summary;
    }

    // 2. Report nutrient dosing pulse triggered on this 0.1 Hz cycle (or still actively pulsing)
    if (strcmp(s_cycleNutrientReport.action_state, "ON") == 0) {
        summary = s_cycleNutrientReport;
        xSemaphoreGive(s_mutex);
        return summary;
    }
    const ActuatorId pumps[3] = {ACT_PUMP_AB_MIX, ACT_PUMP_PH_DOWN, ACT_PUMP_FRESHWATER};
    for (size_t i = 0; i < 3; ++i) {
        ActuatorId pid = pumps[i];
        if (s_relays[pid].is_pulsing) {
            summary = {ACTUATOR_NAMES[pid], "ON", s_relays[pid].last_duration_s, "AI_AUTO"};
            xSemaphoreGive(s_mutex);
            return summary;
        }
    }

    // 3. Otherwise report active Climate_AI actuation (FANS or MIST_MAKER), or IDLE
    summary = s_cycleClimateReport;
    xSemaphoreGive(s_mutex);
    return summary;
}

} // namespace Actuators
