#pragma once

#include "config.h"

namespace TinyMLRunner {

// ClimateTree class indices (verified against climate_model.h & ta.py):
// 0: idle, 1: fan_needed, 2: mist_needed
constexpr int CLIMATE_CLASS_IDLE        = 0;
constexpr int CLIMATE_CLASS_FAN_NEEDED  = 1;
constexpr int CLIMATE_CLASS_MIST_NEEDED = 2;

// NutrientTree class indices (verified against nutrient_model.h & ta.py):
// 0: idle, 1: dose_ab_mix, 2: dose_ph_down, 3: dose_fresh_water
constexpr int NUTRIENT_CLASS_IDLE       = 0;
constexpr int NUTRIENT_CLASS_AB_MIX     = 1;
constexpr int NUTRIENT_CLASS_PH_DOWN    = 2;
constexpr int NUTRIENT_CLASS_FRESHWATER = 3;

// Compute delta = filtered_reading - target and run ClimateTree inference
int predictClimate(float filteredAirTemp,
                   float filteredHumidity,
                   float targetAirTemp,
                   float targetHumidity);

// Compute delta = filtered_reading - target and run NutrientTree inference
int predictNutrient(float filteredWaterTemp,
                    float filteredTds,
                    float filteredPh,
                    float targetWaterTemp,
                    float targetTds,
                    float targetPh);

const char* climateClassToLabel(int cls);
const char* nutrientClassToLabel(int cls);

#if RUN_TINYML_BENCHMARK_ON_BOOT
// Held-out Python-to-C++ parity test across CLIM_N / NUTR_N and
// 1,000-iteration esp_timer_get_time() latency benchmark using volatile int sink.
void runBootParityAndLatencyBenchmark();
#endif

} // namespace TinyMLRunner
