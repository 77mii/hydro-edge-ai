#pragma once

#include <Arduino.h>
#include <stdint.h>

#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif

// ============================================================================
// 1. RESEARCH PROFILING & BENCHMARK COMPILE-TIME FLAGS
// ============================================================================
// Toggle ENABLE_CLIMATE_AI / ENABLE_NUTRIENT_AI to 0 independently to measure
// exact per-model Flash (.text/.rodata) and SRAM (.data/.bss) footprint deltas.
#ifndef ENABLE_CLIMATE_AI
#define ENABLE_CLIMATE_AI 1
#endif

#ifndef ENABLE_NUTRIENT_AI
#define ENABLE_NUTRIENT_AI 1
#endif

// When 1, runs held-out Python-to-C++ parity verification (CLIM_N / NUTR_N)
// and 1,000-iteration esp_timer_get_time() latency benchmark on boot before
// starting normal FreeRTOS control tasks.
#ifndef RUN_TINYML_BENCHMARK_ON_BOOT
#define RUN_TINYML_BENCHMARK_ON_BOOT 1
#endif

// ============================================================================
// 2. EXACT HARDWARE PINOUT (ESP32 DevKitC V4 / ESP-WROOM-32)
//    Zero boot-strapping pins (GPIO 0, 2, 12, 15 avoided).
// ============================================================================

// --- Sensors ---
constexpr uint8_t PIN_SHT20_SDA = 21; // I2C SDA (3.3V, onboard pull-ups)
constexpr uint8_t PIN_SHT20_SCL = 22; // I2C SCL (3.3V, onboard pull-ups)
constexpr uint8_t PIN_DS18B20 = 5;    // 1-Wire (12-bit, external 4.7k pull-up)
constexpr uint8_t PIN_PH_ADC =
    36; // PH-4502C via isolator + 1:2 divider (ADC1_CH0, ADC_11db)
constexpr uint8_t PIN_TDS_ADC =
    35; // DFRobot SEN0244 3.3V direct (ADC1_CH7, ADC_11db)

// --- Actuators: 7 Active-Low Opto-Isolated Relays (Normally Open Contacts) ---
constexpr uint8_t PIN_PUMP_AB_MIX = 32;       // AB Mix Peristaltic Pump
constexpr uint8_t PIN_PUMP_FRESHWATER = 16;   // Freshwater Peristaltic Pump
constexpr uint8_t PIN_PUMP_PH_DOWN = 17;      // pH-Down Peristaltic Pump
constexpr uint8_t PIN_FAN_INTAKE_RELAY = 27;  // Intake Fan 12V Power Relay
constexpr uint8_t PIN_FAN_EXHAUST_RELAY = 26; // Exhaust Fan 12V Power Relay
constexpr uint8_t PIN_MIST_MAKER = 25;        // Ultrasonic Mist Maker Relay
constexpr uint8_t PIN_GROW_LIGHT =
    33; // 220V AC LED Grow Light Relay (time-scheduled)

// Active-Low Relay Logic Levels
constexpr uint8_t RELAY_ON_LEVEL = LOW;
constexpr uint8_t RELAY_OFF_LEVEL = HIGH;

// --- Fan 4-Wire PWM Outputs (Fixed 50% Duty Cycle, Programmable Constant) ---
constexpr uint8_t PIN_FAN_INTAKE_PWM = 18;
constexpr uint8_t PIN_FAN_EXHAUST_PWM = 19;
constexpr uint32_t FAN_PWM_FREQ_HZ = 25000U; // 25 kHz ultrasonic PWM
constexpr uint8_t FAN_PWM_RES_BITS = 8U;     // 8-bit resolution (0..255)
constexpr uint8_t FAN_PWM_DUTY_50PCT = 128U; // Fixed 50% duty cycle
constexpr uint8_t FAN_INTAKE_LEDC_CH = 0U;   // Used on ESP32 Arduino Core v2.x
constexpr uint8_t FAN_EXHAUST_LEDC_CH = 1U;  // Used on ESP32 Arduino Core v2.x

// ============================================================================
// 3. SENSING, CALIBRATION & VALIDATION CONSTANTS (0.1 Hz = 10,000 ms)
// ============================================================================
constexpr uint32_t CONTROL_CYCLE_MS =
    10000UL; // 0.1 Hz sensing/AI/telemetry period
constexpr uint32_t ACTUATOR_TICK_MS =
    10UL; // 100 Hz pulse safety cutoff resolution

// Burst Trimmed Mean (PH-4502C & SEN0244)
constexpr size_t ADC_BURST_SAMPLES = 20U;         // N = 20 samples
constexpr uint32_t ADC_SAMPLE_INTERVAL_MS = 10UL; // 10 ms between samples
constexpr size_t ADC_TRIM_EACH_TAIL =
    4U; // Discard 20% lowest (k=4) & highest (k=4)

// PH-4502C Two-Point Linear Calibration & Rail Bounds
constexpr float PH_SLOPE = -12.500f;
constexpr float PH_INTERCEPT = 26.148f;
constexpr float PH_ADC_RAIL_MIN_V = 0.05f; // Reject <= 0.05 V
constexpr float PH_ADC_RAIL_MAX_V = 3.25f; // Reject >= 3.25 V
constexpr float PH_VALID_MIN = 0.0f;
constexpr float PH_VALID_MAX = 14.0f;

// DFRobot SEN0244 Single-Point Calibration at 25.0 C (k = 0.9198)
constexpr float TDS_CAL_K = 0.9198f;
constexpr float TDS_TEMP_COEFF = 0.02f;
constexpr float TDS_REF_TEMP_C = 25.0f;
constexpr float TDS_EC_TO_PPM_FACTOR = 0.5f;
constexpr float TDS_VALID_MIN = 0.0f;
constexpr float TDS_VALID_MAX = 3000.0f;
constexpr float TDS_ADC_MAX_SANITY_V = 3.28f;

// Digital Sensor Gate 1 Sentinels
constexpr float SHT20_ERR_I2C_TIMEOUT = 998.0f;
constexpr float SHT20_ERR_CRC_MISMATCH = 999.0f;
constexpr float DS18B20_ERR_DISCONNECT_C = -127.0f;
constexpr float DS18B20_ERR_POR_RESET_C = 85.0f;
constexpr uint8_t DS18B20_RESOLUTION_BITS = 12U;

// Digital Sensor Gate 2 Physical Bounds
constexpr float AIR_TEMP_VALID_MIN_C = 5.0f;
constexpr float AIR_TEMP_VALID_MAX_C = 60.0f;
constexpr float HUMIDITY_VALID_MIN_PCT = 5.0f;
constexpr float HUMIDITY_VALID_MAX_PCT = 100.0f;
constexpr float WATER_TEMP_VALID_MIN_C = 5.0f;
constexpr float WATER_TEMP_VALID_MAX_C = 50.0f;

// Digital Sensor Gate 3 Max Per-Tick Slew Rates (per 10 s cycle)
constexpr float AIR_TEMP_MAX_SLEW_C = 5.0f;
constexpr float HUMIDITY_MAX_SLEW_PCT = 15.0f;
constexpr float WATER_TEMP_MAX_SLEW_C = 3.0f;

// Four-Stage Fallback State Machine Timings & Thresholds
constexpr uint32_t STAGE1_RETRY_DELAY_MS = 100UL;
constexpr uint32_t DS18B20_CONV_DELAY_MS = 750UL;
constexpr uint8_t PERSISTENT_FAULT_STRIKES =
    3U; // Strike >= 3 (>= 30 s) -> SENSOR_FAULT
constexpr uint8_t RECOVERY_VALID_STREAK =
    2U; // 2 consecutive valid reads -> AUTO_RESOLVED

// ============================================================================
// 4. DEFAULT PAKCOY AGRONOMIC ENVELOPE & SCHEDULE (Persisted in NVS)
// ============================================================================
constexpr float DEFAULT_AIR_TEMP_MIN = 20.0f;
constexpr float DEFAULT_AIR_TEMP_TARGET = 22.5f;
constexpr float DEFAULT_AIR_TEMP_MAX = 25.0f;

constexpr float DEFAULT_HUMIDITY_MIN = 60.0f;
constexpr float DEFAULT_HUMIDITY_TARGET = 70.0f;
constexpr float DEFAULT_HUMIDITY_MAX = 80.0f;

constexpr float DEFAULT_WATER_TEMP_MIN = 22.0f;
constexpr float DEFAULT_WATER_TEMP_TARGET = 25.0f;
constexpr float DEFAULT_WATER_TEMP_MAX = 28.0f;

constexpr float DEFAULT_TDS_MIN = 350.0f;
constexpr float DEFAULT_TDS_TARGET = 500.0f;
constexpr float DEFAULT_TDS_MAX = 1400.0f; // Adjustable up to 1400.0 ppm

constexpr float DEFAULT_PH_MIN = 5.5f;
constexpr float DEFAULT_PH_TARGET = 6.0f;
constexpr float DEFAULT_PH_MAX = 6.5f;

constexpr const char *DEFAULT_LIGHT_TIME_ON = "06:00";
constexpr const char *DEFAULT_LIGHT_TIME_OFF = "18:00";

// ============================================================================
// 5. DOSING PULSES & POST-DOSING MIXING LOCKOUTS (15 L Reservoir)
// ============================================================================
constexpr uint32_t PULSE_PH_DOWN_S = 2UL;     // 2 s pulse
constexpr uint32_t LOCKOUT_PH_DOWN_S = 600UL; // 600 s (10 min) lockout

constexpr uint32_t PULSE_AB_MIX_S = 5UL;     // 5 s pulse
constexpr uint32_t LOCKOUT_AB_MIX_S = 300UL; // 300 s (5 min) lockout

constexpr uint32_t PULSE_FRESHWATER_S = 30UL;    // 30 s pulse
constexpr uint32_t LOCKOUT_FRESHWATER_S = 300UL; // 300 s (5 min) lockout

constexpr uint32_t MAX_MANUAL_OVERRIDE_S =
    3600UL; // Safety ceiling for manual overrides

// ============================================================================
// 6. NTP TIMEZONE & FREERTOS CORE / TASK CONFIGURATION
// ============================================================================
constexpr const char *NTP_SERVER_PRIMARY = "pool.ntp.org";
constexpr const char *NTP_SERVER_SECONDARY = "time.google.com";
constexpr const char *POSIX_TZ_WIB = "WIB-7"; // UTC+7 Western Indonesia Time

constexpr BaseType_t CORE_NETWORK_CLIMATE =
    0; // Core 0: Wi-Fi, MQTT 5, Climate_AI, NTP, Grow Light
constexpr BaseType_t CORE_SENSORS_NUTRIENT =
    1; // Core 1: Sensors, Nutrient_AI, Dosing State Machine

// ============================================================================
// 7. SHARED DATA STRUCTURES
// ============================================================================
struct ParameterEnvelope {
  float min_val;
  float target;
  float max_val;
};

struct AgronomicConfig {
  ParameterEnvelope air_temp;
  ParameterEnvelope humidity;
  ParameterEnvelope water_temp;
  ParameterEnvelope tds;
  ParameterEnvelope ph;
  char light_time_on[6];  // "HH:MM\0"
  char light_time_off[6]; // "HH:MM\0"
  bool maintenance_mode;
};
