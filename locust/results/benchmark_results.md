# Stress-Test Benchmark Results (Section 3.3)

- **Generated:** 2026-11-29 11:55:46
- **Host Environment:** Asus Strix G16 G614JZR (Intel Core i9-14900HX, 32 GB DDR5-5600, Windows 11, Docker Desktop over WSL 2)
- **Pipelines Compared:** Direct HTTP Baseline (`POST /api/v1/ingest/direct`) vs. MQTT QoS 0 + Stateless Node-RED Micro-Batching (`1 s` or `20` messages -> `POST /api/v1/ingest/batch`)
- **Runs Aggregated:** 8 benchmark run(s); 8 Docker resource log(s)

## 1. Equations (1)–(4) Quantitative Performance Summary

| run_tag | pipeline | m_tx | m_rx_sensor | m_rx_actuation | delta_t_total_s | l_mean_ms | l_p50_ms | l_p95_ms | l_p99_ms | l_max_ms | packet_loss_pct | throughput_msg_s | nodered_delay_mean_ms | nodered_delay_p95_ms | nodered_delay_p99_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline_http_20261129_100031 | http_direct | 1805 | 1805 | 1805 | 180.00 | 5.48 | 5.00 | 7.00 | 8.00 | 33.00 | 0.00 | 10.03 | - | - | - |
| baseline_mqtt_20261129_100031 | mqtt_nodered_batch | 1805 | 1805 | 1805 | 180.00 | 710.03 | 1007.00 | 1011.00 | 1119.00 | 1121.00 | 0.00 | 10.03 | 702.21 | 1002.00 | 1107.96 |
| stress250_http_20261129_100649 | http_direct | 74125 | 74125 | 74125 | 300.04 | 73.00 | 65.00 | 157.00 | 251.00 | 362.00 | 0.00 | 247.05 | - | - | - |
| stress250_mqtt_20261129_100649 | mqtt_nodered_batch | 74125 | 74125 | 74125 | 300.02 | 51.91 | 12.00 | 24.00 | 991.00 | 1106.00 | 0.00 | 247.07 | 40.44 | 6.00 | 979.00 |
| stress500_http_20261129_101707 | http_direct | 145897 | 136249 | 136249 | 301.05 | 82.77 | 62.00 | 220.00 | 656.00 | 1156.00 | 6.61 | 452.59 | - | - | - |
| stress500_http_20261129_103444 | http_direct | 146250 | 139824 | 139824 | 301.23 | 56.96 | 46.00 | 140.00 | 240.00 | 647.00 | 4.39 | 464.18 | - | - | - |
| stress500_mqtt_20261129_113910 | mqtt_nodered_batch | 146250 | 146250 | 146250 | 301.01 | 34.40 | 14.00 | 25.00 | 988.00 | 1142.00 | 0.00 | 485.86 | 23.40 | 9.00 | 977.00 |
| stress500_mqtt_20261129_114828 | mqtt_nodered_batch | 146250 | 146250 | 146250 | 301.16 | 32.98 | 11.00 | 148.00 | 845.00 | 1145.00 | 0.00 | 485.63 | 23.59 | 15.00 | 837.00 |

## 2. Container Resource Utilization Summary (Peak & Mean)

| Run Tag | Container | Samples | Mean CPU (%) | Peak CPU (%) | Mean RAM (MiB) | Peak RAM (MiB) |
| --- | --- | --- | --- | --- | --- | --- |
| baseline_http_20261129_100031 | hydro_laravel_app | 46 | 5.00 | 7.53 | 69.24 | 76.84 |
| baseline_http_20261129_100031 | hydro_mosquitto | 46 | 0.25 | 1.87 | 21.12 | 22.36 |
| baseline_http_20261129_100031 | hydro_mysql | 46 | 3.05 | 5.85 | 421.62 | 423.10 |
| baseline_http_20261129_100031 | hydro_nginx | 46 | 0.45 | 1.99 | 29.70 | 30.88 |
| baseline_http_20261129_100031 | hydro_nodered | 46 | 0.75 | 12.57 | 60.66 | 62.56 |
| baseline_mqtt_20261129_100031 | hydro_laravel_app | 46 | 0.66 | 2.61 | 71.53 | 72.96 |
| baseline_mqtt_20261129_100031 | hydro_mosquitto | 46 | 0.18 | 1.89 | 21.49 | 22.65 |
| baseline_mqtt_20261129_100031 | hydro_mysql | 46 | 1.43 | 4.09 | 423.08 | 426.50 |
| baseline_mqtt_20261129_100031 | hydro_nginx | 46 | 0.10 | 1.75 | 27.68 | 31.48 |
| baseline_mqtt_20261129_100031 | hydro_nodered | 46 | 0.89 | 12.07 | 60.02 | 62.17 |
| stress250_http_20261129_100649 | hydro_laravel_app | 75 | 136.54 | 203.21 | 96.30 | 147.40 |
| stress250_http_20261129_100649 | hydro_mosquitto | 75 | 0.26 | 2.53 | 20.87 | 27.33 |
| stress250_http_20261129_100649 | hydro_mysql | 75 | 44.36 | 68.31 | 499.17 | 527.90 |
| stress250_http_20261129_100649 | hydro_nginx | 75 | 5.40 | 7.27 | 31.64 | 35.35 |
| stress250_http_20261129_100649 | hydro_nodered | 75 | 1.43 | 14.50 | 60.21 | 63.15 |
| stress250_mqtt_20261129_100649 | hydro_laravel_app | 75 | 5.89 | 9.36 | 83.97 | 118.30 |
| stress250_mqtt_20261129_100649 | hydro_mosquitto | 75 | 0.66 | 2.56 | 22.66 | 28.50 |
| stress250_mqtt_20261129_100649 | hydro_mysql | 75 | 4.31 | 7.82 | 555.01 | 579.30 |
| stress250_mqtt_20261129_100649 | hydro_nginx | 75 | 0.47 | 2.05 | 29.62 | 30.87 |
| stress250_mqtt_20261129_100649 | hydro_nodered | 75 | 4.22 | 17.37 | 90.98 | 96.68 |
| stress500_http_20261129_101707 | hydro_laravel_app | 75 | 316.44 | 493.05 | 108.03 | 165.80 |
| stress500_http_20261129_101707 | hydro_mosquitto | 75 | 0.26 | 2.42 | 20.87 | 27.88 |
| stress500_http_20261129_101707 | hydro_mysql | 75 | 83.98 | 133.70 | 625.55 | 662.00 |
| stress500_http_20261129_101707 | hydro_nginx | 75 | 11.75 | 16.90 | 33.42 | 39.02 |
| stress500_http_20261129_101707 | hydro_nodered | 75 | 1.42 | 17.39 | 94.12 | 98.82 |
| stress500_http_20261129_103444 | hydro_laravel_app | 75 | 334.67 | 453.47 | 121.52 | 164.70 |
| stress500_http_20261129_103444 | hydro_mosquitto | 75 | 0.23 | 3.62 | 19.48 | 21.05 |
| stress500_http_20261129_103444 | hydro_mysql | 75 | 92.43 | 135.39 | 753.12 | 793.20 |
| stress500_http_20261129_103444 | hydro_nginx | 75 | 12.01 | 17.39 | 32.18 | 37.65 |
| stress500_http_20261129_103444 | hydro_nodered | 75 | 1.06 | 21.49 | 93.26 | 95.25 |
| stress500_mqtt_20261129_113910 | hydro_laravel_app | 75 | 12.33 | 21.85 | 87.49 | 107.20 |
| stress500_mqtt_20261129_113910 | hydro_locust | 74 | 7.86 | 32.10 | 116.68 | 119.70 |
| stress500_mqtt_20261129_113910 | hydro_mosquitto | 75 | 0.93 | 4.13 | 7.40 | 11.06 |
| stress500_mqtt_20261129_113910 | hydro_mysql | 75 | 8.81 | 11.76 | 901.63 | 952.00 |
| stress500_mqtt_20261129_113910 | hydro_nginx | 75 | 0.81 | 2.41 | 30.69 | 31.99 |
| stress500_mqtt_20261129_113910 | hydro_nodered | 75 | 5.52 | 17.09 | 94.54 | 99.71 |
| stress500_mqtt_20261129_114828 | hydro_laravel_app | 75 | 11.41 | 14.20 | 86.04 | 90.07 |
| stress500_mqtt_20261129_114828 | hydro_locust | 74 | 7.17 | 19.80 | 117.40 | 129.70 |
| stress500_mqtt_20261129_114828 | hydro_mosquitto | 75 | 0.86 | 2.64 | 8.54 | 9.59 |
| stress500_mqtt_20261129_114828 | hydro_mysql | 75 | 8.24 | 11.44 | 983.00 | 1007.00 |
| stress500_mqtt_20261129_114828 | hydro_nginx | 75 | 0.83 | 2.29 | 31.29 | 35.74 |
| stress500_mqtt_20261129_114828 | hydro_nodered | 75 | 5.54 | 20.05 | 93.46 | 116.00 |
