#pragma once

#include "config.h"
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

namespace StorageNVS {

// Initialize NVS namespace and load persisted configuration (or Pakcoy defaults on first boot)
void init(SemaphoreHandle_t configMutex, AgronomicConfig& outConfig);

// Thread-safe getters/updaters that also persist changes to NVS immediately
AgronomicConfig getSnapshot();
bool saveThresholds(const AgronomicConfig& updated);
bool saveSchedule(const char* timeOn, const char* timeOff);
bool saveMaintenanceMode(bool enabled);

// Validate "HH:MM" 24-hour wall-clock format and convert to minutes since midnight [0..1439]
bool parseHHMM(const char* hhmm, int& outMinutes);

} // namespace StorageNVS
