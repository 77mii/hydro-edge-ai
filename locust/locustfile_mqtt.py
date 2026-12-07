"""Proposed MQTT 5.0 QoS 0 -> Mosquitto -> Node-RED Micro-Batching load test."""

import json
import os
import threading
import time
from pathlib import Path

import gevent
from gevent.event import Event as GeventEvent
import paho.mqtt.client as mqtt
from locust import User, constant_pacing, events, task
from locust.runners import MasterRunner

MQTT_BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "mosquitto")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
RUN_TAG = os.getenv("RUN_TAG", "mqtt_test")
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", "/mnt/locust/results"))

_lock = threading.Lock()
_user_seq = 0
_m_tx = 0
_tx_failures = 0
_first_tx_s: float | None = None
_last_tx_s: float | None = None


def _next_node_code(environment) -> str:
    global _user_seq
    num_workers = max(
        int(getattr(environment.parsed_options, "processes", None) or os.getenv("LOCUST_PROCESSES", "1")),
        1,
    )
    worker_idx = max(int(getattr(environment.runner, "worker_index", 0) or 0), 0)
    with _lock:
        seq = _user_seq
        _user_seq += 1
    slot = ((worker_idx + seq * num_workers) % 500) + 1
    return f"sim_node_{slot:03d}"


def _write_worker_meta(environment, **kwargs) -> None:  # noqa: ARG001
    if isinstance(getattr(environment, "runner", None), MasterRunner):
        return

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    worker_idx = int(getattr(getattr(environment, "runner", None), "worker_index", 0) or 0)
    pid = os.getpid()

    with _lock:
        delta_t = max((_last_tx_s - _first_tx_s), 1.0) if (_first_tx_s and _last_tx_s) else 0.0
        meta = {
            "pipeline": "mqtt_nodered_batch",
            "run_tag": RUN_TAG,
            "pid": pid,
            "worker_index": worker_idx,
            "m_tx": _m_tx,
            "tx_failures": _tx_failures,
            "first_tx_s": _first_tx_s,
            "last_tx_s": _last_tx_s,
            "delta_t_total_s": round(delta_t, 6),
        }

    meta_path = RESULTS_DIR / f"{RUN_TAG}_worker_{pid}_meta.json"
    tmp_path = RESULTS_DIR / f"{RUN_TAG}_worker_{pid}_meta.json.tmp"
    tmp_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.replace(tmp_path, meta_path)


@events.test_start.add_listener
def _on_test_start(environment, **kwargs) -> None:  # noqa: ARG001
    global _user_seq, _m_tx, _tx_failures, _first_tx_s, _last_tx_s
    with _lock:
        _user_seq = 0
        _m_tx = 0
        _tx_failures = 0
        _first_tx_s = None
        _last_tx_s = None


@events.test_stop.add_listener
def _on_test_stop(environment, **kwargs) -> None:
    _write_worker_meta(environment, **kwargs)


@events.quitting.add_listener
def _on_quitting(environment, **kwargs) -> None:
    _write_worker_meta(environment, **kwargs)


class HydroMqttNode(User):
    wait_time = constant_pacing(1.0)

    def on_start(self) -> None:
        self.node_id = _next_node_code(self.environment)
        self.topic = f"hydro/{self.node_id}/up/telemetry"
        self._connected_evt = GeventEvent()
        self._connect_rc = None

        self.mqtt_client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.node_id,
            protocol=mqtt.MQTTv5,
        )

        def _on_connect(client, userdata, flags, reason_code, properties=None) -> None:  # noqa: ARG001
            self._connect_rc = reason_code
            if not getattr(reason_code, "is_failure", False):
                self._connected_evt.set()

        self.mqtt_client.on_connect = _on_connect
        self.mqtt_client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, keepalive=60)
        self.mqtt_client.loop_start()

        if not self._connected_evt.wait(timeout=10.0):
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
            raise RuntimeError(
                f"MQTT connect timeout/failure for {self.node_id} (rc={self._connect_rc})"
            )

    def on_stop(self) -> None:
        try:
            gevent.sleep(0.5)
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
        except Exception:  # noqa: BLE001
            pass

    @task
    def publish_telemetry(self) -> None:
        global _m_tx, _tx_failures, _first_tx_s, _last_tx_s
        now_s = time.time()
        tx_ms = int(now_s * 1000)

        payload_str = json.dumps(
            {
                "node_id": self.node_id,
                "ts": tx_ms,
                "pH": 6.02,
                "tds": 710.50,
                "water_temp": 24.60,
                "air_temp": 23.10,
                "humidity": 68.40,
                "actuator_type": "IDLE",
                "action_state": "OFF",
                "duration": 0,
                "triggered_by": "AI_AUTO",
                "stale_flags": [],
                "fault_flags": [],
                "run_tag": RUN_TAG,
            }
        )

        with _lock:
            _m_tx += 1
            if _first_tx_s is None:
                _first_tx_s = now_s
            _last_tx_s = now_s

        start_perf = time.perf_counter()
        exc = None
        try:
            info = self.mqtt_client.publish(self.topic, payload=payload_str, qos=0)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"MQTT publish failed rc={info.rc}")
            info.wait_for_publish(timeout=5.0)
        except Exception as err:  # noqa: BLE001
            exc = err
            with _lock:
                _tx_failures += 1

        elapsed_ms = (time.perf_counter() - start_perf) * 1000.0
        self.environment.events.request.fire(
            request_type="MQTT",
            name="PUBLISH hydro/+/up/telemetry (QoS 0)",
            response_time=elapsed_ms,
            response_length=len(payload_str),
            exception=exc,
        )
