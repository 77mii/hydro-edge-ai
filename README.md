# Distributed Edge-AI NFT Hydroponics System (`hydro-edge-ai`)

Official open-source code, hardware schematics, TinyML training pipeline, Dockerized backend/IoT infrastructure, load-benchmarking suite, and empirical datasets for the **Distributed Edge-AI Nutrient Film Technique (NFT) Hydroponics System**.

---

## Architecture Overview

```text
+-----------------------------------+       MQTT 5.0 (QoS 0/1, :1883)     +------------------------+
| Physical ESP32 Edge-AI Nodes      | ----------------------------------> | Eclipse Mosquitto 2.0  |
| (./firmware — PlatformIO)         | <---------------------------------- | (hydro_mosquitto)      |
+-----------------------------------+       Downlink Control Topics       +------------------------+
                 |                                                                  |
                 | Direct HTTP Baseline (:8080)                                     | Subscribe / Publish
                 v                                                                  v
+-----------------------------------+       HTTP Webhook / REST API       +------------------------+
| Nginx 1.27 (hydro_nginx :8080)    | <---------------------------------> | Node-RED 4.0           |
|   -> PHP 8.3-FPM Laravel 11       |       (http://nginx/api &           | (hydro_nodered :1880)  |
|      (hydro_laravel_app :9000)    |        http://nodered:1880/downlink)|                        |
+-----------------------------------+                                     +------------------------+
                 |
                 v
+-----------------------------------+
| MySQL 8.0 (hydro_mysql :3306)     |
| Database: hydroponics             |
+-----------------------------------+

Load Benchmarking (profile: benchmark)
  Locust 2.32.2 + paho-mqtt 2.1.0 (./locust — hydro_locust :8089)
    - locustfile_http.py : Direct HTTP baseline -> http://nginx/api/v1/ingest/direct
    - locustfile_mqtt.py : MQTT QoS 0 -> mosquitto:1883 -> Node-RED micro-batching -> /api/v1/ingest/batch
```

---

## Repository Layout

```text
hydro-edge-ai/
├── docker-compose.yml             # Multi-container stack (Mosquitto, Node-RED, MySQL 8.0, Laravel 11, Nginx, Locust)
├── .env.example                   # Root Docker stack environment template
├── .gitignore                     # Strict repository hygiene rules
├── LICENSE                        # MIT License (code & hardware schematics)
├── README.md                      # Architecture, quickstart, artifact mapping & licensing guide
├── docker/
│   ├── laravel/                   # PHP 8.3-FPM Alpine Dockerfile & tuned www.conf pool (pm.max_children=50)
│   ├── mosquitto/config/          # Eclipse Mosquitto 2.0 broker configuration
│   └── nginx/default.conf         # Nginx 1.27 reverse proxy configuration
├── nodered/
│   └── flows_backup/flows.json    # Stateless MQTT-to-HTTP micro-batching & QoS 1 downlink bridge flows
├── laravel/                       # Laravel 11 web platform (3-tier RBAC, telemetry ingestion, alerts Kanban)
│   ├── app/Policies/              # Administrator, Agronomist & Operator authorization policies
│   ├── database/migrations/       # Relational schema migrations (nodes, sensor_logs, actuation_logs, alerts, configs)
│   └── tests/Feature/             # Automated PHPUnit RBAC policy verification suite (RbacAuthorizationTest.php)
├── firmware/                      # ESP32 PlatformIO firmware (dual Decision-Tree TinyML, NVS failsafe, trimmed-mean ADC)
│   ├── platformio.ini             # Espressif32 build configuration
│   ├── climate_model.h            # Exported C++ ClimateTree header
│   ├── nutrient_model.h           # Exported C++ NutrientTree header
│   ├── parity_test_vectors.h      # Bit-exact Python-to-ESP32 parity test vectors
│   ├── include/                   # Firmware headers & secrets.example.h template
│   └── src/                       # Sensor conditioning, TinyML runner, actuator hysteresis, NVS & MQTT manager
├── tinyml/                        # Scikit-learn + micromlgen training pipeline & labeled datasets
│   ├── ta.py                      # Decision-tree training, evaluation & C++ header export script
│   ├── climate_dataset.csv        # Climate control training/evaluation dataset
│   ├── nutrient_dataset.csv       # Nutrient & pH dosing training/evaluation dataset
│   ├── climatetree_cm.png         # Raw ClimateTree confusion matrix plot
│   ├── nutrienttree_cm.png        # Raw NutrientTree confusion matrix plot
│   ├── traininglog.txt            # Recorded training metrics & cross-validation output
│   └── requirements.txt           # Python dependencies for TinyML training
├── hardware/                      # KiCad 9.0 hardware design & schematic exports
│   ├── IoT TA.kicad_pro           # KiCad project configuration
│   ├── IoT TA.kicad_sch           # Full ESP32 + isolated analog sensor + 8-channel relay schematic
│   ├── schematic.pdf              # Vector PDF schematic export
│   └── schematic.png              # 300-DPI raster PNG schematic export
├── locust/                        # Distributed scalability stress-test suite (10 to 500 virtual nodes)
│   ├── Dockerfile                 # Locust 2.32.2 + paho-mqtt 2.1.0 container image
│   ├── locustfile_http.py         # Direct HTTP ingestion workload
│   ├── locustfile_mqtt.py         # MQTT QoS 0 + Node-RED micro-batching workload
│   ├── run_benchmarks.sh          # Automated multi-tier benchmark runner & Docker stats collector
│   ├── analyze_benchmark.py       # Throughput, latency percentile & packet-loss analyzer
│   ├── build_benchmark_md.py      # Markdown summary report generator
│   ├── plot_figure7.py            # Figure 7 multi-panel benchmark plotter
│   └── results/                   # 8 validated benchmark run sets, summary CSV/MD & Figure 7 outputs
├── data/
│   ├── cultivation/               # Physical NFT cultivation trial logs, signal-conditioning audits & Figure 5 plots
│   └── embedded/                  # ESP32 3-build Flash/SRAM footprint, parity/latency CSV & RBAC matrix
├── scripts/                       # Reproducible analysis & publication figure builders
│   ├── extract_section31.py       # Section 3.1 database/trial extractor & Figure 5 generator
│   ├── build_figure4.py           # Figure 4 Pakcoy morphology composite builder
│   ├── build_figure6.py           # Figure 6 side-by-side confusion matrix builder
│   └── build_figure8.py           # Figure 8 3-tier RBAC dashboard mosaic builder
└── figures/                       # Publication-ready 300-DPI PNG & vector PDF figures
    ├── figure4_pakcoy_leaves_300dpi.{png,pdf}
    ├── figure6_confusion_matrices{_300dpi.png,.pdf}
    ├── figure8_rbac_dashboards{_300dpi.png,.pdf}
    └── inputs/                    # Raw Pakcoy photographs & full-resolution RBAC UI screenshots
```

---

## Paper Artifact Mapping

| Manuscript Component | Repository Paths | Description |
| :--- | :--- | :--- |
| **Hardware Schematic** | `hardware/IoT TA.kicad_sch`, `hardware/schematic.{pdf,png}` | KiCad 9.0 schematic for ESP32-DevKitC, isolated SEN0244 TDS & PH-4502C stages, SHT20, DS18B20, and 8-channel relay actuators |
| **ESP32 Edge-AI Firmware** | `firmware/src/`, `firmware/include/`, `firmware/platformio.ini` | FreeRTOS/Arduino firmware with burst trimmed-mean ADC filtering, local hysteresis/cooldown interlocks, NVS caching, and MQTT QoS 0/1 |
| **TinyML Datasets & Models** | `tinyml/climate_dataset.csv`, `tinyml/nutrient_dataset.csv`, `tinyml/ta.py`, `firmware/{climate,nutrient}_model.h` | Labeled training datasets, training log (`tinyml/traininglog.txt`), and zero-heap C++ decision trees (`+560 B` combined Flash delta) |
| **Embedded Footprint & Parity** | `data/embedded/3buildflashsram.md`, `data/embedded/parity_and_iteration_latency.csv`, `firmware/parity_test_vectors.h` | Three-build Flash/SRAM ablation table (Table 5), 100% Python-to-ESP32 bit-exact parity check, and microsecond inference latency |
| **Docker Backend & IoT Stack** | `docker-compose.yml`, `docker/`, `nodered/flows_backup/flows.json`, `laravel/` | Containerized Eclipse Mosquitto 2.0, Node-RED 4.0 stateless micro-batcher, MySQL 8.0, PHP 8.3-FPM Laravel 11, and Nginx 1.27 |
| **Cultivation Trial & Audits (Sec. 3.1)** | `data/cultivation/section31_report.md`, `data/cultivation/*.csv`, `scripts/extract_section31.py` | 267,840-row longitudinal NFT trial summaries, burst trimmed-mean noise-reduction audit, and DS18B20 fault-isolation logs |
| **Locust Stress Suite (Sec. 3.3)** | `locust/locustfile_{http,mqtt}.py`, `locust/run_benchmarks.sh`, `locust/results/benchmark_results.md` | Direct HTTP vs. MQTT + Node-RED micro-batching benchmarks across 10, 250, and 500 concurrent nodes (8 validated run sets) |
| **RBAC Verification Suite (Sec. 3.4)** | `laravel/tests/Feature/RbacAuthorizationTest.php`, `laravel/app/Policies/`, `data/embedded/rbac_verification.md` | Automated policy enforcement tests across Unverified Guest, Administrator, Agronomist, and Operator roles |
| **Figure 4 (Pakcoy Morphology)** | `figures/figure4_pakcoy_leaves_300dpi.{png,pdf}`, `figures/inputs/plant{1,2,3}.jpg`, `scripts/build_figure4.py` | Three-panel 300-DPI Pakcoy leaf rosette morphology composite |
| **Figure 5 (Cultivation Telemetry)** | `data/cultivation/figure5_full_cycle_300dpi.png`, `data/cultivation/figure5_window_300dpi.png`, `scripts/extract_section31.py` | Full-cycle environmental envelope stability and zoomed dosing/actuation window plots |
| **Figure 6 (Confusion Matrices)** | `figures/figure6_confusion_matrices{_300dpi.png,.pdf}`, `tinyml/{climatetree,nutrienttree}_cm.png`, `scripts/build_figure6.py` | Side-by-side confusion matrices for `ClimateTree` and `NutrientTree` |
| **Figure 7 (Stress Benchmark)** | `locust/results/figure7_stress_benchmark{_300dpi.png,.pdf}`, `locust/plot_figure7.py` | Multi-panel throughput, p50/p95/p99 latency, packet loss, and container CPU comparison up to 500 virtual nodes |
| **Figure 8 (RBAC Dashboards)** | `figures/figure8_rbac_dashboards{_300dpi.png,.pdf}`, `figures/inputs/Screenshot*.png`, `scripts/build_figure8.py` | Three-tier Laravel 11 RBAC operational interfaces (Administrator, Agronomist, and Operator Kanban) |

---

## Quickstart Guide

### 1. Backend & IoT Docker Stack

1. Copy the environment templates and set strong database credentials:
   ```bash
   cp .env.example .env
   cp laravel/.env.example laravel/.env
   ```
   Ensure `DB_PASSWORD` in `laravel/.env` matches `DB_PASSWORD` in root `.env`.

2. Build and start the core services (`mosquitto`, `nodered`, `mysql`, `laravel_app`, `nginx`):
   ```bash
   docker compose up -d --build
   docker compose ps
   ```

3. Install PHP dependencies, generate the Laravel `APP_KEY`, and run migrations + seeders:
   ```bash
   docker compose exec laravel_app composer install --no-interaction --prefer-dist
   docker compose exec laravel_app php artisan key:generate
   docker compose exec laravel_app php artisan migrate --seed
   ```

4. Import the Node-RED micro-batching and downlink flows:
   ```bash
   docker compose cp ./nodered/flows_backup/flows.json nodered:/data/flows.json
   docker compose restart nodered
   ```
   - **Laravel Web UI & REST API:** `http://localhost:8080`
   - **Node-RED Flow Editor:** `http://localhost:1880`
   - **MQTT 5.0 Broker:** `localhost:1883`

5. Run the automated RBAC feature test suite:
   ```bash
   docker compose exec laravel_app php artisan test --filter=RbacAuthorizationTest
   ```

### 2. ESP32 Edge-AI Firmware (PlatformIO)

1. Create `firmware/include/secrets.h` from the sanitized template and set your Wi-Fi SSID, password, and host broker IP:
   ```bash
   cp firmware/include/secrets.example.h firmware/include/secrets.h
   ```
2. Build and flash using PlatformIO CLI (or the VS Code PlatformIO extension opened on `./firmware`):
   ```bash
   cd firmware
   pio run
   pio run --target upload --target monitor
   ```

### 3. TinyML Retraining & Figure Reproduction

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r tinyml/requirements.txt pillow

# Retrain Decision Trees and regenerate C++ model headers
(cd tinyml && python3 ta.py)

# Rebuild publication Figures 4, 6, 7, and 8
python3 scripts/build_figure4.py figures/inputs/plant1.jpg figures/inputs/plant2.jpg figures/inputs/plant3.jpg --out-dir figures
python3 scripts/build_figure6.py tinyml/climatetree_cm.png tinyml/nutrienttree_cm.png --out-dir figures
python3 locust/plot_figure7.py
python3 scripts/build_figure8.py \
  "figures/inputs/Screenshot 2026-11-29 at 14-46-57 Administrator Control Center — Hydro-Edge-AI.png" \
  "figures/inputs/Screenshot 2026-11-29 at 14-46-46 Agronomist Console — Hydro-Edge-AI.png" \
  "figures/inputs/Screenshot 2026-11-29 at 14-47-47 Operator Logistics Kanban — Hydro-Edge-AI.png" \
  --out-dir figures
```

### 4. Locust Scalability Stress Benchmarks

Run the interactive Locust UI on `http://localhost:8089` or execute the automated multi-tier suite:
```bash
# Interactive Direct HTTP or MQTT QoS 0 benchmark
docker compose --profile benchmark up --build locust

# Automated multi-tier benchmark harness
./locust/run_benchmarks.sh
```

---

## Dual Licensing

- **Source Code, Firmware, Scripts & Hardware Schematics (`MIT`):** All software source code, firmware, Docker/infrastructure configurations, benchmark harnesses, and KiCad schematic files in this repository are licensed under the [MIT License](./LICENSE) (`Copyright (c) 2026 Joe Alvaro Pai`).
- **Datasets, Empirical Logs & Figures (`CC-BY-4.0`):** All labeled TinyML datasets (`tinyml/*.csv`), cultivation trial telemetry and embedded benchmark logs (`data/**`, `locust/results/*.csv`), and empirical photographs/figures (`figures/**`) are licensed under the [Creative Commons Attribution 4.0 International License (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
