#include "mqtt_manager.h"
#include "storage_nvs.h"
#include <ArduinoJson.h>
#include <WiFi.h>
#include <esp_idf_version.h>
#include <esp_timer.h>
#include <mqtt_client.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <time.h>

namespace MqttManager {

namespace {

esp_mqtt_client_handle_t s_client            = nullptr;
volatile bool            s_mqttStarted       = false;
volatile bool            s_mqttConnected     = false;
TaskHandle_t             s_notifyTask        = nullptr;
int64_t                  s_lastWifiRetryUs   = 0;

char s_clientId[48];
char s_lwtPayload[160];

// Locked Topic Contracts
char s_topicUpTelemetry[64];
char s_topicUpActuation[64];
char s_topicUpStatus[64];

char s_topicDownThresholds[64];
char s_topicDownSchedule[64];
char s_topicDownMode[64];
char s_topicDownOverride[64];

int64_t getUnixTimestamp() {
    time_t now = 0;
    time(&now);
    if (now > 1700000000) {
        return static_cast<int64_t>(now);
    }
    return esp_timer_get_time() / 1000000LL;
}

float round2dp(float val) {
    return roundf(val * 100.0f) / 100.0f;
}

void enqueueJson(const char* topic, const JsonDocument& doc, int qos, int retain) {
    if (s_client == nullptr) {
        return;
    }
    // Drop QoS 0 telemetry while disconnected so outbox remains reserved for QoS 1 events
    if (qos == 0 && !s_mqttConnected) {
        return;
    }
    char buffer[640];
    size_t len = serializeJson(doc, buffer, sizeof(buffer));
    if (len == 0 || len >= sizeof(buffer)) {
        return;
    }
    esp_mqtt_client_enqueue(s_client, topic, buffer, static_cast<int>(len), qos, retain, true);
}

void publishAckStatus(const char* eventName, bool ok, const char* detail) {
    JsonDocument doc;
    doc["node_id"] = SECRET_NODE_ID;
    doc["ts"]      = getUnixTimestamp();
    doc["status"]  = ok ? "OK" : "REJECTED";
    doc["event"]   = eventName;
    doc["detail"]  = detail;
    enqueueJson(s_topicUpStatus, doc, 1, 0);
}

void publishOnlineHeartbeat() {
    AgronomicConfig cfg = StorageNVS::getSnapshot();
    JsonDocument doc;
    doc["node_id"]          = SECRET_NODE_ID;
    doc["ts"]               = getUnixTimestamp();
    doc["status"]           = "ONLINE";
    doc["event"]            = "CONNECTED";
    doc["maintenance_mode"] = cfg.maintenance_mode;
    enqueueJson(s_topicUpStatus, doc, 1, 1);
}

void extractEnvelopeField(JsonDocument& doc,
                          const char* objKey,
                          const char* altObjKey,
                          const char* flatPrefix,
                          ParameterEnvelope& ioEnv) {
    JsonVariantConst obj = doc[objKey];
    if (obj.isNull() && altObjKey != nullptr) {
        obj = doc[altObjKey];
    }
    if (obj.is<JsonObjectConst>()) {
        if (!obj["min"].isNull())    ioEnv.min_val = obj["min"].as<float>();
        if (!obj["target"].isNull()) ioEnv.target  = obj["target"].as<float>();
        if (!obj["max"].isNull())    ioEnv.max_val = obj["max"].as<float>();
        return;
    }

    char keyBuf[32];
    snprintf(keyBuf, sizeof(keyBuf), "%s_min", flatPrefix);
    if (!doc[keyBuf].isNull()) ioEnv.min_val = doc[keyBuf].as<float>();

    snprintf(keyBuf, sizeof(keyBuf), "%s_target", flatPrefix);
    if (!doc[keyBuf].isNull()) ioEnv.target = doc[keyBuf].as<float>();

    snprintf(keyBuf, sizeof(keyBuf), "%s_max", flatPrefix);
    if (!doc[keyBuf].isNull()) ioEnv.max_val = doc[keyBuf].as<float>();
}

void handleDownlinkThresholds(JsonDocument& doc) {
    AgronomicConfig cfg = StorageNVS::getSnapshot();

    extractEnvelopeField(doc, "air_temp",   nullptr, "air_temp",   cfg.air_temp);
    extractEnvelopeField(doc, "humidity",   nullptr, "humidity",   cfg.humidity);
    extractEnvelopeField(doc, "water_temp", nullptr, "water_temp", cfg.water_temp);
    extractEnvelopeField(doc, "tds",        nullptr, "tds",        cfg.tds);
    extractEnvelopeField(doc, "pH",         "ph",    "ph",         cfg.ph);

    bool ok = StorageNVS::saveThresholds(cfg);
    publishAckStatus("THRESHOLDS_UPDATED", ok, ok ? "Persisted to NVS" : "Bounds validation failed");
}

void handleDownlinkSchedule(JsonDocument& doc) {
    AgronomicConfig cur = StorageNVS::getSnapshot();
    const char* tOn  = doc["time_on"]  | cur.light_time_on;
    const char* tOff = doc["time_off"] | cur.light_time_off;

    bool ok = StorageNVS::saveSchedule(tOn, tOff);
    publishAckStatus("SCHEDULE_UPDATED", ok, ok ? "Persisted to NVS" : "Invalid HH:MM format");
    if (ok && s_notifyTask != nullptr) {
        xTaskNotifyGive(s_notifyTask);
    }
}

void handleDownlinkMode(JsonDocument& doc) {
    if (doc["maintenance_mode"].isNull()) {
        publishAckStatus("MODE_UPDATED", false, "Missing maintenance_mode field");
        return;
    }
    bool maint = doc["maintenance_mode"].as<bool>();
    bool ok = StorageNVS::saveMaintenanceMode(maint);
    if (ok) {
        Actuators::enforceMaintenanceSafeState(maint);
    }
    publishAckStatus("MODE_UPDATED", ok, maint ? "MAINTENANCE_ACTIVE" : "AI_AUTO_ACTIVE");
}

void handleDownlinkOverride(JsonDocument& doc) {
    const char* actuatorType = doc["actuator_type"] | "";
    uint32_t durationSec     = doc["duration"] | 0U;

    bool turnOn = false;
    if (doc["action_state"].is<const char*>()) {
        const char* stateStr = doc["action_state"].as<const char*>();
        if (strcasecmp(stateStr, "ON") == 0) {
            turnOn = true;
        } else if (strcasecmp(stateStr, "OFF") == 0) {
            turnOn = false;
        } else {
            publishAckStatus("OVERRIDE_REJECTED", false, "Invalid action_state");
            return;
        }
    } else if (doc["action_state"].is<bool>()) {
        turnOn = doc["action_state"].as<bool>();
    } else {
        publishAckStatus("OVERRIDE_REJECTED", false, "Missing action_state");
        return;
    }

    ActuationReport logReport{};
    if (Actuators::applyManualOverride(actuatorType, turnOn, durationSec, logReport)) {
        publishActuationEvent(logReport);
    } else {
        publishAckStatus("OVERRIDE_REJECTED", false, "Safety lockout or invalid parameters");
    }
}

void handleIncomingData(const char* topic, int topicLen, const char* data, int dataLen) {
    if (topic == nullptr || data == nullptr || topicLen <= 0 || dataLen <= 0) {
        return;
    }
    char topicBuf[80];
    int copyLen = (topicLen < static_cast<int>(sizeof(topicBuf) - 1))
                      ? topicLen
                      : static_cast<int>(sizeof(topicBuf) - 1);
    memcpy(topicBuf, topic, static_cast<size_t>(copyLen));
    topicBuf[copyLen] = '\0';

    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, data, static_cast<size_t>(dataLen));
    if (err) {
        publishAckStatus("JSON_PARSE_ERROR", false, err.c_str());
        return;
    }

    if (strcmp(topicBuf, s_topicDownThresholds) == 0) {
        handleDownlinkThresholds(doc);
    } else if (strcmp(topicBuf, s_topicDownSchedule) == 0) {
        handleDownlinkSchedule(doc);
    } else if (strcmp(topicBuf, s_topicDownMode) == 0) {
        handleDownlinkMode(doc);
    } else if (strcmp(topicBuf, s_topicDownOverride) == 0) {
        handleDownlinkOverride(doc);
    }
}

void mqttEventHandler(void* handlerArgs, esp_event_base_t base, int32_t eventId, void* eventData) {
    (void)handlerArgs;
    (void)base;
    esp_mqtt_event_handle_t event = static_cast<esp_mqtt_event_handle_t>(eventData);
    if (event == nullptr) {
        return;
    }

    switch (static_cast<esp_mqtt_event_id_t>(eventId)) {
        case MQTT_EVENT_CONNECTED:
            s_mqttConnected = true;
            // Subscribe to all 4 locked downlink topics with QoS 1
            esp_mqtt_client_subscribe_single(event->client, s_topicDownThresholds, 1);
            esp_mqtt_client_subscribe_single(event->client, s_topicDownSchedule,   1);
            esp_mqtt_client_subscribe_single(event->client, s_topicDownMode,       1);
            esp_mqtt_client_subscribe_single(event->client, s_topicDownOverride,   1);
            publishOnlineHeartbeat();
            break;

        case MQTT_EVENT_DISCONNECTED:
            s_mqttConnected = false;
            break;

        case MQTT_EVENT_DATA:
            if (event->current_data_offset == 0 && event->data_len == event->total_data_len) {
                handleIncomingData(event->topic, event->topic_len, event->data, event->data_len);
            }
            break;

        default:
            break;
    }
}

void initMqttClientHandle() {
    snprintf(s_clientId, sizeof(s_clientId), "hydro_%s", SECRET_NODE_ID);
    snprintf(s_lwtPayload, sizeof(s_lwtPayload),
             "{\"node_id\":\"%s\",\"status\":\"OFFLINE\",\"event\":\"LWT_DISCONNECT\"}",
             SECRET_NODE_ID);

    snprintf(s_topicUpTelemetry,    sizeof(s_topicUpTelemetry),    "hydro/%s/up/telemetry",    SECRET_NODE_ID);
    snprintf(s_topicUpActuation,    sizeof(s_topicUpActuation),    "hydro/%s/up/actuation",    SECRET_NODE_ID);
    snprintf(s_topicUpStatus,       sizeof(s_topicUpStatus),       "hydro/%s/up/status",       SECRET_NODE_ID);

    snprintf(s_topicDownThresholds, sizeof(s_topicDownThresholds), "hydro/%s/down/thresholds", SECRET_NODE_ID);
    snprintf(s_topicDownSchedule,   sizeof(s_topicDownSchedule),   "hydro/%s/down/schedule",   SECRET_NODE_ID);
    snprintf(s_topicDownMode,       sizeof(s_topicDownMode),       "hydro/%s/down/mode",       SECRET_NODE_ID);
    snprintf(s_topicDownOverride,   sizeof(s_topicDownOverride),   "hydro/%s/down/override",   SECRET_NODE_ID);

    esp_mqtt_client_config_t mqttCfg{};
#if ESP_IDF_VERSION_MAJOR >= 5
    mqttCfg.broker.address.uri                  = SECRET_MQTT_BROKER_URI;
    mqttCfg.credentials.client_id               = s_clientId;
    if (strlen(SECRET_MQTT_USERNAME) > 0) {
        mqttCfg.credentials.username            = SECRET_MQTT_USERNAME;
    }
    if (strlen(SECRET_MQTT_PASSWORD) > 0) {
        mqttCfg.credentials.authentication.password = SECRET_MQTT_PASSWORD;
    }
    mqttCfg.session.protocol_ver                = MQTT_PROTOCOL_V_5;
    mqttCfg.session.keepalive                   = 60;
    mqttCfg.session.last_will.topic             = s_topicUpStatus;
    mqttCfg.session.last_will.msg               = s_lwtPayload;
    mqttCfg.session.last_will.msg_len           = static_cast<int>(strlen(s_lwtPayload));
    mqttCfg.session.last_will.qos               = 1;
    mqttCfg.session.last_will.retain            = 1;
    mqttCfg.network.reconnect_timeout_ms        = 5000;
    mqttCfg.network.timeout_ms                  = 5000;
    mqttCfg.buffer.size                         = 1024;
    mqttCfg.buffer.out_size                     = 1024;
    mqttCfg.outbox.limit                        = 8192;
#else
    mqttCfg.uri                  = SECRET_MQTT_BROKER_URI;
    mqttCfg.client_id            = s_clientId;
    if (strlen(SECRET_MQTT_USERNAME) > 0) {
        mqttCfg.username         = SECRET_MQTT_USERNAME;
    }
    if (strlen(SECRET_MQTT_PASSWORD) > 0) {
        mqttCfg.password         = SECRET_MQTT_PASSWORD;
    }
    mqttCfg.protocol_ver         = MQTT_PROTOCOL_V_5;
    mqttCfg.keepalive            = 60;
    mqttCfg.lwt_topic            = s_topicUpStatus;
    mqttCfg.lwt_msg              = s_lwtPayload;
    mqttCfg.lwt_msg_len          = static_cast<int>(strlen(s_lwtPayload));
    mqttCfg.lwt_qos              = 1;
    mqttCfg.lwt_retain           = 1;
    mqttCfg.reconnect_timeout_ms = 5000;
    mqttCfg.buffer_size          = 1024;
#endif

    s_client = esp_mqtt_client_init(&mqttCfg);
    if (s_client == nullptr) {
        // Fallback if precompiled Arduino-ESP32 libmqtt.a lacks CONFIG_MQTT_PROTOCOL_5 in sdkconfig
#if ESP_IDF_VERSION_MAJOR >= 5
        mqttCfg.session.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
#else
        mqttCfg.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
#endif
        s_client = esp_mqtt_client_init(&mqttCfg);
    }

    if (s_client != nullptr) {
        esp_mqtt_client_register_event(s_client, MQTT_EVENT_ANY, mqttEventHandler, nullptr);
    }
}

} // namespace

void init(TaskHandle_t notifyTaskOnDownlink) {
    s_notifyTask = notifyTaskOnDownlink;

    // Non-blocking Wi-Fi STA initialization + WIB (UTC+7) NTP time sync
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(SECRET_WIFI_SSID, SECRET_WIFI_PASSWORD);
    s_lastWifiRetryUs = esp_timer_get_time();

    configTzTime(POSIX_TZ_WIB, NTP_SERVER_PRIMARY, NTP_SERVER_SECONDARY);

    initMqttClientHandle();
}

void pollNetworkHealth() {
    const wl_status_t wf = WiFi.status();
    const int64_t nowUs  = esp_timer_get_time();

    if (wf == WL_CONNECTED) {
        if (!s_mqttStarted && s_client != nullptr) {
            if (esp_mqtt_client_start(s_client) == ESP_OK) {
                s_mqttStarted = true;
            }
        }
    } else {
        // Non-blocking Wi-Fi reconnect retry every 20 s without halting TinyML tasks
        if (nowUs - s_lastWifiRetryUs >= 20000000LL) {
            s_lastWifiRetryUs = nowUs;
            WiFi.reconnect();
        }
    }
}

void publishTelemetry(const SensorSnapshot& snap, const ActuationReport& actReport) {
    JsonDocument doc;
    doc["node_id"] = SECRET_NODE_ID;
    doc["ts"]      = getUnixTimestamp();

    if (snap.ph_valid_json) {
        doc["pH"] = round2dp(snap.ph);
    } else {
        doc["pH"] = nullptr;
    }

    if (snap.tds_valid_json) {
        doc["tds"] = roundf(snap.tds * 10.0f) / 10.0f;
    } else {
        doc["tds"] = nullptr;
    }

    if (snap.water_temp_valid_json) {
        doc["water_temp"] = roundf(snap.water_temp * 10.0f) / 10.0f;
    } else {
        doc["water_temp"] = nullptr;
    }

    if (snap.air_temp_valid_json) {
        doc["air_temp"] = roundf(snap.air_temp * 10.0f) / 10.0f;
    } else {
        doc["air_temp"] = nullptr;
    }

    if (snap.humidity_valid_json) {
        doc["humidity"] = roundf(snap.humidity * 10.0f) / 10.0f;
    } else {
        doc["humidity"] = nullptr;
    }

    doc["actuator_type"] = actReport.actuator_type;
    doc["action_state"]  = actReport.action_state;
    doc["duration"]      = actReport.duration;
    doc["triggered_by"]  = actReport.triggered_by;

    JsonArray staleFlags = doc["stale_flags"].to<JsonArray>();
    JsonArray faultFlags = doc["fault_flags"].to<JsonArray>();

    for (size_t i = 0; i < SENSOR_COUNT; ++i) {
        SensorId id = static_cast<SensorId>(i);
        if (snap.states[i] == SENSOR_STATE_STALE) {
            staleFlags.add(Sensors::sensorIdToName(id));
        } else if (snap.states[i] == SENSOR_STATE_FAULT) {
            faultFlags.add(Sensors::sensorIdToName(id));
        }
    }

    enqueueJson(s_topicUpTelemetry, doc, 0, 0);
}

void publishActuationEvent(const ActuationReport& eventReport) {
    JsonDocument doc;
    doc["node_id"]       = SECRET_NODE_ID;
    doc["ts"]            = getUnixTimestamp();
    doc["actuator_type"] = eventReport.actuator_type;
    doc["action_state"]  = eventReport.action_state;
    doc["duration"]      = eventReport.duration;
    doc["triggered_by"]  = eventReport.triggered_by;

    enqueueJson(s_topicUpActuation, doc, 1, 0);
}

void publishSensorStatusEvent(const SensorStatusEvent& statusEvent) {
    JsonDocument doc;
    doc["node_id"]     = SECRET_NODE_ID;
    doc["ts"]          = getUnixTimestamp();
    doc["status"]      = statusEvent.event_type;
    doc["event"]       = statusEvent.event_type;
    doc["sensor"]      = statusEvent.sensor_name;
    doc["subsystem"]   = statusEvent.subsystem;
    doc["fault_count"] = statusEvent.fault_count;

    enqueueJson(s_topicUpStatus, doc, 1, 0);
}

bool isConnected() {
    return s_mqttConnected;
}

} // namespace MqttManager
