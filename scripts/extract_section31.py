#!/usr/bin/env python3
"""
Reusable Section 3.1 & Phase A/B Extraction, Audit, and 300-DPI Figure 5 Plotting Script.
Works verbatim on both the October 2026 sandbox and the real 28-35 day Pakcoy trial.

Capabilities:
  1. Connects to MySQL (via pymysql, mysql-connector-python, OR zero-dependency
     `--via-docker` streaming through `docker compose exec -T mysql mysql`).
  2. Extracts all Section 3.1 tables:
       - Weekly & Full-Cycle Sensor Summary (Mean +/- SD, Min, Max, % Time in Envelope)
       - Actuation Summary grouped by actuator_type & triggered_by
       - Firmware Lockout, Chemical Mutual Exclusion & Thermal Inhibition Audit
  3. Audits Phase A (Burst Trimmed Mean CSV) against publication pass/fail rubric.
  4. Audits Phase B (MySQL alerts state machine, DS18B20 NULL water_temp + 25.0C TDS
     fallback verification, and optional ESP32/Laravel bench log downlink latencies).
  5. Exports clean 300-DPI Figure 5 PNGs (focused 48-72h disturbance/recovery window
     AND full-cycle cultivation overview) plus reproducible window CSVs.
  6. Compiles all tables and pass/fail audits into a single `section31_report.md`.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Locked Agronomic & Firmware Safety Constants (Section 2.2 & pumpcooldown.md)
# ---------------------------------------------------------------------------
ENVELOPE = {
    "pH": (5.5, 6.5),
    "tds_overall": (500.0, 1400.0),
    "water_temp": (22.0, 28.0),
    "air_temp": (20.0, 25.0),
    "humidity": (60.0, 80.0),
}

LOCKOUT_SECONDS = {
    "PUMP_PH_DOWN": 600,
    "PUMP_AB_MIX": 300,
    "PUMP_FRESHWATER": 300,
}
AB_TO_PH_EXCLUSION_SECONDS = 300
THERMAL_INHIBIT_WATER_TEMP_C = 28.0


# ---------------------------------------------------------------------------
# Environment & Database Helpers
# ---------------------------------------------------------------------------
def parse_dotenv(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def resolve_db_config(args: argparse.Namespace) -> dict[str, Any]:
    dotenv = {}
    for candidate in [Path("laravel/.env"), Path(".env")]:
        if candidate.exists():
            dotenv.update(parse_dotenv(candidate))
            break

    # When running on WSL host outside Docker, container hostname 'mysql' maps to 127.0.0.1
    env_host = dotenv.get("DB_HOST", "127.0.0.1")
    if env_host in ("mysql", "hydro_mysql"):
        env_host = "127.0.0.1"

    return {
        "host": args.host or env_host,
        "port": int(args.port or dotenv.get("DB_PORT", 3306)),
        "user": args.user or dotenv.get("DB_USERNAME", "hydro_user"),
        "password": args.password if args.password is not None else dotenv.get("DB_PASSWORD", "change_me_db_password"),
        "database": args.database or dotenv.get("DB_DATABASE", "hydroponics"),
        "docker_service": args.docker_service,
    }


def query_sql(sql: str, db_cfg: dict[str, Any], via_docker: bool = False) -> pd.DataFrame:
    """Execute SQL and return a DataFrame using pymysql, mysql-connector, or docker exec."""
    if not via_docker:
        try:
            import pymysql  # type: ignore

            conn = pymysql.connect(
                host=db_cfg["host"],
                port=db_cfg["port"],
                user=db_cfg["user"],
                password=db_cfg["password"],
                database=db_cfg["database"],
                charset="utf8mb4",
            )
            try:
                with conn.cursor() as cur:
                    cur.execute(sql)
                    rows = cur.fetchall()
                    cols = [desc[0] for desc in cur.description] if cur.description else []
                return pd.DataFrame(rows, columns=cols)
            finally:
                conn.close()
        except ImportError:
            pass

        try:
            import mysql.connector  # type: ignore

            conn = mysql.connector.connect(
                host=db_cfg["host"],
                port=db_cfg["port"],
                user=db_cfg["user"],
                password=db_cfg["password"],
                database=db_cfg["database"],
            )
            try:
                cur = conn.cursor()
                cur.execute(sql)
                rows = cur.fetchall()
                cols = [desc[0] for desc in cur.description] if cur.description else []
                return pd.DataFrame(rows, columns=cols)
            finally:
                conn.close()
        except ImportError:
            print(
                "[INFO] Neither 'pymysql' nor 'mysql-connector-python' installed; "
                "falling back to 'docker compose exec -T mysql'.",
                file=sys.stderr,
            )

    cmd = [
        "docker",
        "compose",
        "exec",
        "-T",
        db_cfg["docker_service"],
        "mysql",
        "--batch",
        f"-u{db_cfg['user']}",
        f"-p{db_cfg['password']}",
        db_cfg["database"],
        "-e",
        sql,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"MySQL docker exec failed:\n{res.stderr.strip()}")
    if not res.stdout.strip():
        return pd.DataFrame()
    return pd.read_csv(
        io.StringIO(res.stdout),
        sep="\t",
        na_values=["NULL", "\\N", ""],
        keep_default_na=True,
    )


def load_database_tables(
    db_cfg: dict[str, Any],
    node_code: str,
    start: str | None,
    end: str | None,
    via_docker: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fetch sensor_logs, actuation_logs, alerts, and threshold_configs for node_code."""
    safe_node = node_code.replace("'", "''")
    date_filter_s = ""
    date_filter_a = ""
    date_filter_al = ""
    if start:
        safe_s = start.replace("'", "''")
        date_filter_s += f" AND s.recorded_at >= '{safe_s}'"
        date_filter_a += f" AND a.recorded_at >= '{safe_s}'"
        date_filter_al += f" AND al.created_at >= '{safe_s}'"
    if end:
        safe_e = end.replace("'", "''")
        date_filter_s += f" AND s.recorded_at <= '{safe_e}'"
        date_filter_a += f" AND a.recorded_at <= '{safe_e}'"
        date_filter_al += f" AND al.created_at <= '{safe_e}'"

    q_sensors = f"""
        SELECT s.id, s.pH, s.tds, s.water_temp, s.air_temp, s.humidity,
               s.recorded_at, s.tx_ts_ms, s.rx_ts_ms, s.nodered_delay_ms
        FROM sensor_logs s
        JOIN nodes n ON s.node_id = n.id
        WHERE n.node_code = '{safe_node}'
          AND (s.run_tag IS NULL OR s.run_tag = '')
          {date_filter_s}
        ORDER BY s.recorded_at ASC, s.id ASC;
    """
    q_actuations = f"""
        SELECT a.id, a.actuator_type, a.action_state, a.duration,
               a.triggered_by, a.recorded_at
        FROM actuation_logs a
        JOIN nodes n ON a.node_id = n.id
        WHERE n.node_code = '{safe_node}'
          AND (a.run_tag IS NULL OR a.run_tag = '')
          {date_filter_a}
        ORDER BY a.recorded_at ASC, a.id ASC;
    """
    q_alerts = f"""
        SELECT al.id, al.alert_type, al.severity, al.status, al.message,
               al.action_required, u.name AS acknowledged_by_name,
               al.created_at, al.acknowledged_at, al.resolved_at
        FROM alerts al
        JOIN nodes n ON al.node_id = n.id
        LEFT JOIN users u ON al.acknowledged_by = u.id
        WHERE n.node_code = '{safe_node}'
          {date_filter_al}
        ORDER BY al.created_at ASC, al.id ASC;
    """
    q_thresholds = f"""
        SELECT t.param_type, t.min_value, t.max_value, t.target_value,
               u.name AS updated_by_name, t.updated_at
        FROM threshold_configs t
        JOIN nodes n ON t.node_id = n.id
        LEFT JOIN users u ON t.updated_by = u.id
        WHERE n.node_code = '{safe_node}'
        ORDER BY t.param_type ASC;
    """

    df_s = query_sql(q_sensors, db_cfg, via_docker=via_docker)
    df_a = query_sql(q_actuations, db_cfg, via_docker=via_docker)
    df_al = query_sql(q_alerts, db_cfg, via_docker=via_docker)
    df_th = query_sql(q_thresholds, db_cfg, via_docker=via_docker)

    if not df_s.empty:
        df_s["recorded_at"] = pd.to_datetime(df_s["recorded_at"])
        for col in ["pH", "tds", "water_temp", "air_temp", "humidity", "tx_ts_ms", "rx_ts_ms", "nodered_delay_ms"]:
            if col in df_s.columns:
                df_s[col] = pd.to_numeric(df_s[col], errors="coerce")

    if not df_a.empty:
        df_a["recorded_at"] = pd.to_datetime(df_a["recorded_at"])
        df_a["duration"] = pd.to_numeric(df_a["duration"], errors="coerce").fillna(0)

    if not df_al.empty:
        for col in ["created_at", "acknowledged_at", "resolved_at"]:
            if col in df_al.columns:
                df_al[col] = pd.to_datetime(df_al[col], errors="coerce")

    return df_s, df_a, df_al, df_th


# ---------------------------------------------------------------------------
# Markdown Table Formatting
# ---------------------------------------------------------------------------
def df_to_md(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No rows found._"
    headers = [str(c) for c in df.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for _, row in df.iterrows():
        cells = []
        for val in row:
            if pd.isna(val):
                cells.append("-")
            else:
                cells.append(str(val).replace("|", "\\|").replace("\n", " "))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Section 3.1 Weekly Summary & Actuation Tables
# ---------------------------------------------------------------------------
def compute_weekly_summary(
    df_s: pd.DataFrame,
    weekly_tds_targets: list[float],
    tds_band_halfwidth: float = 50.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute per-week and full-cycle summary statistics & % time within envelope."""
    if df_s.empty:
        return pd.DataFrame(), pd.DataFrame()

    df = df_s.copy()
    t0 = df["recorded_at"].min().normalize()
    df["week_num"] = ((df["recorded_at"] - t0).dt.days // 7) + 1

    def target_for_week(w: int) -> float:
        idx = min(max(int(w) - 1, 0), len(weekly_tds_targets) - 1)
        return float(weekly_tds_targets[idx])

    df["tds_target"] = df["week_num"].map(target_for_week)

    def summarize_slice(sub: pd.DataFrame, label: str, target_str: str) -> dict[str, Any]:
        ph = sub["pH"].dropna()
        tds = sub["tds"].dropna()
        wt = sub["water_temp"].dropna()
        at = sub["air_temp"].dropna()
        rh = sub["humidity"].dropna()

        ph_in = 100.0 * ph.between(*ENVELOPE["pH"]).mean() if len(ph) else np.nan
        # Dynamic weekly TDS target compliance (+/- band around weekly target)
        valid_tds = sub.dropna(subset=["tds"])
        tds_in_band = (
            100.0
            * (
                (valid_tds["tds"] >= valid_tds["tds_target"] - tds_band_halfwidth)
                & (valid_tds["tds"] <= valid_tds["tds_target"] + tds_band_halfwidth)
            ).mean()
            if len(valid_tds)
            else np.nan
        )
        tds_in_overall = 100.0 * tds.between(*ENVELOPE["tds_overall"]).mean() if len(tds) else np.nan
        wt_in = 100.0 * wt.between(*ENVELOPE["water_temp"]).mean() if len(wt) else np.nan
        at_in = 100.0 * at.between(*ENVELOPE["air_temp"]).mean() if len(at) else np.nan
        rh_in = 100.0 * rh.between(*ENVELOPE["humidity"]).mean() if len(rh) else np.nan

        def fmt_msd(s: pd.Series, dec: int = 2) -> str:
            if s.empty:
                return "-"
            return f"{s.mean():.{dec}f} ± {s.std(ddof=1):.{dec}f}"

        def fmt_rng(s: pd.Series, dec: int = 2) -> str:
            if s.empty:
                return "-"
            return f"{s.min():.{dec}f}–{s.max():.{dec}f}"

        return {
            "Period": label,
            "Date Range": f"{sub['recorded_at'].min():%Y-%m-%d} to {sub['recorded_at'].max():%Y-%m-%d}",
            "Rows (n)": f"{len(sub):,}",
            "TDS Target (ppm)": target_str,
            "pH Mean ± SD": fmt_msd(ph, 2),
            "pH Min–Max": fmt_rng(ph, 2),
            "pH In-Env (%)": f"{ph_in:.1f}%" if not np.isnan(ph_in) else "-",
            "TDS Mean ± SD": fmt_msd(tds, 1),
            "TDS Min–Max": fmt_rng(tds, 1),
            f"TDS ±{int(tds_band_halfwidth)}ppm (%)": f"{tds_in_band:.1f}%" if not np.isnan(tds_in_band) else "-",
            "TDS 500–1400 (%)": f"{tds_in_overall:.1f}%" if not np.isnan(tds_in_overall) else "-",
            "RZT Mean ± SD (°C)": fmt_msd(wt, 2),
            "RZT In-Env (%)": f"{wt_in:.1f}%" if not np.isnan(wt_in) else "-",
            "RZT NULLs": int(sub["water_temp"].isna().sum()),
            "Air Temp Mean ± SD (°C)": fmt_msd(at, 2),
            "Air In-Env (%)": f"{at_in:.1f}%" if not np.isnan(at_in) else "-",
            "RH Mean ± SD (%)": fmt_msd(rh, 1),
            "RH In-Env (%)": f"{rh_in:.1f}%" if not np.isnan(rh_in) else "-",
        }

    weekly_rows = []
    for w, grp in df.groupby("week_num", sort=True):
        weekly_rows.append(summarize_slice(grp, f"Week {int(w)}", f"{int(target_for_week(int(w)))}"))

    full_row = summarize_slice(
        df,
        f"Full Trial ({(df['recorded_at'].max() - df['recorded_at'].min()).days + 1} d)",
        f"{int(weekly_tds_targets[0])}→{int(target_for_week(int(df['week_num'].max())))}",
    )
    return pd.DataFrame(weekly_rows), pd.DataFrame([full_row])


def compute_actuation_summary(df_a: pd.DataFrame) -> pd.DataFrame:
    if df_a.empty:
        return pd.DataFrame()
    on_df = df_a[df_a["action_state"].astype(str).str.upper() == "ON"].copy()
    if on_df.empty:
        return pd.DataFrame()

    grp = (
        on_df.groupby(["actuator_type", "triggered_by"], as_index=False)
        .agg(
            event_count=("id", "count"),
            total_duration_s=("duration", "sum"),
            mean_duration_s=("duration", "mean"),
        )
        .sort_values(["actuator_type", "triggered_by"])
    )
    grp["total_duration_min"] = (grp["total_duration_s"] / 60.0).round(2)
    grp["mean_duration_s"] = grp["mean_duration_s"].round(1)
    grp["total_duration_s"] = grp["total_duration_s"].astype(int)
    return grp.rename(
        columns={
            "actuator_type": "Actuator",
            "triggered_by": "Triggered By",
            "event_count": "Events (ON)",
            "total_duration_s": "Total Duration (s)",
            "total_duration_min": "Total Duration (min)",
            "mean_duration_s": "Mean Pulse (s)",
        }
    )


def audit_firmware_safety_constraints(df_s: pd.DataFrame, df_a: pd.DataFrame) -> pd.DataFrame:
    """Audit peristaltic pump lockouts, chemical mutual exclusion, and thermal AB-Mix inhibition."""
    checks = []
    ai_on = df_a[
        (df_a["action_state"].astype(str).str.upper() == "ON")
        & (df_a["triggered_by"].astype(str).str.upper() == "AI_AUTO")
    ].sort_values("recorded_at")

    # 1. Per-pump lockout intervals
    for pump, min_gap in LOCKOUT_SECONDS.items():
        sub = ai_on[ai_on["actuator_type"] == pump]
        if len(sub) < 2:
            checks.append({
                "Safety Rule": f"{pump} Lockout (>= {min_gap} s)",
                "Evaluated Events": len(sub),
                "Violations": 0,
                "Min Observed Gap (s)": "-",
                "Status": "PASS (n<2)",
            })
            continue
        diffs = sub["recorded_at"].diff().dt.total_seconds().dropna()
        violations = int((diffs < min_gap).sum())
        checks.append({
            "Safety Rule": f"{pump} Lockout (>= {min_gap} s)",
            "Evaluated Events": len(sub),
            "Violations": violations,
            "Min Observed Gap (s)": f"{diffs.min():.1f}",
            "Status": "PASS" if violations == 0 else "FAIL",
        })

    # 2. Chemical mutual exclusion: no PUMP_PH_DOWN within 300s after PUMP_AB_MIX (or same tick)
    ab_times = ai_on[ai_on["actuator_type"] == "PUMP_AB_MIX"]["recorded_at"].sort_values()
    ph_times = ai_on[ai_on["actuator_type"] == "PUMP_PH_DOWN"]["recorded_at"].sort_values()
    excl_violations = 0
    min_ab_to_ph = np.nan
    if not ab_times.empty and not ph_times.empty:
        ab_arr = ab_times.to_numpy()
        ph_arr = ph_times.to_numpy()
        idx = np.searchsorted(ab_arr, ph_arr, side="right") - 1
        valid = idx >= 0
        if np.any(valid):
            gaps_s = (ph_arr[valid] - ab_arr[idx[valid]]) / np.timedelta64(1, "s")
            excl_violations = int((gaps_s < AB_TO_PH_EXCLUSION_SECONDS).sum())
            min_ab_to_ph = float(gaps_s.min())
    checks.append({
        "Safety Rule": f"Chemical Mutual Exclusion (AB Mix -> pH Down >= {AB_TO_PH_EXCLUSION_SECONDS} s)",
        "Evaluated Events": len(ph_times),
        "Violations": excl_violations,
        "Min Observed Gap (s)": f"{min_ab_to_ph:.1f}" if not np.isnan(min_ab_to_ph) else "-",
        "Status": "PASS" if excl_violations == 0 else "FAIL",
    })

    # 3. Thermal inhibition: zero PUMP_AB_MIX when water_temp > 28.0 C
    ab_events = ai_on[ai_on["actuator_type"] == "PUMP_AB_MIX"][["recorded_at"]].copy()
    thermal_violations = 0
    max_wt_during_ab = np.nan
    if not ab_events.empty and not df_s.empty:
        merged = pd.merge_asof(
            ab_events.sort_values("recorded_at"),
            df_s[["recorded_at", "water_temp"]].sort_values("recorded_at"),
            on="recorded_at",
            direction="nearest",
            tolerance=pd.Timedelta(seconds=15),
        )
        valid_wt = merged["water_temp"].dropna()
        if not valid_wt.empty:
            thermal_violations = int((valid_wt > THERMAL_INHIBIT_WATER_TEMP_C).sum())
            max_wt_during_ab = float(valid_wt.max())
    checks.append({
        "Safety Rule": f"Thermal AB Mix Inhibition (No dosing when RZT > {THERMAL_INHIBIT_WATER_TEMP_C:.1f} °C)",
        "Evaluated Events": len(ab_events),
        "Violations": thermal_violations,
        "Min Observed Gap (s)": f"Max RZT={max_wt_during_ab:.2f}°C" if not np.isnan(max_wt_during_ab) else "-",
        "Status": "PASS" if thermal_violations == 0 else "FAIL",
    })

    return pd.DataFrame(checks)


# ---------------------------------------------------------------------------
# Phase A Audit: Burst Trimmed Mean (PH-4502C & SEN0244)
# ---------------------------------------------------------------------------
def audit_phase_a(csv_path: Path | None) -> tuple[pd.DataFrame, list[str]]:
    notes: list[str] = []
    if csv_path is None or not csv_path.exists():
        notes.append(f"Phase A CSV not provided or not found ({csv_path}).")
        return pd.DataFrame(), notes

    df = pd.read_csv(csv_path)
    col_map = {c.strip().lower(): c for c in df.columns}

    def pick(options: list[str]) -> str | None:
        for opt in options:
            if opt in col_map:
                return col_map[opt]
        return None

    pairs = [
        ("PH-4502C (pH)", pick(["raw_ph", "ph_raw"]), pick(["filt_ph", "filtered_ph", "ph_filt"]), 0.02, 0.05, "pH", 4),
        ("SEN0244 (TDS)", pick(["raw_tds", "tds_raw"]), pick(["filt_tds", "filtered_tds", "tds_filt"]), 3.0, 10.0, "ppm", 2),
    ]

    rows = []
    for label, raw_col, filt_col, max_bias, max_sd, unit, dec in pairs:
        if not raw_col or not filt_col:
            notes.append(f"Missing expected columns for {label} in {csv_path.name}.")
            continue
        raw = pd.to_numeric(df[raw_col], errors="coerce")
        filt = pd.to_numeric(df[filt_col], errors="coerce")
        nan_count = int(raw.isna().sum() + filt.isna().sum())
        valid = pd.DataFrame({"raw": raw, "filt": filt}).dropna()
        n = len(valid)
        if n < 2:
            notes.append(f"Insufficient valid rows ({n}) for {label}.")
            continue

        mu_raw, mu_filt = valid["raw"].mean(), valid["filt"].mean()
        bias = abs(mu_filt - mu_raw)
        sd_raw, sd_filt = valid["raw"].std(ddof=1), valid["filt"].std(ddof=1)
        sd_red = (1.0 - sd_filt / sd_raw) * 100.0 if sd_raw > 0 else 0.0
        p2p_raw = valid["raw"].max() - valid["raw"].min()
        p2p_filt = valid["filt"].max() - valid["filt"].min()
        compression = p2p_raw / p2p_filt if p2p_filt > 0 else np.inf

        # Outliers (> 2 sigma on raw) suppressed inside +/- 1.5 sigma_filt
        outlier_mask = (valid["raw"] - mu_raw).abs() > (2.0 * sd_raw)
        n_outliers = int(outlier_mask.sum())
        n_suppressed = int(
            ((valid.loc[outlier_mask, "filt"] - mu_filt).abs() <= max(1.5 * sd_filt, 1e-6)).sum()
        ) if n_outliers > 0 else 0

        # Evaluate rubric
        flags = []
        if nan_count > 0:
            flags.append(f"NaN={nan_count}")
        if bias > max_bias:
            flags.append(f"Bias>{max_bias}{unit}")
        if sd_filt > max_sd:
            flags.append(f"FiltSD>{max_sd}{unit}")
        if sd_red < 20.0:
            flags.append("LowRed<20%")
        elif sd_red > 95.0:
            flags.append("OverSmooth>95%")

        verdict = "PASS" if not flags else "WARN: " + "; ".join(flags)
        if sd_red == 0.0 or nan_count > 0 or bias > (2.5 * max_bias):
            verdict = "FAIL: " + "; ".join(flags or ["ZeroReduction"])

        rows.append({
            "Sensor": label,
            "Samples (n)": n,
            "Mean Raw": f"{mu_raw:.{dec}f}",
            "Mean Filt": f"{mu_filt:.{dec}f}",
            "Mean Bias": f"{bias:.{dec}f} {unit}",
            "SD Raw": f"{sd_raw:.{dec}f}",
            "SD Filt": f"{sd_filt:.{dec}f}",
            "SD Reduction": f"{sd_red:.1f}%",
            "P2P Raw -> Filt": f"{p2p_raw:.{dec}f} -> {p2p_filt:.{dec}f} ({compression:.1f}x)",
            "Spikes (>2σ) Suppressed": f"{n_suppressed}/{n_outliers}",
            "NaNs": nan_count,
            "Rubric Verdict": verdict,
        })

    if len(df) < 60:
        notes.append(f"Warning: Phase A CSV has {len(df)} rows; manuscript target is 60–100 paired ticks.")
    return pd.DataFrame(rows), notes


# ---------------------------------------------------------------------------
# Phase B Audit: Fault Injection, Alerts State Machine & Downlink Latencies
# ---------------------------------------------------------------------------
def audit_phase_b(
    df_s: pd.DataFrame,
    df_a: pd.DataFrame,
    df_al: pd.DataFrame,
    bench_log_path: Path | None,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    checks: list[dict[str, Any]] = []
    notes: list[str] = []

    # 1. Alerts summary table
    alert_view = pd.DataFrame()
    if not df_al.empty:
        av = df_al.copy()
        av["Resolution (s)"] = (av["resolved_at"] - av["created_at"]).dt.total_seconds()
        av["Resolution (s)"] = av["Resolution (s)"].map(lambda v: f"{v:.0f}" if pd.notna(v) else "-")
        alert_view = av[
            ["id", "alert_type", "severity", "status", "acknowledged_by_name", "created_at", "acknowledged_at", "resolved_at", "Resolution (s)"]
        ].rename(
            columns={
                "id": "ID",
                "alert_type": "Alert Type",
                "severity": "Severity",
                "status": "Status",
                "acknowledged_by_name": "Acknowledged By",
                "created_at": "Created",
                "acknowledged_at": "Acknowledged",
                "resolved_at": "Resolved",
            }
        )

    # 2. Check DS18B20 NULL water_temp + 25.0C TDS fallback + Pump Isolation
    if not df_s.empty:
        null_wt = df_s[df_s["water_temp"].isna()].copy()
        n_null_wt = len(null_wt)
        valid_tds_during_null = int(null_wt["tds"].notna().sum()) if n_null_wt else 0
        tds_min_null = f"{null_wt['tds'].min():.1f}–{null_wt['tds'].max():.1f} ppm" if valid_tds_during_null else "-"

        # Verify zero nutrient AI_AUTO pump actuations during water_temp NULL ticks (+/- 5s)
        pump_violations = 0
        if n_null_wt > 0 and not df_a.empty:
            nutr_pumps = df_a[
                (df_a["actuator_type"].isin(["PUMP_AB_MIX", "PUMP_PH_DOWN", "PUMP_FRESHWATER"]))
                & (df_a["action_state"].astype(str).str.upper() == "ON")
                & (df_a["triggered_by"].astype(str).str.upper() == "AI_AUTO")
            ]
            if not nutr_pumps.empty:
                m = pd.merge_asof(
                    nutr_pumps[["recorded_at"]].sort_values("recorded_at"),
                    null_wt[["recorded_at"]].assign(is_null=1).sort_values("recorded_at"),
                    on="recorded_at",
                    direction="nearest",
                    tolerance=pd.Timedelta(seconds=5),
                )
                pump_violations = int(m["is_null"].notna().sum())

        if n_null_wt > 0:
            passed = (valid_tds_during_null == n_null_wt) and (pump_violations == 0)
            checks.append({
                "Phase B Check": "DS18B20 Stage 3 NULL water_temp & 25.0°C TDS Fallback",
                "Observed Evidence": f"{n_null_wt} NULL rows; TDS valid on {valid_tds_during_null}/{n_null_wt} ({tds_min_null}); pump fires={pump_violations}",
                "Status": "PASS" if passed else "FAIL",
            })
        else:
            checks.append({
                "Phase B Check": "DS18B20 Stage 3 NULL water_temp & 25.0°C TDS Fallback",
                "Observed Evidence": "0 water_temp NULL rows found in DB window",
                "Status": "INFO (Not Injected in Window)",
            })

    # 3. Check SENSOR_FAULT -> AUTO_RESOLVED integrity
    if not df_al.empty:
        sf = df_al[df_al["alert_type"] == "SENSOR_FAULT"]
        if not sf.empty:
            auto_res = int(((sf["status"] == "AUTO_RESOLVED") & sf["resolved_at"].notna()).sum())
            checks.append({
                "Phase B Check": "Stage 4 SENSOR_FAULT -> AUTO_RESOLVED Transition",
                "Observed Evidence": f"{auto_res}/{len(sf)} SENSOR_FAULT alert(s) auto-resolved with resolved_at timestamp",
                "Status": "PASS" if auto_res == len(sf) else "WARN",
            })

        # 4. Check Kanban Operator tickets (Resolved must have acknowledged_by and acknowledged_at <= resolved_at)
        manual_res = df_al[df_al["status"] == "Resolved"]
        if not manual_res.empty:
            valid_kanban = int(
                (
                    manual_res["acknowledged_by_name"].notna()
                    & manual_res["acknowledged_at"].notna()
                    & manual_res["resolved_at"].notna()
                    & (manual_res["acknowledged_at"] <= manual_res["resolved_at"])
                ).sum()
            )
            checks.append({
                "Phase B Check": "Operator Kanban State Machine (Acknowledge -> Resolve)",
                "Observed Evidence": f"{valid_kanban}/{len(manual_res)} Resolved ticket(s) have valid operator acknowledged_by & ordering",
                "Status": "PASS" if valid_kanban == len(manual_res) else "FAIL",
            })

    # 5. Parse optional Phase B bench/serial log for QoS 1 downlink latency
    if bench_log_path and bench_log_path.exists():
        text = bench_log_path.read_text(encoding="utf-8", errors="ignore")
        # Look for lines mentioning downlink / threshold / maintenance / mode with ms latency
        lat_matches = re.findall(
            r"(?im)^.*?(threshold|schedule|maintenance|mode|downlink).*?(\d+(?:\.\d+)?)\s*ms.*$",
            text,
        )
        if lat_matches:
            vals = [float(m[1]) for m in lat_matches]
            under_500 = all(v < 500.0 for v in vals)
            summary_str = ", ".join(f"{lbl}={float(v):.1f}ms" for lbl, v in lat_matches[:6])
            checks.append({
                "Phase B Check": "Test B3 QoS 1 Downlink Propagation Latency (< 500 ms)",
                "Observed Evidence": summary_str,
                "Status": "PASS" if under_500 else "WARN (>500ms)",
            })
        else:
            notes.append(f"Bench log {bench_log_path.name} parsed, but no '<number> ms' downlink lines matched.")
    elif bench_log_path:
        notes.append(f"Phase B bench log not found at {bench_log_path}.")

    return pd.DataFrame(checks), alert_view, notes


# ---------------------------------------------------------------------------
# 300-DPI Figure 5 Plotting (JAIC Publication Style)
# ---------------------------------------------------------------------------
def configure_jaic_plot_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Serif",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 7.5,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "grid.linestyle": "--",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })


def plot_figure5_window(
    df_s: pd.DataFrame,
    df_a: pd.DataFrame,
    out_png: Path,
    weekly_tds_targets: list[float],
    t0_trial: pd.Timestamp,
    tds_band_halfwidth: float = 50.0,
    title_suffix: str = "48-Hour Disturbance & Recovery Window",
) -> None:
    """Plot publication-ready 4-panel 300-DPI Figure 5 for a focused 24-72h window."""
    configure_jaic_plot_style()
    if df_s.empty:
        return

    df = df_s.sort_values("recorded_at").copy()
    # Downsample to 1-min median only if extremely dense (> 6,000 pts) to keep crisp vector lines
    if len(df) > 6000:
        df_plot = (
            df.set_index("recorded_at")[["pH", "tds", "water_temp", "air_temp", "humidity"]]
            .resample("1min")
            .median()
            .reset_index()
        )
    else:
        df_plot = df

    df_plot["week_num"] = ((df_plot["recorded_at"] - t0_trial.normalize()).dt.days // 7) + 1
    df_plot["tds_target"] = df_plot["week_num"].map(
        lambda w: float(weekly_tds_targets[min(max(int(w) - 1, 0), len(weekly_tds_targets) - 1)])
    )

    t_min, t_max = df["recorded_at"].min(), df["recorded_at"].max()
    act_win = df_a[
        (df_a["recorded_at"] >= t_min)
        & (df_a["recorded_at"] <= t_max)
        & (df_a["action_state"].astype(str).str.upper() == "ON")
    ].copy()

    def map_y(act_sub: pd.DataFrame, col: str) -> pd.DataFrame:
        if act_sub.empty:
            return pd.DataFrame(columns=["recorded_at", col])
        return pd.merge_asof(
            act_sub[["recorded_at"]].sort_values("recorded_at"),
            df[["recorded_at", col]].dropna().sort_values("recorded_at"),
            on="recorded_at",
            direction="nearest",
            tolerance=pd.Timedelta(minutes=2),
        )

    fig, axes = plt.subplots(4, 1, figsize=(7.4, 8.6), sharex=True, dpi=300)
    fig.suptitle(f"Closed-Loop Edge-AI Regulation ({title_suffix})", fontsize=11, fontweight="bold", y=0.995)

    # Panel (a): Solution pH
    ax = axes[0]
    ax.axhspan(ENVELOPE["pH"][0], ENVELOPE["pH"][1], color="#2ca02c", alpha=0.12, label="Target Envelope (5.5–6.5)")
    ax.plot(df_plot["recorded_at"], df_plot["pH"], color="#1f77b4", lw=1.2, label="Filtered pH")
    ph_acts = map_y(act_win[act_win["actuator_type"] == "PUMP_PH_DOWN"], "pH")
    if not ph_acts.empty:
        ax.scatter(
            ph_acts["recorded_at"], ph_acts["pH"],
            color="#d62728", marker="v", s=34, zorder=5, label=f"PUMP_PH_DOWN (n={len(ph_acts)})"
        )
    ax.set_ylabel("pH")
    ax.set_title("(a) Nutrient Solution pH & Acid Micro-Dosing", loc="left", pad=3)
    ax.legend(loc="upper right", ncol=3, frameon=True, framealpha=0.88)

    # Panel (b): Nutrient TDS
    ax = axes[1]
    ax.fill_between(
        df_plot["recorded_at"],
        df_plot["tds_target"] - tds_band_halfwidth,
        df_plot["tds_target"] + tds_band_halfwidth,
        color="#2ca02c", alpha=0.12, step="post", label=f"Target Band (±{int(tds_band_halfwidth)} ppm)"
    )
    ax.step(df_plot["recorded_at"], df_plot["tds_target"], where="post", color="#2ca02c", ls=":", lw=1.0, label="Agronomist Target")
    ax.plot(df_plot["recorded_at"], df_plot["tds"], color="#005a9c", lw=1.2, label="Filtered TDS")
    ab_acts = map_y(act_win[act_win["actuator_type"] == "PUMP_AB_MIX"], "tds")
    fw_acts = map_y(act_win[act_win["actuator_type"] == "PUMP_FRESHWATER"], "tds")
    if not ab_acts.empty:
        ax.scatter(
            ab_acts["recorded_at"], ab_acts["tds"],
            color="#ff7f0e", marker="^", s=34, zorder=5, label=f"PUMP_AB_MIX (n={len(ab_acts)})"
        )
    if not fw_acts.empty:
        ax.scatter(
            fw_acts["recorded_at"], fw_acts["tds"],
            color="#17becf", marker="v", s=34, zorder=5, label=f"PUMP_FRESHWATER (n={len(fw_acts)})"
        )
    ax.set_ylabel("TDS (ppm)")
    ax.set_title("(b) Nutrient Concentration (TDS) & Progressive Target Tracking", loc="left", pad=3)
    ax.legend(loc="upper left", ncol=3, frameon=True, framealpha=0.88)

    # Panel (c): Ambient Air Temp & Root-Zone Water Temp
    ax = axes[2]
    ax.axhspan(ENVELOPE["air_temp"][0], ENVELOPE["air_temp"][1], color="#2ca02c", alpha=0.12, label="Air Target (20–25 °C)")
    ax.plot(df_plot["recorded_at"], df_plot["air_temp"], color="#c0392b", lw=1.2, label="Air Temp (SHT20)")
    ax.plot(df_plot["recorded_at"], df_plot["water_temp"], color="#7f8c8d", ls="--", lw=1.0, alpha=0.85, label="Water RZT (DS18B20)")
    fan_acts = map_y(act_win[act_win["actuator_type"].isin(["FAN_EXHAUST", "FAN_INTAKE"])].drop_duplicates(subset=["recorded_at"]), "air_temp")
    if not fan_acts.empty:
        ax.scatter(
            fan_acts["recorded_at"], fan_acts["air_temp"],
            color="#8e44ad", marker="o", s=20, alpha=0.85, zorder=5, label=f"Ventilation Fans (n={len(fan_acts)})"
        )
    ax.set_ylabel("Temp (°C)")
    ax.set_title("(c) Canopy Air Temperature, Root-Zone Temperature & Ventilation", loc="left", pad=3)
    ax.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.88)

    # Panel (d): Relative Humidity
    ax = axes[3]
    ax.axhspan(ENVELOPE["humidity"][0], ENVELOPE["humidity"][1], color="#2ca02c", alpha=0.12, label="RH Target (60–80%)")
    ax.plot(df_plot["recorded_at"], df_plot["humidity"], color="#16a085", lw=1.2, label="Relative Humidity (SHT20)")
    mist_acts = map_y(act_win[act_win["actuator_type"] == "MIST_MAKER"], "humidity")
    if not mist_acts.empty:
        ax.scatter(
            mist_acts["recorded_at"], mist_acts["humidity"],
            color="#2980b9", marker="D", s=28, zorder=5, label=f"MIST_MAKER (n={len(mist_acts)})"
        )
    ax.set_ylabel("RH (%)")
    ax.set_xlabel("Timestamp (Asia/Jakarta, WIB)")
    ax.set_title("(d) Canopy Relative Humidity & Ultrasonic Misting", loc="left", pad=3)
    ax.legend(loc="upper right", ncol=3, frameon=True, framealpha=0.88)

    # Clean date ticks
    span_hours = (t_max - t_min).total_seconds() / 3600.0
    if span_hours <= 72:
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
        axes[-1].xaxis.set_major_locator(mdates.HourLocator(interval=max(4, int(span_hours // 8))))
    else:
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
        axes[-1].xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=10))

    fig.tight_layout(rect=[0, 0, 1, 0.98])
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_figure5_full_cycle(
    df_s: pd.DataFrame,
    out_png: Path,
    weekly_tds_targets: list[float],
    tds_band_halfwidth: float = 50.0,
) -> None:
    """Plot a clean 300-DPI full-cycle overview (hourly mean +/- min-max ribbon)."""
    configure_jaic_plot_style()
    if df_s.empty:
        return

    df = df_s.sort_values("recorded_at").copy()
    t0 = df["recorded_at"].min().normalize()
    hourly = df.set_index("recorded_at")[["pH", "tds", "water_temp", "air_temp", "humidity"]].resample("1h").agg(["mean", "min", "max"])
    idx = hourly.index
    week_nums = ((idx - t0).days // 7) + 1
    tds_target = pd.Series(
        [float(weekly_tds_targets[min(max(int(w) - 1, 0), len(weekly_tds_targets) - 1)]) for w in week_nums],
        index=idx,
    )

    fig, axes = plt.subplots(4, 1, figsize=(7.4, 8.2), sharex=True, dpi=300)
    days = (df["recorded_at"].max() - df["recorded_at"].min()).days + 1
    fig.suptitle(f"Full {days}-Day Pakcoy Cultivation Longitudinal Profile (Hourly Mean & Range)", fontsize=11, fontweight="bold", y=0.995)

    specs = [
        (axes[0], "pH", "pH", "#1f77b4", ENVELOPE["pH"], "(a) Solution pH (Target: 5.5–6.5)"),
        (axes[1], "tds", "TDS (ppm)", "#005a9c", None, "(b) Progressive Nutrient TDS (500→1400 ppm)"),
        (axes[2], "air_temp", "Temp (°C)", "#c0392b", ENVELOPE["air_temp"], "(c) Ambient Air Temp & Root-Zone Temp"),
        (axes[3], "humidity", "RH (%)", "#16a085", ENVELOPE["humidity"], "(d) Canopy Relative Humidity (Target: 60–80%)"),
    ]

    for ax, col, ylabel, color, band, title in specs:
        if band is not None:
            ax.axhspan(band[0], band[1], color="#2ca02c", alpha=0.12, label="Target Envelope")
        else:
            ax.fill_between(
                idx, tds_target - tds_band_halfwidth, tds_target + tds_band_halfwidth,
                color="#2ca02c", alpha=0.12, step="post", label=f"Weekly Target ±{int(tds_band_halfwidth)} ppm"
            )
            ax.step(idx, tds_target, where="post", color="#2ca02c", ls=":", lw=1.0, label="Weekly Target")
        ax.fill_between(idx, hourly[(col, "min")], hourly[(col, "max")], color=color, alpha=0.18)
        ax.plot(idx, hourly[(col, "mean")], color=color, lw=1.1, label="Hourly Mean")
        if col == "air_temp":
            ax.plot(idx, hourly[("water_temp", "mean")], color="#7f8c8d", ls="--", lw=1.0, label="Water RZT Mean")
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left", pad=3)
        ax.legend(loc="upper left", ncol=3, frameon=True, framealpha=0.88)

    axes[-1].set_xlabel("Cultivation Date (Asia/Jakarta, WIB)")
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    axes[-1].xaxis.set_major_locator(mdates.DayLocator(interval=max(1, days // 8)))
    fig.tight_layout(rect=[0, 0, 1, 0.98])
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Extract Section 3.1 tables, audit Phase A/B, and plot 300-DPI Figure 5."
    )
    p.add_argument("--node", default="node_01", help="Node code in MySQL nodes table")
    p.add_argument("--start", default=None, help="Trial start timestamp filter")
    p.add_argument("--end", default=None, help="Trial end timestamp filter")
    p.add_argument("--fig5-start", default=None, help="Focused Figure 5 window start ")
    p.add_argument("--fig5-end", default=None, help="Focused Figure 5 window end")
    p.add_argument(
        "--tds-targets",
        default="500,700,900,1100,1300",
        help="Comma-separated weekly TDS targets in ppm (default: 500,700,900,1100,1300)",
    )
    p.add_argument(
        "--burst-csv",
        default="laravel/storage/app/sim_october/burst_filter_log_oct_sim.csv",
        help="Path to Phase A Burst Trimmed Mean CSV",
    )
    p.add_argument(
        "--phase-b-log",
        default="laravel/storage/app/sim_october/phase_b_bench_sim.log",
        help="Optional path to Phase B Serial/Downlink bench log",
    )
    p.add_argument("--out-dir", default="reports/section31", help="Output directory for report, CSVs & PNGs")
    p.add_argument("--host", default=None, help="MySQL host (auto-read from laravel/.env if omitted)")
    p.add_argument("--port", type=int, default=None, help="MySQL port (default: 3306)")
    p.add_argument("--user", default=None, help="MySQL user")
    p.add_argument("--password", default=None, help="MySQL password")
    p.add_argument("--database", default=None, help="MySQL database name")
    p.add_argument("--via-docker", action="store_true", help="Force SQL via `docker compose exec -T mysql mysql`")
    p.add_argument("--docker-service", default="mysql", help="Docker Compose MySQL service name (default: mysql)")
    return p


def main() -> None:
    args = build_arg_parser().parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    weekly_targets = [float(x.strip()) for x in args.tds_targets.split(",") if x.strip()]

    db_cfg = resolve_db_config(args)
    print(f"[1/5] Loading MySQL tables for node '{args.node}' ({db_cfg['database']}@{db_cfg['host']}:{db_cfg['port']})...")
    df_s, df_a, df_al, df_th = load_database_tables(db_cfg, args.node, args.start, args.end, via_docker=args.via_docker)
    print(f"      Loaded sensor_logs={len(df_s):,}, actuation_logs={len(df_a):,}, alerts={len(df_al):,}")

    print("[2/5] Computing Section 3.1 weekly summary, actuation breakdown & safety lockout audit...")
    df_weekly, df_full = compute_weekly_summary(df_s, weekly_targets)
    df_act_sum = compute_actuation_summary(df_a)
    df_safety = audit_firmware_safety_constraints(df_s, df_a)

    print("[3/5] Auditing Phase A (Burst Trimmed Mean) & Phase B (Fault Injection / Downlink)...")
    burst_path = Path(args.burst_csv) if args.burst_csv else None
    bench_path = Path(args.phase_b_log) if args.phase_b_log else None
    df_phase_a, notes_a = audit_phase_a(burst_path)
    df_phase_b_checks, df_alerts_view, notes_b = audit_phase_b(df_s, df_a, df_al, bench_path)

    print("[4/5] Rendering 300-DPI Figure 5 plots & exporting reproducible window CSVs...")
    fig5_window_png = out_dir / "figure5_window_300dpi.png"
    fig5_full_png = out_dir / "figure5_full_cycle_300dpi.png"

    if not df_s.empty:
        t0_trial = df_s["recorded_at"].min()
        if args.fig5_start and args.fig5_end:
            w_start = pd.to_datetime(args.fig5_start)
            w_end = pd.to_datetime(args.fig5_end)
        else:
            # Default to a 48-hour slice centered at Day 15 (or trial midpoint if shorter)
            span_days = (df_s["recorded_at"].max() - t0_trial).days
            offset_days = 14 if span_days >= 17 else max(0, span_days // 2)
            w_start = t0_trial.normalize() + pd.Timedelta(days=offset_days)
            w_end = w_start + pd.Timedelta(hours=48)

        df_s_win = df_s[(df_s["recorded_at"] >= w_start) & (df_s["recorded_at"] <= w_end)]
        df_a_win = df_a[(df_a["recorded_at"] >= w_start) & (df_a["recorded_at"] <= w_end)] if not df_a.empty else pd.DataFrame()

        df_s_win.to_csv(out_dir / "figure5_window_sensors.csv", index=False)
        df_a_win.to_csv(out_dir / "figure5_window_actuations.csv", index=False)

        plot_figure5_window(
            df_s_win,
            df_a_win,
            fig5_window_png,
            weekly_targets,
            t0_trial=t0_trial,
            title_suffix=f"{w_start:%b %d}–{w_end:%b %d, %Y}",
        )
        plot_figure5_full_cycle(df_s, fig5_full_png, weekly_targets)

    # Save tabular CSV backups
    df_weekly.to_csv(out_dir / "section31_weekly_summary.csv", index=False)
    df_act_sum.to_csv(out_dir / "section31_actuation_summary.csv", index=False)
    df_phase_a.to_csv(out_dir / "phase_a_burst_audit.csv", index=False)

    print("[5/5] Writing Markdown report...")
    report_lines = [
        f"# Section 3.1 Physical Trial & Phase A/B Audit Report (`{args.node}`)",
        "",
        f"- **Generated:** {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"- **Database:** `{db_cfg['database']}` (`sensor_logs`: {len(df_s):,} rows | `actuation_logs`: {len(df_a):,} rows | `alerts`: {len(df_al):,} rows)",
        f"- **Weekly TDS Targets (ppm):** `{', '.join(str(int(x)) for x in weekly_targets)}`",
        "",
        "## 1. Phase A Audit — Burst Trimmed Mean Signal Conditioning",
        "",
        df_to_md(df_phase_a),
        "",
    ]
    for n in notes_a:
        report_lines.append(f"- _{n}_")

    report_lines += [
        "",
        "## 2. Phase B Audit — Fault Isolation, State-Machine Alerts & Downlink Latency",
        "",
        df_to_md(df_phase_b_checks),
        "",
        "### Logged Alerts Lifecycle (`alerts`)",
        "",
        df_to_md(df_alerts_view),
        "",
    ]
    for n in notes_b:
        report_lines.append(f"- _{n}_")

    report_lines += [
        "",
        "## 3. Longitudinal Cultivation Summary (Weekly & Full Cycle)",
        "",
        df_to_md(pd.concat([df_weekly, df_full], ignore_index=True) if not df_weekly.empty else pd.DataFrame()),
        "",
        "## 4. Actuation Summary by Trigger Source (`actuation_logs`)",
        "",
        df_to_md(df_act_sum),
        "",
        "## 5. Firmware Safety Constraint Audit (Lockouts, Mutual Exclusion & Thermal Protection)",
        "",
        df_to_md(df_safety),
        "",
        "## 6. Active Threshold Configurations (`threshold_configs`)",
        "",
        df_to_md(df_th),
        "",
        "## 7. Generated Visual & Archive Artifacts",
        "",
        f"- `{fig5_window_png.name}` — 300-DPI 4-panel disturbance/recovery Figure 5",
        f"- `{fig5_full_png.name}` — 300-DPI full-cycle cultivation overview",
        "- `figure5_window_sensors.csv` & `figure5_window_actuations.csv` — Raw Figure 5 slice",
        "- `section31_weekly_summary.csv`, `section31_actuation_summary.csv`, `phase_a_burst_audit.csv`",
        "",
    ]

    report_md = out_dir / "section31_report.md"
    report_md.write_text("\n".join(report_lines), encoding="utf-8")

    print(f"\n[DONE] Report written to: {report_md}")
    if fig5_window_png.exists():
        print(f"       Figure 5 (window): {fig5_window_png}")
        print(f"       Figure 5 (full):   {fig5_full_png}")


if __name__ == "__main__":
    main()
