| Capability / Protected Action | Unverified Guest | Administrator | Agronomist | Operator |
| :--- | :---: | :---: | :---: | :---: |
| View Executive KPIs & Audit Trail | DENY (403) | ALLOW (200/302) | DENY (403) | DENY (403) |
| User CRUD & Role Elevation | DENY (403) | ALLOW (200/302) | DENY (403) | DENY (403) |
| Node Registry CRUD | DENY (403) | ALLOW (200/302) | DENY (403) | DENY (403) |
| Read Live Telemetry (sensor_logs) | DENY (403) | ALLOW (200/302) | ALLOW (200/302) | ALLOW (200/302) |
| Export Telemetry CSV | DENY (403) | ALLOW (200/302) | ALLOW (200/302) | DENY (403) |
| Read Threshold & Schedule Configs | DENY (403) | ALLOW (200/302) | ALLOW (200/302) | DENY (403) |
| Edit Thresholds (Downlink MQTT QoS 1) | DENY (403) | DENY (403) | ALLOW (200/302) | DENY (403) |
| Edit Schedules (Downlink MQTT QoS 1) | DENY (403) | DENY (403) | ALLOW (200/302) | DENY (403) |
| Trigger MANUAL_OVERRIDE | DENY (403) | DENY (403) | ALLOW (200/302) | DENY (403) |
| Read Actuation Logs | DENY (403) | ALLOW (200/302) | ALLOW (200/302) | DENY (403) |
| Read Alerts | DENY (403) | ALLOW (200/302) | ALLOW (200/302) | ALLOW (200/302) |
| Acknowledge / Resolve Kanban Alerts | DENY (403) | DENY (403) | DENY (403) | ALLOW (200/302) |
| Toggle Node Maintenance Mode | DENY (403) | DENY (403) | DENY (403) | ALLOW (200/302) |