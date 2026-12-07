#include "tinyml_runner.h"
#include <esp_timer.h>

// ============================================================================
// Model Header Inclusion with Compile-Safe Fallback Stubs
// Workspace root (`./climate_model.h`, `./nutrient_model.h`, `./parity_test_vectors.h`)
// is included via `-I.` in platformio.ini. If ever missing, safe stubs compile cleanly.
// ============================================================================

#if ENABLE_CLIMATE_AI
#if __has_include("climate_model.h")
#include "climate_model.h"
#else
#pragma message("WARNING: climate_model.h not found; using compile-safe stub ClimateTree.")
namespace Eloquent { namespace ML { namespace Port {
class ClimateTree {
public:
    int predict(float* x) {
        (void)x;
        return 0;
    }
};
}}} // namespace Eloquent::ML::Port
#endif
#endif // ENABLE_CLIMATE_AI

#if ENABLE_NUTRIENT_AI
#if __has_include("nutrient_model.h")
#include "nutrient_model.h"
#else
#pragma message("WARNING: nutrient_model.h not found; using compile-safe stub NutrientTree.")
namespace Eloquent { namespace ML { namespace Port {
class NutrientTree {
public:
    int predict(float* x) {
        (void)x;
        return 0;
    }
};
}}} // namespace Eloquent::ML::Port
#endif
#endif // ENABLE_NUTRIENT_AI

#if RUN_TINYML_BENCHMARK_ON_BOOT
#if __has_include("parity_test_vectors.h")
#include "parity_test_vectors.h"
#else
#pragma message("WARNING: parity_test_vectors.h not found; using compile-safe stub test vectors.")
static const int CLIM_N = 1;
static float CLIM_X[1][2] = {{0.0f, 0.0f}};
static const int CLIM_Y[1] = {0};
static const int NUTR_N = 1;
static float NUTR_X[1][3] = {{0.0f, 0.0f, 0.0f}};
static const int NUTR_Y[1] = {0};
#endif
#endif // RUN_TINYML_BENCHMARK_ON_BOOT

namespace TinyMLRunner {

namespace {
#if ENABLE_CLIMATE_AI
Eloquent::ML::Port::ClimateTree s_climateTree;
#endif

#if ENABLE_NUTRIENT_AI
Eloquent::ML::Port::NutrientTree s_nutrientTree;
#endif
} // namespace

int predictClimate(float filteredAirTemp,
                   float filteredHumidity,
                   float targetAirTemp,
                   float targetHumidity) {
#if ENABLE_CLIMATE_AI
    // Verified sign convention against AiTraining/ta.py & climate_model.h:
    // delta = filtered_reading - target; feature order: [delta_air_temp, delta_rh]
    float features[2] = {
        filteredAirTemp - targetAirTemp,
        filteredHumidity - targetHumidity
    };
    return s_climateTree.predict(features);
#else
    (void)filteredAirTemp;
    (void)filteredHumidity;
    (void)targetAirTemp;
    (void)targetHumidity;
    return CLIMATE_CLASS_IDLE;
#endif
}

int predictNutrient(float filteredWaterTemp,
                    float filteredTds,
                    float filteredPh,
                    float targetWaterTemp,
                    float targetTds,
                    float targetPh) {
#if ENABLE_NUTRIENT_AI
    // Verified sign convention against AiTraining/ta.py & nutrient_model.h:
    // delta = filtered_reading - target; feature order: [delta_water_temp, delta_tds, delta_ph]
    float features[3] = {
        filteredWaterTemp - targetWaterTemp,
        filteredTds - targetTds,
        filteredPh - targetPh
    };
    return s_nutrientTree.predict(features);
#else
    (void)filteredWaterTemp;
    (void)filteredTds;
    (void)filteredPh;
    (void)targetWaterTemp;
    (void)targetTds;
    (void)targetPh;
    return NUTRIENT_CLASS_IDLE;
#endif
}

const char* climateClassToLabel(int cls) {
    switch (cls) {
        case CLIMATE_CLASS_IDLE:        return "idle";
        case CLIMATE_CLASS_FAN_NEEDED:  return "fan_needed";
        case CLIMATE_CLASS_MIST_NEEDED: return "mist_needed";
        default:                        return "unknown";
    }
}

const char* nutrientClassToLabel(int cls) {
    switch (cls) {
        case NUTRIENT_CLASS_IDLE:       return "idle";
        case NUTRIENT_CLASS_AB_MIX:     return "dose_ab_mix";
        case NUTRIENT_CLASS_PH_DOWN:    return "dose_ph_down";
        case NUTRIENT_CLASS_FRESHWATER: return "dose_fresh_water";
        default:                        return "unknown";
    }
}

#if RUN_TINYML_BENCHMARK_ON_BOOT
void runBootParityAndLatencyBenchmark() {
    constexpr int BENCH_ITERATIONS = 1000;
    volatile int sink = 0;

    Serial.println();
    Serial.println("=================================================================");
    Serial.println("TINYML HELD-OUT PARITY & 1000-ITERATION LATENCY BENCHMARK (CSV)");
    Serial.println("=================================================================");
    Serial.println("model,n_vectors,matched,mismatched,parity_pct,iterations,total_us,mean_us,min_us,max_us,sink");

#if ENABLE_CLIMATE_AI
    {
        int matched = 0;
        int mismatched = 0;
        for (int i = 0; i < CLIM_N; ++i) {
            int pred = s_climateTree.predict(CLIM_X[i]);
            sink = pred;
            if (pred == CLIM_Y[i]) {
                matched++;
            } else {
                mismatched++;
                Serial.printf("# MISMATCH,ClimateTree,idx=%d,expected=%d,got=%d\n", i, CLIM_Y[i], pred);
            }
        }

        int64_t minUs = INT64_MAX;
        int64_t maxUs = 0;
        for (int iter = 0; iter < BENCH_ITERATIONS; ++iter) {
            float* vec = CLIM_X[iter % CLIM_N];
            int64_t t0 = esp_timer_get_time();
            sink = s_climateTree.predict(vec);
            int64_t dt = esp_timer_get_time() - t0;
            if (dt < minUs) minUs = dt;
            if (dt > maxUs) maxUs = dt;
        }

        // Tight 1,000-iteration block timing for sub-microsecond mean resolution
        int64_t blockStart = esp_timer_get_time();
        for (int iter = 0; iter < BENCH_ITERATIONS; ++iter) {
            sink = s_climateTree.predict(CLIM_X[iter % CLIM_N]);
        }
        int64_t totalUs = esp_timer_get_time() - blockStart;
        float parityPct = (CLIM_N > 0) ? (100.0f * static_cast<float>(matched) / static_cast<float>(CLIM_N)) : 0.0f;
        float meanUs    = static_cast<float>(totalUs) / static_cast<float>(BENCH_ITERATIONS);

        Serial.printf("ClimateTree,%d,%d,%d,%.2f,%d,%lld,%.4f,%lld,%lld,%d\n",
                      CLIM_N, matched, mismatched, parityPct,
                      BENCH_ITERATIONS, static_cast<long long>(totalUs), meanUs,
                      static_cast<long long>(minUs), static_cast<long long>(maxUs),
                      static_cast<int>(sink));
    }
#endif

#if ENABLE_NUTRIENT_AI
    {
        int matched = 0;
        int mismatched = 0;
        for (int i = 0; i < NUTR_N; ++i) {
            int pred = s_nutrientTree.predict(NUTR_X[i]);
            sink = pred;
            if (pred == NUTR_Y[i]) {
                matched++;
            } else {
                mismatched++;
                Serial.printf("# MISMATCH,NutrientTree,idx=%d,expected=%d,got=%d\n", i, NUTR_Y[i], pred);
            }
        }

        int64_t minUs = INT64_MAX;
        int64_t maxUs = 0;
        for (int iter = 0; iter < BENCH_ITERATIONS; ++iter) {
            float* vec = NUTR_X[iter % NUTR_N];
            int64_t t0 = esp_timer_get_time();
            sink = s_nutrientTree.predict(vec);
            int64_t dt = esp_timer_get_time() - t0;
            if (dt < minUs) minUs = dt;
            if (dt > maxUs) maxUs = dt;
        }

        int64_t blockStart = esp_timer_get_time();
        for (int iter = 0; iter < BENCH_ITERATIONS; ++iter) {
            sink = s_nutrientTree.predict(NUTR_X[iter % NUTR_N]);
        }
        int64_t totalUs = esp_timer_get_time() - blockStart;
        float parityPct = (NUTR_N > 0) ? (100.0f * static_cast<float>(matched) / static_cast<float>(NUTR_N)) : 0.0f;
        float meanUs    = static_cast<float>(totalUs) / static_cast<float>(BENCH_ITERATIONS);

        Serial.printf("NutrientTree,%d,%d,%d,%.2f,%d,%lld,%.4f,%lld,%lld,%d\n",
                      NUTR_N, matched, mismatched, parityPct,
                      BENCH_ITERATIONS, static_cast<long long>(totalUs), meanUs,
                      static_cast<long long>(minUs), static_cast<long long>(maxUs),
                      static_cast<int>(sink));
    }
#endif

    (void)sink;
    Serial.println("=================================================================");
    Serial.flush();
}
#endif

} // namespace TinyMLRunner
