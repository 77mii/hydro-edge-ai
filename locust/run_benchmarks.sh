#!/usr/bin/env bash
set -euo pipefail

TIER="${1:-smoke}"
PIPELINE="${2:-both}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
RESULTS_DIR="${SCRIPT_DIR}/results"
mkdir -p "${RESULTS_DIR}"
chmod 777 "${RESULTS_DIR}"

PROCESSES=1
case "${TIER}" in
  smoke)
    USERS=10
    SPAWN_RATE=5
    RUN_TIME="15s"
    PROCESSES=1
    ;;
  baseline)
    USERS=10
    SPAWN_RATE=5
    RUN_TIME="180s"
    PROCESSES=1
    ;;
  stress250)
    USERS=250
    SPAWN_RATE=25
    RUN_TIME="300s"
    PROCESSES=4
    ;;
  stress500)
    USERS=500
    SPAWN_RATE=25
    RUN_TIME="300s"
    PROCESSES=4
    ;;
  *)
    echo "Usage: $0 [smoke|baseline|stress250|stress500] [both|http|mqtt]"
    exit 1
    ;;
esac

STAMP="$(date +%Y%m%d_%H%M%S)"
CONTAINERS=(hydro_mosquitto hydro_nodered hydro_mysql hydro_laravel_app hydro_nginx)

run_single_pipeline() {
  local mode="$1"
  local locustfile=""
  local extra_args=()

  if [[ "${mode}" == "http" ]]; then
    locustfile="/mnt/locust/locustfile_http.py"
    extra_args=(--host http://nginx)
  elif [[ "${mode}" == "mqtt" ]]; then
    locustfile="/mnt/locust/locustfile_mqtt.py"
  else
    echo "Unsupported pipeline: ${mode}"
    exit 1
  fi

  if [[ "${PROCESSES}" -gt 1 ]]; then
    extra_args+=(--processes "${PROCESSES}")
  fi

  local run_tag="${TIER}_${mode}_${STAMP}"
  local stats_csv="${RESULTS_DIR}/${run_tag}_docker_stats.csv"

  echo ""
  echo ">>> Starting ${TIER} benchmark [${mode}] | RUN_TAG=${run_tag} | users=${USERS}, spawn=${SPAWN_RATE}/s, duration=${RUN_TIME}, processes=${PROCESSES}"
  echo "timestamp,container,cpu_pct,mem_usage" > "${stats_csv}"

  docker rm -f hydro_locust >/dev/null 2>&1 || true

  (
    while true; do
      ts="$(date +%Y-%m-%dT%H:%M:%S)"
      targets=("${CONTAINERS[@]}")
      if docker inspect -f '{{.State.Running}}' hydro_locust 2>/dev/null | grep -qx "true"; then
        targets+=(hydro_locust)
      fi
      docker stats --no-stream --format "${ts},{{.Name}},{{.CPUPerc}},{{.MemUsage}}" "${targets[@]}" >> "${stats_csv}" 2>/dev/null || true
      sleep 2
    done
  ) &
  local stats_pid=$!

  set +e
  docker compose -f "${PROJECT_DIR}/docker-compose.yml" --profile benchmark run --rm \
    --name hydro_locust \
    -e "RUN_TAG=${run_tag}" \
    -e "LOCUST_PROCESSES=${PROCESSES}" \
    locust \
    -f "${locustfile}" \
    "${extra_args[@]}" \
    --headless \
    -u "${USERS}" \
    -r "${SPAWN_RATE}" \
    -t "${RUN_TIME}" \
    --only-summary
  local locust_rc=$?
  set -e

  kill "${stats_pid}" 2>/dev/null || true
  wait "${stats_pid}" 2>/dev/null || true

  echo ">>> Waiting 5s for final Node-RED 1s batch flush..."
  sleep 5

  docker compose -f "${PROJECT_DIR}/docker-compose.yml" --profile benchmark run --rm \
    --entrypoint python3 \
    locust \
    /mnt/locust/analyze_benchmark.py --run-tag "${run_tag}" --results-dir /mnt/locust/results

  if [[ ${locust_rc} -ne 0 ]]; then
    echo "WARNING: Locust exited with status ${locust_rc} for ${run_tag} (non-zero failures recorded)."
  fi
}

if [[ "${PIPELINE}" == "both" || "${PIPELINE}" == "http" ]]; then
  run_single_pipeline "http"
fi

if [[ "${PIPELINE}" == "both" || "${PIPELINE}" == "mqtt" ]]; then
  run_single_pipeline "mqtt"
fi
