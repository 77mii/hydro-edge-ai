#include "actuators.h"
#include "config.h"
#include "mqtt_manager.h"
#include "sensors.h"
#include "storage_nvs.h"
#include "tinyml_runner.h"
#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>

namespace {

SemaphoreHandle_t g_configMutex   = nullptr;
SemaphoreHandle_t g_sensorMutex   = nullptr;
SemaphoreHandle_t g_actuatorMutex = nullptr;
SemaphoreHandle_t g_serialMutex   = nullptr;

TaskHandle_t g_taskClimateCore0Handle  = nullptr;
TaskHandle_t g_taskNutrientCore1Handle = nullptr;
TaskHandle_t g_taskPulseGuardHandle    = nullptr;

volatile bool g_telemetryCycleReady = false;

// ============================================================================
// CORE 1 (Fast 10 ms Tick): Non-Blocking Pump Pulse & Manual Override Cutoff
// ============================================================================
void TaskActuatorPulseGuard(void* pvParameters) {
    (void)pvParameters;
    for (;;) {
        Actuators::tickSafetyStateMachine();
        vTaskDelay(pdMS_TO_TICKS(ACTUATOR_TICK_MS));
    }
}

// ============================================================================
// CORE 1 (0.1 Hz = 10,000 ms): Sensor Acquisition + Nutrient_AI + Dosing
// ============================================================================
void TaskSensorAndNutrientCore1(void* pvParameters) {
    (void)pvParameters;
    TickType_t lastWakeTime = xTaskGetTickCount();

    for (;;) {
        SensorStatusEvent statusEvents[SENSOR_COUNT];
        size_t eventCount = 0;

        // 1. Acquire & filter all 4 sensors (Burst Trimmed Mean + 3 Gates + 4-Stage Fallback)
        SensorSnapshot snap = Sensors::acquireCycle(statusEvents, SENSOR_COUNT, eventCount);

        // 2. Publish any Stage 3 SENSOR_FAULT or Stage 4 AUTO_RESOLVED QoS 1 events
        for (size_t i = 0; i < eventCount; ++i) {
            MqttManager::publishSensorStatusEvent(statusEvents[i]);
        }

        // 3. Load thread-safe agronomic targets & maintenance_mode
        AgronomicConfig cfg = StorageNVS::getSnapshot();

        // 4. Run NutrientTree inference on Core 1 when ready (delta = filtered - target)
        int nutrientPred = TinyMLRunner::NUTRIENT_CLASS_IDLE;
        if (!cfg.maintenance_mode && !snap.nutrient_faulted && snap.nutrient_ai_ready) {
            nutrientPred = TinyMLRunner::predictNutrient(
                snap.water_temp,
                snap.tds,
                snap.ph,
                cfg.water_temp.target,
                cfg.tds.target,
                cfg.ph.target
            );
        }

        // 5. Execute non-blocking dosing pulse & mixing lockout state machine
        Actuators::applyNutrientDecision(
            nutrientPred,
            cfg.maintenance_mode,
            snap.nutrient_faulted,
            snap.nutrient_ai_ready
        );

        if (g_serialMutex != nullptr && xSemaphoreTake(g_serialMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
            Serial.printf("[Core 1][0.1Hz] WT=%.2fC TDS=%.1fppm pH=%.2f -> NutrientAI=%s\n",
                          snap.water_temp, snap.tds, snap.ph,
                          TinyMLRunner::nutrientClassToLabel(nutrientPred));
            xSemaphoreGive(g_serialMutex);
        }

        // 6. Wake Core 0 to execute synchronized Climate_AI + 0.1 Hz MQTT telemetry uplink
        g_telemetryCycleReady = true;
        if (g_taskClimateCore0Handle != nullptr) {
            xTaskNotifyGive(g_taskClimateCore0Handle);
        }

        // Exact non-blocking 10,000 ms (0.1 Hz) period
        vTaskDelayUntil(&lastWakeTime, pdMS_TO_TICKS(CONTROL_CYCLE_MS));
    }
}

// ============================================================================
// CORE 0: Wi-Fi + MQTT 5.0 + NTP + Grow Light Scheduler + Climate_AI + Uplink
// ============================================================================
void TaskClimateAndNetworkCore0(void* pvParameters) {
    (void)pvParameters;

    for (;;) {
        // Wake every 1,000 ms for network/schedule supervision, or immediately on 0.1 Hz notify
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(1000));

        // 1. Non-blocking Wi-Fi STA & ESP-IDF MQTT 5.0 lifecycle check
        MqttManager::pollNetworkHealth();

        // 2. Evaluate WIB (UTC+7) wall-clock schedule for 220V LED Grow Light (GPIO 33)
        AgronomicConfig cfg = StorageNVS::getSnapshot();
        ActuationReport lightEvent{};
        if (Actuators::updateGrowLightSchedule(cfg.light_time_on, cfg.light_time_off, lightEvent)) {
            MqttManager::publishActuationEvent(lightEvent);
        }

        // 3. Process synchronized 0.1 Hz Climate_AI inference & QoS 0 telemetry uplink
        if (g_telemetryCycleReady) {
            g_telemetryCycleReady = false;

            SensorSnapshot snap = Sensors::getLatestSnapshot();
            int climatePred = TinyMLRunner::CLIMATE_CLASS_IDLE;
            if (!cfg.maintenance_mode && !snap.climate_faulted && snap.climate_ai_ready) {
                climatePred = TinyMLRunner::predictClimate(
                    snap.air_temp,
                    snap.humidity,
                    cfg.air_temp.target,
                    cfg.humidity.target
                );
            }

            Actuators::applyClimateDecision(
                climatePred,
                cfg.maintenance_mode,
                snap.climate_faulted,
                snap.climate_ai_ready
            );

            ActuationReport actSummary = Actuators::getTelemetryActuationSummary(cfg.maintenance_mode);
            MqttManager::publishTelemetry(snap, actSummary);

            if (g_serialMutex != nullptr && xSemaphoreTake(g_serialMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
                Serial.printf("[Core 0][0.1Hz] AT=%.2fC RH=%.1f%% -> ClimateAI=%s | MQTT=%s\n",
                              snap.air_temp, snap.humidity,
                              TinyMLRunner::climateClassToLabel(climatePred),
                              MqttManager::isConnected() ? "ONLINE" : "OFFLINE");
                xSemaphoreGive(g_serialMutex);
            }
        }
    }
}

} // namespace

void setup() {
    // 1. CRITICAL BOOT SAFETY: Pre-latch HIGH before OUTPUT on all 7 active-low relays
    Actuators::initEarlyBootSafe();

    Serial.begin(115200);

    // 2. Initialize FreeRTOS synchronization primitives
    g_configMutex   = xSemaphoreCreateMutex();
    g_sensorMutex   = xSemaphoreCreateMutex();
    g_actuatorMutex = xSemaphoreCreateMutex();
    g_serialMutex   = xSemaphoreCreateMutex();

    Actuators::attachMutex(g_actuatorMutex);

    // 3. Load NVS agronomic envelope, schedule & maintenance_mode (or Pakcoy defaults)
    AgronomicConfig initialCfg{};
    StorageNVS::init(g_configMutex, initialCfg);
    Actuators::enforceMaintenanceSafeState(initialCfg.maintenance_mode);

    // 4. Initialize SHT20 (I2C), DS18B20 (1-Wire 12-bit), PH-4502C & SEN0244 (ADC_11db)
    Sensors::init(g_sensorMutex);

#if RUN_TINYML_BENCHMARK_ON_BOOT
    delay(200);
    TinyMLRunner::runBootParityAndLatencyBenchmark();
#endif

    // 5. Launch Dual-Core FreeRTOS Control & Telemetry Tasks
    xTaskCreatePinnedToCore(
        TaskActuatorPulseGuard,
        "PulseGuard_C1",
        3072,
        nullptr,
        3,
        &g_taskPulseGuardHandle,
        CORE_SENSORS_NUTRIENT
    );

    xTaskCreatePinnedToCore(
        TaskClimateAndNetworkCore0,
        "ClimNet_C0",
        8192,
        nullptr,
        2,
        &g_taskClimateCore0Handle,
        CORE_NETWORK_CLIMATE
    );

    // Initialize Wi-Fi, NTP (WIB/UTC+7), and ESP-IDF MQTT 5.0 client with Core 0 notify handle
    MqttManager::init(g_taskClimateCore0Handle);

    xTaskCreatePinnedToCore(
        TaskSensorAndNutrientCore1,
        "SensNutr_C1",
        6144,
        nullptr,
        2,
        &g_taskNutrientCore1Handle,
        CORE_SENSORS_NUTRIENT
    );
}

void loop() {
    vTaskDelete(nullptr);
}
