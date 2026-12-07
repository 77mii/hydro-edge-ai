#pragma once

#include "config.h"
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <stdint.h>

enum ActuatorId : uint8_t {
    ACT_PUMP_AB_MIX   = 0,
    ACT_PUMP_FRESHWATER = 1,
    ACT_PUMP_PH_DOWN  = 2,
    ACT_FAN_INTAKE    = 3,
    ACT_FAN_EXHAUST   = 4,
    ACT_MIST_MAKER    = 5,
    ACT_GROW_LIGHT    = 6,
    ACT_COUNT         = 7
};

struct ActuationReport {
    const char* actuator_type; // e.g., "IDLE", "PUMP_AB_MIX", "PUMP_PH_DOWN", "FANS", "MIST_MAKER"
    const char* action_state;  // "ON" or "OFF"
    uint32_t    duration;      // Pulse or interval duration in seconds
    const char* triggered_by;  // "AI_AUTO", "MANUAL_OVERRIDE", "SCHEDULED"
};

namespace Actuators {

// CRITICAL BOOT SAFETY: Must be called FIRST in setup() before Serial/Wi-Fi/NVS!
// Pre-latches HIGH (OFF for Active-Low) BEFORE pinMode(pin, OUTPUT) on all 7 relays,
// then configures 25 kHz 8-bit 50% PWM on GPIO 18 & 19.
void initEarlyBootSafe();

// Attach mutex for cross-core thread safety after RTOS primitives are created
void attachMutex(SemaphoreHandle_t actuatorMutex);

// High-resolution non-blocking tick (called every 10 ms on Core 1 via esp_timer_get_time())
// Terminates expired pump pulses and bounded manual overrides without blocking.
void tickSafetyStateMachine();

// Core 1 Nutrient TinyML actuation handler (respects maintenance_mode, sensor faults,
// Safe Idle stale gating, manual overrides, post-dosing mixing lockouts, and
// AB Mix -> pH-Down chemical mutual exclusion).
void applyNutrientDecision(int nutrientClass,
                           bool maintenanceMode,
                           bool nutrientFaulted,
                           bool nutrientAiReady);

// Core 0 Climate TinyML actuation handler (respects maintenance_mode, sensor faults,
// Safe Idle stale gating, and manual overrides; controls Intake/Exhaust relays at 50% PWM & Mist).
void applyClimateDecision(int climateClass,
                          bool maintenanceMode,
                          bool climateFaulted,
                          bool climateAiReady);

// Enforce immediate safe shutoff when maintenance_mode is enabled via MQTT downlink
void enforceMaintenanceSafeState(bool maintenanceEnabled);

// Execute bounded MANUAL_OVERRIDE downlink command.
// Supports "PUMP_AB_MIX", "PUMP_FRESHWATER", "PUMP_PH_DOWN", "FAN_INTAKE",
// "FAN_EXHAUST", "FANS", "MIST_MAKER", and "GROW_LIGHT".
// Returns true if valid and executed, populating outLogEvent for QoS 1 up/actuation logging.
bool applyManualOverride(const char* actuatorTypeStr,
                         bool turnOn,
                         uint32_t durationSec,
                         ActuationReport& outLogEvent);

// Evaluate WIB (UTC+7) wall-clock schedule for GROW_LIGHT (GPIO 33).
// Returns true whenever a scheduled state transition occurs, populating outLogEvent.
bool updateGrowLightSchedule(const char* timeOnHHMM,
                             const char* timeOffHHMM,
                             ActuationReport& outLogEvent);

// Build unified actuation summary for the 0.1 Hz telemetry payload
ActuationReport getTelemetryActuationSummary(bool maintenanceMode);

} // namespace Actuators
