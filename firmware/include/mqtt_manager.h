#pragma once

#include "actuators.h"
#include "config.h"
#include "sensors.h"
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

namespace MqttManager {

// Initialize non-blocking Wi-Fi STA, WIB (UTC+7) NTP sync, and ESP-IDF MQTT 5.0 client.
// Optional notifyTaskOnDownlink is woken when schedule/mode/override downlinks arrive.
void init(TaskHandle_t notifyTaskOnDownlink = nullptr);

// Non-blocking periodic check (called on Core 0) to start MQTT once Wi-Fi gets IP
// and recover Wi-Fi STA link if router drops.
void pollNetworkHealth();

// Uplink: hydro/{node_id}/up/telemetry (QoS 0, every 10 s)
void publishTelemetry(const SensorSnapshot& snap, const ActuationReport& actReport);

// Uplink: hydro/{node_id}/up/actuation (QoS 1, event-driven MANUAL_OVERRIDE & SCHEDULED)
void publishActuationEvent(const ActuationReport& eventReport);

// Uplink: hydro/{node_id}/up/status (QoS 1, Stage 3 SENSOR_FAULT & Stage 4 AUTO_RESOLVED)
void publishSensorStatusEvent(const SensorStatusEvent& statusEvent);

bool isConnected();

} // namespace MqttManager
