"""Direct HTTP Baseline load test (Simulated ESP32 -> Nginx/Laravel /api/v1/ingest/direct)."""

import json
import os
import threading
import time
from pathlib import Path

from locust import FastHttpUser, constant_pacing, events, task
from locust.runners import MasterRunner

RUN_TAG = os.getenv("RUN_TAG", "http_test")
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
            "pipeline": "http_direct",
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


class HydroHttpNode(FastHttpUser):
    host = os.getenv("TARGET_HTTP_HOST", "http://nginx")
    wait_time = constant_pacing(1.0)

    def on_start(self) -> None:
        self.node_id = _next_node_code(self.environment)

    @task
    def send_direct_telemetry(self) -> None:
        global _m_tx, _tx_failures, _first_tx_s, _last_tx_s
        now_s = time.time()
        tx_ms = int(now_s * 1000)

        payload = {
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

        with _lock:
            _m_tx += 1
            if _first_tx_s is None:
                _first_tx_s = now_s
            _last_tx_s = now_s

        with self.client.post(
            "/api/v1/ingest/direct",
            json=payload,
            headers={"Accept": "application/json"},
            name="POST /api/v1/ingest/direct",
            catch_response=True,
        ) as resp:
            if resp.status_code not in (200, 201):
                with _lock:
                    _tx_failures += 1
                resp.failure(f"HTTP {resp.status_code}")
            else:
                resp.success()
