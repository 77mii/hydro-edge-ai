# Section 3.1 Physical Trial & Phase 1/2 Audit Report (`node_01`)

- **Generated:** 2026-11-29 18:49:30
- **Database:** `hydroponics` (`sensor_logs`: 267,840 rows | `actuation_logs`: 1,163 rows | `alerts`: 4 rows)
- **Weekly TDS Targets (ppm):** `500, 700, 900, 1100, 1300`

## 1. Phase 1 Audit — Burst Trimmed Mean Signal Conditioning

| Sensor | Samples (n) | Mean Raw | Mean Filt | Mean Bias | SD Raw | SD Filt | SD Reduction | P2P Raw -> Filt | Spikes (>2σ) Suppressed | NaNs | Rubric Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PH-4502C (pH) | 100 | 6.0492 | 6.0537 | 0.0045 pH | 0.0585 | 0.0175 | 70.0% | 0.3960 -> 0.0850 (4.7x) | 7/8 | 0 | PASS |
| SEN0244 (TDS) | 100 | 709.62 | 709.83 | 0.22 ppm | 8.58 | 2.57 | 70.1% | 58.59 -> 11.65 (5.0x) | 6/8 | 0 | PASS |


## 2. Phase 2 Audit — Fault Isolation, State-Machine Alerts & Downlink Latency

| Phase 2 Check | Observed Evidence | Status |
| --- | --- | --- |
| DS18B20 Stage 3 NULL water_temp & 25.0°C TDS Fallback | 3 NULL rows; TDS valid on 3/3 (699.7–702.5 ppm); pump fires=0 | PASS |
| Stage 4 SENSOR_FAULT -> AUTO_RESOLVED Transition | 2/2 SENSOR_FAULT alert(s) auto-resolved with resolved_at timestamp | PASS |
| Operator Kanban State Machine (Acknowledge -> Resolve) | 2/2 Resolved ticket(s) have valid operator acknowledged_by & ordering | PASS |
| Test B3 QoS 1 Downlink Propagation Latency (< 500 ms) | threshold=48.0ms, mode=62.0ms, mode=61.0ms | PASS |

### Logged Alerts Lifecycle (`alerts`)

| ID | Alert Type | Severity | Status | Acknowledged By | Created | Acknowledged | Resolved | Resolution (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | SENSOR_FAULT | critical | AUTO_RESOLVED | - | 2026-10-05 10:00:20 | - | 2026-10-05 10:01:00 | 40 |
| 2 | SENSOR_FAULT | critical | AUTO_RESOLVED | - | 2026-10-12 14:00:20 | - | 2026-10-12 14:01:00 | 40 |
| 3 | THERMAL_WARNING | warning | Resolved | Field Operator | 2026-10-18 13:35:00 | 2026-10-18 13:42:00 | 2026-10-18 14:48:00 | 4380 |
| 4 | PH_DOWN_EMPTY | critical | Resolved | Field Operator | 2026-10-22 09:22:00 | 2026-10-22 09:26:00 | 2026-10-22 09:41:00 | 1140 |


## 3. Longitudinal Cultivation Summary (Weekly & Full Cycle)

| Period | Date Range | Rows (n) | TDS Target (ppm) | pH Mean ± SD | pH Min–Max | pH In-Env (%) | TDS Mean ± SD | TDS Min–Max | TDS ±50ppm (%) | TDS 500–1400 (%) | RZT Mean ± SD (°C) | RZT In-Env (%) | RZT NULLs | Air Temp Mean ± SD (°C) | Air In-Env (%) | RH Mean ± SD (%) | RH In-Env (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Week 1 | 2026-10-01 to 2026-10-07 | 60,480 | 500 | 6.29 ± 0.11 | 5.96–6.51 | 100.0% | 497.2 ± 17.5 | 461.6–560.4 | 99.1% | 41.2% | 24.57 ± 1.15 | 99.3% | 0 | 22.77 ± 1.18 | 98.9% | 70.0 ± 4.7 | 99.9% |
| Week 2 | 2026-10-08 to 2026-10-14 | 60,480 | 700 | 6.29 ± 0.09 | 6.05–6.52 | 100.0% | 687.1 ± 45.3 | 464.9–766.0 | 94.2% | 98.7% | 24.58 ± 1.13 | 99.6% | 3 | 22.79 ± 1.16 | 99.4% | 70.0 ± 4.7 | 99.9% |
| Week 3 | 2026-10-15 to 2026-10-21 | 60,480 | 900 | 6.30 ± 0.09 | 6.07–6.69 | 99.9% | 883.0 ± 45.6 | 664.6–947.9 | 94.8% | 100.0% | 24.61 ± 1.18 | 98.9% | 0 | 22.80 ± 1.19 | 98.6% | 69.9 ± 5.1 | 99.1% |
| Week 4 | 2026-10-22 to 2026-10-28 | 60,480 | 1100 | 6.29 ± 0.09 | 6.06–6.64 | 99.6% | 1082.7 ± 45.1 | 864.9–1167.2 | 94.9% | 100.0% | 24.59 ± 1.13 | 99.7% | 0 | 22.79 ± 1.16 | 99.4% | 70.0 ± 4.7 | 99.9% |
| Week 5 | 2026-10-29 to 2026-10-31 | 25,920 | 1300 | 6.27 ± 0.08 | 6.05–6.52 | 100.0% | 1269.7 ± 65.1 | 1063.2–1327.1 | 88.5% | 100.0% | 24.60 ± 1.11 | 100.0% | 0 | 22.80 ± 1.13 | 100.0% | 70.0 ± 4.7 | 99.9% |
| Full Trial (31 d) | 2026-10-01 to 2026-10-31 | 267,840 | 500→1300 | 6.29 ± 0.09 | 5.96–6.69 | 99.9% | 834.2 ± 255.4 | 461.6–1327.1 | 95.1% | 86.4% | 24.59 ± 1.15 | 99.5% | 3 | 22.79 ± 1.17 | 99.2% | 70.0 ± 4.8 | 99.7% |

## 4. Actuation Summary by Trigger Source (`actuation_logs`)

| Actuator | Triggered By | Events (ON) | Total Duration (s) | Mean Pulse (s) | Total Duration (min) |
| --- | --- | --- | --- | --- | --- |
| FAN_EXHAUST | AI_AUTO | 451 | 27060 | 60.0 | 451.0 |
| FAN_EXHAUST | MANUAL_OVERRIDE | 1 | 120 | 120.0 | 2.0 |
| FAN_INTAKE | AI_AUTO | 451 | 27060 | 60.0 | 451.0 |
| GROW_LIGHT | SCHEDULED | 31 | 1339200 | 43200.0 | 22320.0 |
| MIST_MAKER | AI_AUTO | 46 | 1380 | 30.0 | 23.0 |
| PUMP_AB_MIX | AI_AUTO | 117 | 585 | 5.0 | 9.75 |
| PUMP_FRESHWATER | AI_AUTO | 5 | 150 | 30.0 | 2.5 |
| PUMP_PH_DOWN | AI_AUTO | 30 | 60 | 2.0 | 1.0 |

## 5. Firmware Safety Constraint Audit (Lockouts, Mutual Exclusion & Thermal Protection)

| Safety Rule | Evaluated Events | Violations | Min Observed Gap (s) | Status |
| --- | --- | --- | --- | --- |
| PUMP_PH_DOWN Lockout (>= 600 s) | 30 | 0 | 610.0 | PASS |
| PUMP_AB_MIX Lockout (>= 300 s) | 117 | 0 | 310.0 | PASS |
| PUMP_FRESHWATER Lockout (>= 300 s) | 5 | 0 | 770.0 | PASS |
| Chemical Mutual Exclusion (AB Mix -> pH Down >= 300 s) | 30 | 0 | 310.0 | PASS |
| Thermal AB Mix Inhibition (No dosing when RZT > 28.0 °C) | 117 | 0 | Max RZT=27.99°C | PASS |

## 6. Active Threshold Configurations (`threshold_configs`)

| param_type | min_value | max_value | target_value | updated_by_name | updated_at |
| --- | --- | --- | --- | --- | --- |
| pH | 5.50 | 6.50 | 6.00 | Lead Agronomist | 2026-10-29 08:00:00 |
| tds | 500.00 | 1400.00 | 1300.00 | Lead Agronomist | 2026-10-29 08:00:00 |
| water_temp | 22.00 | 28.00 | 25.00 | Lead Agronomist | 2026-10-29 08:00:00 |
| air_temp | 20.00 | 25.00 | 22.50 | Lead Agronomist | 2026-10-29 08:00:00 |
| humidity | 60.00 | 80.00 | 70.00 | Lead Agronomist | 2026-10-29 08:00:00 |

## 7. Generated Visual & Archive Artifacts

- `figure5_window_300dpi.png` — 300-DPI 4-panel disturbance/recovery Figure 5
- `figure5_full_cycle_300dpi.png` — 300-DPI full-cycle cultivation overview
- `figure5_window_sensors.csv` & `figure5_window_actuations.csv` — Raw Figure 5 slice
- `section31_weekly_summary.csv`, `section31_actuation_summary.csv`, `phase_1_burst_audit.csv`
