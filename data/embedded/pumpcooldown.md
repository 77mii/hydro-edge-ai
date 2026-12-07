For a **15 L NFT reservoir** using **19–100 mL/min** (`0.32–1.67 mL/s`) peristaltic pumps, lock in short micro-dosing pulses of **`2 s` for pH Down**, **`5 s` for AB Mix**, and **`30 s` for Freshwater**, paired with a **`600 s` (10 min) post-dosing lockout for pH Down** and **`300 s` (5 min) for AB Mix and Freshwater**.

Your earlier drafts did not formally lock these constants—and the values shown in the Agronomist wireframe (`15 s` pH Down, `12 s` AB Mix, `35 s` Freshwater) should be treated strictly as UI placeholders, because a 15-second pH Down pulse at 60–100 mL/min injects `15–25 mL` of acid into 15 L and will crash the solution pH.

## Recommended Dosing & Lockout Constants (15 L Reservoir)

| Actuator Channel | Pulse Duration | Volume Delivered (`19 / 60 / 100 mL/min`) | Expected Shift in 15 L | Mixing Lockout | Engineering Rationale |
| --- | --- | --- | --- | --- | --- |
| **pH Down (`PUMP_PH_DOWN`)** | **`2 s`** | `0.6 / 2.0 / 3.3 mL` | `-0.15` to `-0.45 pH` | **`600 s`** (10 min) | Low-buffering RO water drops pH sharply per mL of phosphoric acid; a 10-minute lockout allows full NFT channel circulation and glass-electrode equilibration. |
| **AB Mix (`PUMP_AB_MIX`)** | **`5 s`** | `1.6 / 5.0 / 8.3 mL` | `+20` to `+100 ppm` | **`300 s`** (5 min) | Keeps each increment well above SEN0244 noise without overshooting Pakcoy targets; 5 minutes provides 3–5 full reservoir turnovers via the NFT circulation pump. |
| **Freshwater (`PUMP_FRESHWATER`)** | **`30 s`** | `9.5 / 30 / 50 mL` | `-1` to `-5 ppm` (at 1,000 ppm) | **`300 s`** (5 min) | Caps continuous runtime to limit peristaltic motor heat while stepping dilution gradually across cycles. |


## Non-Blocking Firmware & Alert Lockout Rules

* **Mutual exclusion (no simultaneous chemical dosing):** Never trigger `PUMP_AB_MIX` and `PUMP_PH_DOWN` on the same 0.1 Hz tick. Because AB Mix nutrient salts are naturally mildly acidic, dose AB Mix first and enforce the `300 s` mixing lockout before allowing `PUMP_PH_DOWN` to evaluate the resulting pH.
* **Non-blocking execution on Core 1:** Track lockout expiry with `esp_timer_get_time()` or `millis()` inside the `Nutrient_AI` FreeRTOS task so sensor polling, `Climate_AI` (Core 0), and 0.1 Hz MQTT telemetry continue uninterrupted during the 5–10 minute cooldown.
* **Empty-reservoir alert correlation in Laravel:** With fixed pulses and lockouts, Laravel can reliably flag logistical faults (`PH_DOWN_EMPTY`, `AB_MIX_EMPTY`, `FRESHWATER_EMPTY`) whenever **3 consecutive `AI_AUTO` pulses** for the same pump produce negligible sensor movement (`|ΔpH| < 0.05` or `|ΔTDS| < 15 ppm`).