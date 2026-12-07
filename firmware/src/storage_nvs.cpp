#include "storage_nvs.h"
#include <Preferences.h>
#include <ctype.h>
#include <math.h>
#include <string.h>

namespace StorageNVS {

namespace {
constexpr const char* NVS_NAMESPACE = "hydro_cfg";
Preferences s_prefs;
SemaphoreHandle_t s_mutex = nullptr;
AgronomicConfig s_config{};

void loadDefaults(AgronomicConfig& cfg) {
    cfg.air_temp   = {DEFAULT_AIR_TEMP_MIN,   DEFAULT_AIR_TEMP_TARGET,   DEFAULT_AIR_TEMP_MAX};
    cfg.humidity   = {DEFAULT_HUMIDITY_MIN,   DEFAULT_HUMIDITY_TARGET,   DEFAULT_HUMIDITY_MAX};
    cfg.water_temp = {DEFAULT_WATER_TEMP_MIN, DEFAULT_WATER_TEMP_TARGET, DEFAULT_WATER_TEMP_MAX};
    cfg.tds        = {DEFAULT_TDS_MIN,        DEFAULT_TDS_TARGET,        DEFAULT_TDS_MAX};
    cfg.ph         = {DEFAULT_PH_MIN,         DEFAULT_PH_TARGET,         DEFAULT_PH_MAX};

    strncpy(cfg.light_time_on, DEFAULT_LIGHT_TIME_ON, sizeof(cfg.light_time_on) - 1);
    cfg.light_time_on[sizeof(cfg.light_time_on) - 1] = '\0';

    strncpy(cfg.light_time_off, DEFAULT_LIGHT_TIME_OFF, sizeof(cfg.light_time_off) - 1);
    cfg.light_time_off[sizeof(cfg.light_time_off) - 1] = '\0';

    cfg.maintenance_mode = false;
}

bool validateEnvelope(const ParameterEnvelope& env, float physMin, float physMax) {
    if (!isfinite(env.min_val) || !isfinite(env.target) || !isfinite(env.max_val)) {
        return false;
    }
    if (env.min_val < physMin || env.max_val > physMax) {
        return false;
    }
    return (env.min_val <= env.target) && (env.target <= env.max_val);
}
} // namespace

bool parseHHMM(const char* hhmm, int& outMinutes) {
    if (hhmm == nullptr || strlen(hhmm) != 5) {
        return false;
    }
    if (!isdigit(static_cast<unsigned char>(hhmm[0])) ||
        !isdigit(static_cast<unsigned char>(hhmm[1])) ||
        hhmm[2] != ':' ||
        !isdigit(static_cast<unsigned char>(hhmm[3])) ||
        !isdigit(static_cast<unsigned char>(hhmm[4]))) {
        return false;
    }
    int hh = (hhmm[0] - '0') * 10 + (hhmm[1] - '0');
    int mm = (hhmm[3] - '0') * 10 + (hhmm[4] - '0');
    if (hh < 0 || hh > 23 || mm < 0 || mm > 59) {
        return false;
    }
    outMinutes = hh * 60 + mm;
    return true;
}

void init(SemaphoreHandle_t configMutex, AgronomicConfig& outConfig) {
    s_mutex = configMutex;
    AgronomicConfig loaded{};
    loadDefaults(loaded);

    if (s_prefs.begin(NVS_NAMESPACE, false)) {
        bool initialized = s_prefs.getBool("init_v1", false);
        if (!initialized) {
            // Persist default Pakcoy agronomic envelope on first boot
            s_prefs.putFloat("at_min", loaded.air_temp.min_val);
            s_prefs.putFloat("at_tgt", loaded.air_temp.target);
            s_prefs.putFloat("at_max", loaded.air_temp.max_val);

            s_prefs.putFloat("rh_min", loaded.humidity.min_val);
            s_prefs.putFloat("rh_tgt", loaded.humidity.target);
            s_prefs.putFloat("rh_max", loaded.humidity.max_val);

            s_prefs.putFloat("wt_min", loaded.water_temp.min_val);
            s_prefs.putFloat("wt_tgt", loaded.water_temp.target);
            s_prefs.putFloat("wt_max", loaded.water_temp.max_val);

            s_prefs.putFloat("tds_min", loaded.tds.min_val);
            s_prefs.putFloat("tds_tgt", loaded.tds.target);
            s_prefs.putFloat("tds_max", loaded.tds.max_val);

            s_prefs.putFloat("ph_min", loaded.ph.min_val);
            s_prefs.putFloat("ph_tgt", loaded.ph.target);
            s_prefs.putFloat("ph_max", loaded.ph.max_val);

            s_prefs.putString("l_on", loaded.light_time_on);
            s_prefs.putString("l_off", loaded.light_time_off);
            s_prefs.putBool("maint", loaded.maintenance_mode);
            s_prefs.putBool("init_v1", true);
        } else {
            loaded.air_temp.min_val   = s_prefs.getFloat("at_min", DEFAULT_AIR_TEMP_MIN);
            loaded.air_temp.target    = s_prefs.getFloat("at_tgt", DEFAULT_AIR_TEMP_TARGET);
            loaded.air_temp.max_val   = s_prefs.getFloat("at_max", DEFAULT_AIR_TEMP_MAX);

            loaded.humidity.min_val   = s_prefs.getFloat("rh_min", DEFAULT_HUMIDITY_MIN);
            loaded.humidity.target    = s_prefs.getFloat("rh_tgt", DEFAULT_HUMIDITY_TARGET);
            loaded.humidity.max_val   = s_prefs.getFloat("rh_max", DEFAULT_HUMIDITY_MAX);

            loaded.water_temp.min_val = s_prefs.getFloat("wt_min", DEFAULT_WATER_TEMP_MIN);
            loaded.water_temp.target  = s_prefs.getFloat("wt_tgt", DEFAULT_WATER_TEMP_TARGET);
            loaded.water_temp.max_val = s_prefs.getFloat("wt_max", DEFAULT_WATER_TEMP_MAX);

            loaded.tds.min_val        = s_prefs.getFloat("tds_min", DEFAULT_TDS_MIN);
            loaded.tds.target         = s_prefs.getFloat("tds_tgt", DEFAULT_TDS_TARGET);
            loaded.tds.max_val        = s_prefs.getFloat("tds_max", DEFAULT_TDS_MAX);

            loaded.ph.min_val         = s_prefs.getFloat("ph_min", DEFAULT_PH_MIN);
            loaded.ph.target          = s_prefs.getFloat("ph_tgt", DEFAULT_PH_TARGET);
            loaded.ph.max_val         = s_prefs.getFloat("ph_max", DEFAULT_PH_MAX);

            String sOn  = s_prefs.getString("l_on", DEFAULT_LIGHT_TIME_ON);
            String sOff = s_prefs.getString("l_off", DEFAULT_LIGHT_TIME_OFF);
            int dummyMin = 0;
            if (parseHHMM(sOn.c_str(), dummyMin)) {
                strncpy(loaded.light_time_on, sOn.c_str(), sizeof(loaded.light_time_on) - 1);
                loaded.light_time_on[sizeof(loaded.light_time_on) - 1] = '\0';
            }
            if (parseHHMM(sOff.c_str(), dummyMin)) {
                strncpy(loaded.light_time_off, sOff.c_str(), sizeof(loaded.light_time_off) - 1);
                loaded.light_time_off[sizeof(loaded.light_time_off) - 1] = '\0';
            }
            loaded.maintenance_mode = s_prefs.getBool("maint", false);
        }
        s_prefs.end();
    }

    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        s_config = loaded;
        outConfig = s_config;
        xSemaphoreGive(s_mutex);
    } else {
        s_config = loaded;
        outConfig = loaded;
    }
}

AgronomicConfig getSnapshot() {
    AgronomicConfig snap{};
    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        snap = s_config;
        xSemaphoreGive(s_mutex);
    } else {
        snap = s_config;
    }
    return snap;
}

bool saveThresholds(const AgronomicConfig& updated) {
    if (!validateEnvelope(updated.air_temp, AIR_TEMP_VALID_MIN_C, AIR_TEMP_VALID_MAX_C) ||
        !validateEnvelope(updated.humidity, HUMIDITY_VALID_MIN_PCT, HUMIDITY_VALID_MAX_PCT) ||
        !validateEnvelope(updated.water_temp, WATER_TEMP_VALID_MIN_C, WATER_TEMP_VALID_MAX_C) ||
        !validateEnvelope(updated.tds, TDS_VALID_MIN, 1400.0f) ||
        !validateEnvelope(updated.ph, PH_VALID_MIN, PH_VALID_MAX)) {
        return false;
    }

    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        s_config.air_temp   = updated.air_temp;
        s_config.humidity   = updated.humidity;
        s_config.water_temp = updated.water_temp;
        s_config.tds        = updated.tds;
        s_config.ph         = updated.ph;

        if (s_prefs.begin(NVS_NAMESPACE, false)) {
            s_prefs.putFloat("at_min", s_config.air_temp.min_val);
            s_prefs.putFloat("at_tgt", s_config.air_temp.target);
            s_prefs.putFloat("at_max", s_config.air_temp.max_val);

            s_prefs.putFloat("rh_min", s_config.humidity.min_val);
            s_prefs.putFloat("rh_tgt", s_config.humidity.target);
            s_prefs.putFloat("rh_max", s_config.humidity.max_val);

            s_prefs.putFloat("wt_min", s_config.water_temp.min_val);
            s_prefs.putFloat("wt_tgt", s_config.water_temp.target);
            s_prefs.putFloat("wt_max", s_config.water_temp.max_val);

            s_prefs.putFloat("tds_min", s_config.tds.min_val);
            s_prefs.putFloat("tds_tgt", s_config.tds.target);
            s_prefs.putFloat("tds_max", s_config.tds.max_val);

            s_prefs.putFloat("ph_min", s_config.ph.min_val);
            s_prefs.putFloat("ph_tgt", s_config.ph.target);
            s_prefs.putFloat("ph_max", s_config.ph.max_val);
            s_prefs.end();
        }
        xSemaphoreGive(s_mutex);
        return true;
    }
    return false;
}

bool saveSchedule(const char* timeOn, const char* timeOff) {
    int minOn = 0;
    int minOff = 0;
    if (!parseHHMM(timeOn, minOn) || !parseHHMM(timeOff, minOff)) {
        return false;
    }

    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        strncpy(s_config.light_time_on, timeOn, sizeof(s_config.light_time_on) - 1);
        s_config.light_time_on[sizeof(s_config.light_time_on) - 1] = '\0';

        strncpy(s_config.light_time_off, timeOff, sizeof(s_config.light_time_off) - 1);
        s_config.light_time_off[sizeof(s_config.light_time_off) - 1] = '\0';

        if (s_prefs.begin(NVS_NAMESPACE, false)) {
            s_prefs.putString("l_on", s_config.light_time_on);
            s_prefs.putString("l_off", s_config.light_time_off);
            s_prefs.end();
        }
        xSemaphoreGive(s_mutex);
        return true;
    }
    return false;
}

bool saveMaintenanceMode(bool enabled) {
    if (s_mutex != nullptr && xSemaphoreTake(s_mutex, portMAX_DELAY) == pdTRUE) {
        s_config.maintenance_mode = enabled;
        if (s_prefs.begin(NVS_NAMESPACE, false)) {
            s_prefs.putBool("maint", enabled);
            s_prefs.end();
        }
        xSemaphoreGive(s_mutex);
        return true;
    }
    return false;
}

} // namespace StorageNVS
