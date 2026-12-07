#include "sensors.h"
#include <DallasTemperature.h>
#include <OneWire.h>
#include <SHT2x.h>
#include <Wire.h>
#include <freertos/task.h>
#include <math.h>

namespace Sensors {

namespace {

SHT2x             s_sht(&Wire);
OneWire           s_oneWire(PIN_DS18B20);
DallasTemperature s_ds18b20(&s_oneWire);
SemaphoreHandle_t s_mutex = nullptr;

struct SensorTracker {
    SensorHealthState state            = SENSOR_STATE_NORMAL;
    uint8_t           fault_count      = 0;
    uint8_t           recovery_streak  = 0;
    bool              has_ever_valid   = false;
    float             last_valid_primary   = 0.0f;
    float             last_valid_secondary = 0.0f; // Used by SHT20 for RH
    float             recovery_primary     = 0.0f; // Used to check Gate 3 on 2nd recovery read
    float             recovery_secondary   = 0.0f;
};

SensorTracker  s_trackers[SENSOR_COUNT];
SensorSnapshot s_latest{};

void pushEvent(SensorStatusEvent* outEvents,
               size_t maxEvents,
               size_t& outCount,
               const char* eventType,
               SensorId id,
               const char* subsystem,
               uint8_t faultCount) {
    if (outEvents != nullptr && outCount < maxEvents) {
        outEvents[outCount].event_type  = eventType;
        outEvents[outCount].sensor_name = sensorIdToName(id);
        outEvents[outCount].subsystem   = subsystem;
        outEvents[outCount].fault_count = faultCount;
        outCount++;
    }
}

// Insertion sort for N = 20 ADC voltage samples (zero heap allocation)
void sortFloatsAscending(float* arr, size_t n) {
    for (size_t i = 1; i < n; ++i) {
        float key = arr[i];
        size_t j = i;
        while (j > 0 && arr[j - 1] > key) {
            arr[j] = arr[j - 1];
            --j;
        }
        arr[j] = key;
    }
}

// Burst Trimmed Mean: N = 20 samples spaced 10 ms apart, discard k = 4 lowest & k = 4 highest
float readAdcTrimmedMeanVolts(uint8_t pin) {
    float samples[ADC_BURST_SAMPLES];
    for (size_t i = 0; i < ADC_BURST_SAMPLES; ++i) {
        samples[i] = static_cast<float>(analogReadMilliVolts(pin)) / 1000.0f;
        if (i + 1 < ADC_BURST_SAMPLES) {
            vTaskDelay(pdMS_TO_TICKS(ADC_SAMPLE_INTERVAL_MS));
        }
    }
    sortFloatsAscending(samples, ADC_BURST_SAMPLES);

    float sum = 0.0f;
    constexpr size_t startIdx = ADC_TRIM_EACH_TAIL;
    constexpr size_t endIdx   = ADC_BURST_SAMPLES - ADC_TRIM_EACH_TAIL; // [4..16), 12 middle samples
    for (size_t i = startIdx; i < endIdx; ++i) {
        sum += samples[i];
    }
    return sum / static_cast<float>(endIdx - startIdx);
}

// Apply Stage 2 / Stage 3 / Stage 4 state transitions after Stage 1 retry has already run
void updateTrackerState(SensorId id,
                        const char* subsystem,
                        bool passedAllGates,
                        float valPrimary,
                        float valSecondary,
                        SensorStatusEvent* outEvents,
                        size_t maxEvents,
                        size_t& outEventCount) {
    SensorTracker& tr = s_trackers[id];

    if (passedAllGates) {
        if (tr.state == SENSOR_STATE_FAULT) {
            // Stage 4: Automatic Recovery requires 2 consecutive valid readings
            tr.recovery_streak++;
            tr.recovery_primary   = valPrimary;
            tr.recovery_secondary = valSecondary;

            if (tr.recovery_streak >= RECOVERY_VALID_STREAK) {
                tr.state                = SENSOR_STATE_NORMAL;
                tr.fault_count          = 0;
                tr.recovery_streak      = 0;
                tr.has_ever_valid       = true;
                tr.last_valid_primary   = valPrimary;
                tr.last_valid_secondary = valSecondary;
                pushEvent(outEvents, maxEvents, outEventCount, "AUTO_RESOLVED", id, subsystem, 0);
            }
        } else {
            // Normal operation or transient Stage 2 recovery before Strike 3
            tr.state                = SENSOR_STATE_NORMAL;
            tr.fault_count          = 0;
            tr.recovery_streak      = 0;
            tr.has_ever_valid       = true;
            tr.last_valid_primary   = valPrimary;
            tr.last_valid_secondary = valSecondary;
        }
    } else {
        tr.recovery_streak = 0;
        if (tr.fault_count < 255U) {
            tr.fault_count++;
        }

        if (tr.fault_count >= PERSISTENT_FAULT_STRIKES) {
            // Stage 3: Persistent Fault (Strike >= 3, >= 30 s)
            bool enteringFault = (tr.state != SENSOR_STATE_FAULT);
            tr.state = SENSOR_STATE_FAULT;
            if (enteringFault) {
                pushEvent(outEvents, maxEvents, outEventCount, "SENSOR_FAULT", id, subsystem, tr.fault_count);
            }
        } else {
            // Stage 2: Transient Fault (Strikes 1-2, up to 20 s)
            tr.state = SENSOR_STATE_STALE;
        }
    }
}

bool validateSht20Once(float& outTemp, float& outRh) {
    bool ok = s_sht.read();
    float t = s_sht.getTemperature();
    float h = s_sht.getHumidity();

    // Gate 1: Protocol / Sentinel Rejection
    if (!ok || isnan(t) || isinf(t) || isnan(h) || isinf(h)) {
        return false;
    }
    if (fabsf(t - SHT20_ERR_I2C_TIMEOUT) < 0.05f || fabsf(t - SHT20_ERR_CRC_MISMATCH) < 0.05f ||
        fabsf(h - SHT20_ERR_I2C_TIMEOUT) < 0.05f || fabsf(h - SHT20_ERR_CRC_MISMATCH) < 0.05f) {
        return false;
    }

    // Gate 2: Valid Physical Bounds
    if (t < AIR_TEMP_VALID_MIN_C || t > AIR_TEMP_VALID_MAX_C ||
        h < HUMIDITY_VALID_MIN_PCT || h > HUMIDITY_VALID_MAX_PCT) {
        return false;
    }

    // Gate 3: Max Per-Tick Slew Rate (bypassed on initial boot read AND 1st post-fault recovery read)
    const SensorTracker& tr = s_trackers[SENSOR_SHT20];
    bool bypassGate3 = (!tr.has_ever_valid) ||
                       (tr.state == SENSOR_STATE_FAULT && tr.recovery_streak == 0);
    if (!bypassGate3) {
        float refT = (tr.state == SENSOR_STATE_FAULT) ? tr.recovery_primary   : tr.last_valid_primary;
        float refH = (tr.state == SENSOR_STATE_FAULT) ? tr.recovery_secondary : tr.last_valid_secondary;
        if (fabsf(t - refT) > AIR_TEMP_MAX_SLEW_C || fabsf(h - refH) > HUMIDITY_MAX_SLEW_PCT) {
            return false;
        }
    }

    outTemp = t;
    outRh   = h;
    return true;
}

bool validateDs18b20Value(float wTemp, bool& outWas85Sentinel) {
    outWas85Sentinel = false;

    // Gate 1: Protocol / Sentinel Rejection
    if (isnan(wTemp) || isinf(wTemp) || fabsf(wTemp - DS18B20_ERR_DISCONNECT_C) < 0.05f) {
        return false;
    }
    if (fabsf(wTemp - DS18B20_ERR_POR_RESET_C) < 0.05f) {
        outWas85Sentinel = true;
        return false;
    }

    // Gate 2: Valid Physical Bounds
    if (wTemp < WATER_TEMP_VALID_MIN_C || wTemp > WATER_TEMP_VALID_MAX_C) {
        return false;
    }

    // Gate 3: Max Per-Tick Slew Rate (bypassed on initial boot read AND 1st post-fault recovery read)
    const SensorTracker& tr = s_trackers[SENSOR_DS18B20];
    bool bypassGate3 = (!tr.has_ever_valid) ||
                       (tr.state == SENSOR_STATE_FAULT && tr.recovery_streak == 0);
    if (!bypassGate3) {
        float refW = (tr.state == SENSOR_STATE_FAULT) ? tr.recovery_primary : tr.last_valid_primary;
        if (fabsf(wTemp - refW) > WATER_TEMP_MAX_SLEW_C) {
            return false;
        }
    }

    return true;
}

bool acquirePhOnce(float& outPh) {
    float vAdc = readAdcTrimmedMeanVolts(PIN_PH_ADC);
    if (!isfinite(vAdc) || vAdc <= PH_ADC_RAIL_MIN_V || vAdc >= PH_ADC_RAIL_MAX_V) {
        return false;
    }
    float ph = PH_SLOPE * vAdc + PH_INTERCEPT;
    if (!isfinite(ph) || ph < PH_VALID_MIN || ph > PH_VALID_MAX) {
        return false;
    }
    outPh = ph;
    return true;
}

bool acquireTdsOnce(float tempCompC, float& outTdsPpm) {
    float vAdc = readAdcTrimmedMeanVolts(PIN_TDS_ADC);
    if (!isfinite(vAdc) || vAdc < 0.0f || vAdc >= TDS_ADC_MAX_SANITY_V) {
        return false;
    }
    float compCoeff = 1.0f + TDS_TEMP_COEFF * (tempCompC - TDS_REF_TEMP_C);
    if (compCoeff <= 0.0f) {
        return false;
    }
    float vComp  = vAdc / compCoeff;
    float ecUs   = (133.42f * vComp * vComp * vComp -
                    255.86f * vComp * vComp +
                    857.39f * vComp) * TDS_CAL_K;
    float tdsPpm = ecUs * TDS_EC_TO_PPM_FACTOR;
    if (tdsPpm < 0.0f) {
        tdsPpm = 0.0f;
    }
    if (!isfinite(tdsPpm) || tdsPpm < TDS_VALID_MIN || tdsPpm > TDS_VALID_MAX) {
        return false;
    }
    outTdsPpm = tdsPpm;
    return true;
}

} // namespace

const char* sensorIdToName(SensorId id) {
    switch (id) {
        case SENSOR_SHT20:    return "SHT20";
        case SENSOR_DS18B20:  return "DS18B20";
        case SENSOR_PH_4502C: return "PH_4502C";
        case SENSOR_SEN0244:  return "SEN0244";
        default:              return "UNKNOWN";
    }
}

void init(SemaphoreHandle_t sensorMutex) {
    s_mutex = sensorMutex;

    // Configure 12-bit ESP32 ADC1 with 11 dB attenuation for calibrated mV reads
    analogReadResolution(12);
    analogSetPinAttenuation(PIN_PH_ADC, ADC_11db);
    analogSetPinAttenuation(PIN_TDS_ADC, ADC_11db);

    // Initialize I2C SHT20 on GPIO 21 (SDA) / GPIO 22 (SCL)
    Wire.begin(PIN_SHT20_SDA, PIN_SHT20_SCL);
    s_sht.begin();

    // Initialize 1-Wire DS18B20 on GPIO 5 in 12-bit non-blocking conversion mode
    s_ds18b20.begin();
    s_ds18b20.setResolution(DS18B20_RESOLUTION_BITS);
    s_ds18b20.setWaitForConversion(false);
}

SensorSnapshot acquireCycle(SensorStatusEvent* outEvents, size_t maxEvents, size_t& outEventCount) {
    outEventCount = 0;

    // ------------------------------------------------------------------------
    // 1. SHT20 (Air Temp & Relative Humidity) + Stage 1 100 ms Retry
    // ------------------------------------------------------------------------
    float tAir = 0.0f;
    float rh   = 0.0f;
    bool shtOk = validateSht20Once(tAir, rh);
    if (!shtOk) {
        vTaskDelay(pdMS_TO_TICKS(STAGE1_RETRY_DELAY_MS));
        shtOk = validateSht20Once(tAir, rh);
    }
    updateTrackerState(SENSOR_SHT20, "CLIMATE", shtOk, tAir, rh, outEvents, maxEvents, outEventCount);

    // ------------------------------------------------------------------------
    // 2. DS18B20 (Water Temp, 12-bit) + Stage 1 Retry (750 ms for 85 C POR, else 100 ms)
    // ------------------------------------------------------------------------
    s_ds18b20.requestTemperatures();
    vTaskDelay(pdMS_TO_TICKS(DS18B20_CONV_DELAY_MS));
    float tWater = s_ds18b20.getTempCByIndex(0);
    bool was85Sentinel = false;
    bool dsOk = validateDs18b20Value(tWater, was85Sentinel);
    if (!dsOk) {
        if (was85Sentinel) {
            // Power-on reset 85.0 C sentinel requires a full 750 ms 12-bit re-conversion
            s_ds18b20.requestTemperatures();
            vTaskDelay(pdMS_TO_TICKS(DS18B20_CONV_DELAY_MS));
        } else {
            // Bus glitch / transient error: yield 100 ms and re-read scratchpad
            vTaskDelay(pdMS_TO_TICKS(STAGE1_RETRY_DELAY_MS));
        }
        tWater = s_ds18b20.getTempCByIndex(0);
        dsOk = validateDs18b20Value(tWater, was85Sentinel);
    }
    updateTrackerState(SENSOR_DS18B20, "NUTRIENT", dsOk, tWater, 0.0f, outEvents, maxEvents, outEventCount);

    // ------------------------------------------------------------------------
    // 3. PH-4502C (Burst Trimmed Mean N=20, k=4) + Stage 1 100 ms Retry
    // ------------------------------------------------------------------------
    float phVal = 0.0f;
    bool phOk = acquirePhOnce(phVal);
    if (!phOk) {
        vTaskDelay(pdMS_TO_TICKS(STAGE1_RETRY_DELAY_MS));
        phOk = acquirePhOnce(phVal);
    }
    updateTrackerState(SENSOR_PH_4502C, "NUTRIENT", phOk, phVal, 0.0f, outEvents, maxEvents, outEventCount);

    // ------------------------------------------------------------------------
    // 4. DFRobot SEN0244 TDS (Burst Trimmed Mean + Temp Compensation) + Stage 1 100 ms Retry
    //    On DS18B20 fault (or no valid history), use 25.0 C strictly for TDS compensation.
    // ------------------------------------------------------------------------
    const SensorTracker& dsTr = s_trackers[SENSOR_DS18B20];
    bool dsFaultedOrUninit = (dsTr.state == SENSOR_STATE_FAULT) || (!dsTr.has_ever_valid);
    float tempComp = dsFaultedOrUninit ? TDS_REF_TEMP_C : dsTr.last_valid_primary;

    float tdsVal = 0.0f;
    bool tdsOk = acquireTdsOnce(tempComp, tdsVal);
    if (!tdsOk) {
        vTaskDelay(pdMS_TO_TICKS(STAGE1_RETRY_DELAY_MS));
        tdsOk = acquireTdsOnce(tempComp, tdsVal);
    }
    updateTrackerState(SENSOR_SEN0244, "NUTRIENT", tdsOk, tdsVal, 0.0f, outEvents, maxEvents, outEventCount);

    // ------------------------------------------------------------------------
    // 5. Assemble Thread-Safe Snapshot
    // ------------------------------------------------------------------------
    SensorSnapshot snap{};
    const SensorTracker& shtTr = s_trackers[SENSOR_SHT20];
    const SensorTracker& phTr  = s_trackers[SENSOR_PH_4502C];
    const SensorTracker& tdsTr = s_trackers[SENSOR_SEN0244];

    snap.air_temp   = shtTr.last_valid_primary;
    snap.humidity   = shtTr.last_valid_secondary;
    snap.water_temp = dsTr.last_valid_primary;
    snap.ph         = phTr.last_valid_primary;
    snap.tds        = tdsTr.last_valid_primary;

    // Serialize JSON null when sensor is in Stage 3 SENSOR_FAULT or has never had a valid read
    snap.air_temp_valid_json   = (shtTr.state != SENSOR_STATE_FAULT) && shtTr.has_ever_valid;
    snap.humidity_valid_json   = (shtTr.state != SENSOR_STATE_FAULT) && shtTr.has_ever_valid;
    snap.water_temp_valid_json = (dsTr.state  != SENSOR_STATE_FAULT) && dsTr.has_ever_valid;
    snap.ph_valid_json         = (phTr.state  != SENSOR_STATE_FAULT) && phTr.has_ever_valid;
    snap.tds_valid_json        = (tdsTr.state != SENSOR_STATE_FAULT) && tdsTr.has_ever_valid;

    for (size_t i = 0; i < SENSOR_COUNT; ++i) {
        snap.states[i]       = s_trackers[i].state;
        snap.fault_counts[i] = s_trackers[i].fault_count;
    }

    // Domain isolation & Safe Idle gating:
    // - NORMAL: TinyML enabled
    // - STALE (Strikes 1-2): Safe Idle (AI paused for that domain)
    // - FAULT (Strike >= 3): Subsystem isolated & actuators forced OFF
    snap.climate_faulted  = (shtTr.state == SENSOR_STATE_FAULT);
    snap.climate_ai_ready = (shtTr.state == SENSOR_STATE_NORMAL) && shtTr.has_ever_valid;

    snap.nutrient_faulted = (dsTr.state  == SENSOR_STATE_FAULT) ||
                            (phTr.state  == SENSOR_STATE_FAULT) ||
                            (tdsTr.state == SENSOR_STATE_FAULT);
    snap.nutrient_ai_ready = (dsTr.state  == SENSOR_STATE_NORMAL && dsTr.has_ever_valid) &&
                             (phTr.state  == SENSOR_STATE_NORMAL && phTr.has_ever_valid) &&
                             (tdsTr.state == SENSOR_STATE_NORMAL && tdsTr.has_ever_valid);

    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        s_latest = snap;
        xSemaphoreGive(s_mutex);
    } else {
        s_latest = snap;
    }

    return snap;
}

SensorSnapshot getLatestSnapshot() {
    SensorSnapshot snap{};
    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        snap = s_latest;
        xSemaphoreGive(s_mutex);
    } else {
        snap = s_latest;
    }
    return snap;
}

} // namespace Sensors
