#pragma once

#include "config.h"
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <stddef.h>
#include <stdint.h>

enum SensorId : uint8_t {
    SENSOR_SHT20    = 0,
    SENSOR_DS18B20  = 1,
    SENSOR_PH_4502C = 2,
    SENSOR_SEN0244  = 3,
    SENSOR_COUNT    = 4
};

enum SensorHealthState : uint8_t {
    SENSOR_STATE_NORMAL = 0,
    SENSOR_STATE_STALE  = 1, // Strikes 1-2 (Stage 2: transient fault, domain in Safe Idle)
    SENSOR_STATE_FAULT  = 2  // Strike >= 3 (Stage 3: persistent fault, subsystem isolated)
};

struct SensorStatusEvent {
    const char* event_type; // "SENSOR_FAULT" or "AUTO_RESOLVED"
    const char* sensor_name;
    const char* subsystem;  // "CLIMATE" or "NUTRIENT"
    uint8_t     fault_count;
};

struct SensorSnapshot {
    // Filtered / last-valid readings
    float air_temp;
    float humidity;
    float water_temp;
    float ph;
    float tds;

    // Whether each field should be serialized as a number (true) or JSON null (false)
    bool air_temp_valid_json;
    bool humidity_valid_json;
    bool water_temp_valid_json;
    bool ph_valid_json;
    bool tds_valid_json;

    // Per-sensor state machine states
    SensorHealthState states[SENSOR_COUNT];
    uint8_t           fault_counts[SENSOR_COUNT];

    // Subsystem operational readiness & isolation flags
    bool climate_ai_ready;   // True only when SHT20 is NORMAL with valid reading
    bool climate_faulted;    // True when SHT20 is in Stage 3 SENSOR_FAULT
    bool nutrient_ai_ready;  // True only when DS18B20, PH-4502C, SEN0244 are ALL NORMAL
    bool nutrient_faulted;   // True when ANY nutrient sensor is in Stage 3 SENSOR_FAULT
};

namespace Sensors {

// Initialize I2C (SHT20), 1-Wire (DS18B20 12-bit non-blocking), and ADC1 (GPIO 36 & 35 at ADC_11db)
void init(SemaphoreHandle_t sensorMutex);

// Execute one complete 0.1 Hz acquisition cycle across all 4 sensors (called on Core 1).
// Populates outEvents with any Stage 3 SENSOR_FAULT or Stage 4 AUTO_RESOLVED transitions.
SensorSnapshot acquireCycle(SensorStatusEvent* outEvents, size_t maxEvents, size_t& outEventCount);

// Thread-safe copy of the latest sensor snapshot (used by Core 0 Climate_AI & telemetry)
SensorSnapshot getLatestSnapshot();

// Canonical sensor identifier string ("SHT20", "DS18B20", "PH_4502C", "SEN0244")
const char* sensorIdToName(SensorId id);

} // namespace Sensors
