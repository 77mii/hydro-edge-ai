"""Equations (1)-(4) benchmark metrics aggregator for Hydro-Edge-AI trials."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import pymysql


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f))


def parse_mem_mb(raw: str) -> float:
    """Parse docker stats MemUsage like '123.4MiB / 7.5GiB' -> MB."""
    used = raw.split("/")[0].strip()
    num_str = "".join(ch for ch in used if ch.isdigit() or ch == ".")
    if not num_str:
        return 0.0
    val = float(num_str)
    upper = used.upper()
    if "GIB" in upper or "GB" in upper:
        return val * 1024.0
    if "KIB" in upper or "KB" in upper:
        return val / 1024.0
    return val


def summarize_docker_stats(stats_path: Path) -> dict[str, tuple[float, float]]:
    peaks: dict[str, tuple[float, float]] = {}
    if not stats_path.exists():
        return peaks
    with stats_path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            name = row.get("container", "").strip()
            if not name:
                continue
            cpu_str = (row.get("cpu_pct", "0") or "0").replace("%", "").strip()
            try:
                cpu = float(cpu_str)
            except ValueError:
                cpu = 0.0
            mem_mb = parse_mem_mb(row.get("mem_usage", "0MiB"))
            prev_cpu, prev_mem = peaks.get(name, (0.0, 0.0))
            peaks[name] = (max(prev_cpu, cpu), max(prev_mem, mem_mb))
    return peaks


def load_aggregated_meta(results_dir: Path, run_tag: str) -> dict:
    worker_files = sorted(results_dir.glob(f"{run_tag}_worker_*_meta.json"))
    meta_path = results_dir / f"{run_tag}_meta.json"

    if worker_files:
        total_m_tx = 0
        total_failures = 0
        first_tx_vals: list[float] = []
        last_tx_vals: list[float] = []
        pipeline = "unknown"

        for wf in worker_files:
            data = json.loads(wf.read_text(encoding="utf-8"))
            pipeline = str(data.get("pipeline", pipeline))
            total_m_tx += int(data.get("m_tx", 0))
            total_failures += int(data.get("tx_failures", 0))
            if data.get("first_tx_s") is not None:
                first_tx_vals.append(float(data["first_tx_s"]))
            if data.get("last_tx_s") is not None:
                last_tx_vals.append(float(data["last_tx_s"]))

        first_tx = min(first_tx_vals) if first_tx_vals else None
        last_tx = max(last_tx_vals) if last_tx_vals else None
        delta_t = max((last_tx - first_tx), 1.0) if (first_tx and last_tx) else 0.0

        merged = {
            "pipeline": pipeline,
            "run_tag": run_tag,
            "worker_count": len(worker_files),
            "m_tx": total_m_tx,
            "tx_failures": total_failures,
            "first_tx_s": first_tx,
            "last_tx_s": last_tx,
            "delta_t_total_s": round(delta_t, 6),
        }
        meta_path.write_text(json.dumps(merged, indent=2), encoding="utf-8")
        return merged

    if not meta_path.exists():
        raise FileNotFoundError(f"Missing run metadata file: {meta_path}")

    return json.loads(meta_path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze a Hydro-Edge-AI benchmark run.")
    parser.add_argument("--run-tag", required=True, help="Unique run_tag to query in MySQL.")
    parser.add_argument("--results-dir", default="/mnt/locust/results", help="Directory holding *_meta.json.")
    parser.add_argument(
        "--no-append",
        action="store_true",
        help="Skip appending to benchmark_summary_all.csv (useful for throwaway verification runs).",
    )
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    meta = load_aggregated_meta(results_dir, args.run_tag)
    m_tx = int(meta["m_tx"])
    tx_failures = int(meta.get("tx_failures", 0))
    delta_t_total_s = float(meta["delta_t_total_s"])
    pipeline = str(meta.get("pipeline", "unknown"))
    worker_count = int(meta.get("worker_count", 1))

    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "mysql"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USERNAME", "hydro_user"),
        password=os.getenv("DB_PASSWORD", "change_me_db_password"),
        database=os.getenv("DB_DATABASE", "hydroponics"),
        cursorclass=pymysql.cursors.DictCursor,
    )

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT tx_ts_ms, rx_ts_ms, nodered_delay_ms "
                "FROM sensor_logs WHERE run_tag = %s AND tx_ts_ms IS NOT NULL AND rx_ts_ms IS NOT NULL",
                (args.run_tag,),
            )
            sensor_rows = cur.fetchall()

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM actuation_logs WHERE run_tag = %s",
                (args.run_tag,),
            )
            actuation_cnt = int(cur.fetchone()["cnt"])
    finally:
        conn.close()

    m_rx = len(sensor_rows)
    latencies = sorted(float(int(r["rx_ts_ms"]) - int(r["tx_ts_ms"])) for r in sensor_rows)
    nr_delays = sorted(float(r["nodered_delay_ms"]) for r in sensor_rows if r["nodered_delay_ms"] is not None)

    l_mean = (sum(latencies) / len(latencies)) if latencies else 0.0
    l_p50 = percentile(latencies, 50)
    l_p95 = percentile(latencies, 95)
    l_p99 = percentile(latencies, 99)
    l_max = float(latencies[-1]) if latencies else 0.0

    pl_pct = (((m_tx - m_rx) / m_tx) * 100.0) if m_tx > 0 else 0.0
    th_msg_s = (m_rx / delta_t_total_s) if delta_t_total_s > 0 else 0.0

    nr_mean = (sum(nr_delays) / len(nr_delays)) if nr_delays else 0.0
    nr_p95 = percentile(nr_delays, 95)
    nr_p99 = percentile(nr_delays, 99)

    peaks = summarize_docker_stats(results_dir / f"{args.run_tag}_docker_stats.csv")

    print("=" * 72)
    print(f"Benchmark Analysis: {args.run_tag} ({pipeline}, workers={worker_count})")
    print("-" * 72)
    print(f"M_tx (Attempted)            : {m_tx}")
    print(f"M_tx Failures (Client)      : {tx_failures}")
    print(f"M_rx (sensor_logs)          : {m_rx}")
    print(f"M_rx (actuation_logs)       : {actuation_cnt}  (parity: {'OK' if actuation_cnt == m_rx else 'MISMATCH'})")
    print(f"Steady Window DeltaT (s)    : {delta_t_total_s:.3f}")
    print(f"Eq.(1) Latency L Mean (ms)  : {l_mean:.3f}")
    print(f"Eq.(1) Latency L p50  (ms)  : {l_p50:.3f}")
    print(f"Eq.(1) Latency L p95  (ms)  : {l_p95:.3f}")
    print(f"Eq.(1) Latency L p99  (ms)  : {l_p99:.3f}")
    print(f"Eq.(1) Latency L Max  (ms)  : {l_max:.3f}")
    print(f"Eq.(2) Packet Loss PL (%)   : {pl_pct:.4f}%")
    print(f"Eq.(3) Throughput Th (msg/s): {th_msg_s:.3f}")
    if nr_delays:
        print(f"Eq.(4) Node-RED Delay Mean  : {nr_mean:.3f} ms (p95={nr_p95:.3f}, p99={nr_p99:.3f})")
    else:
        print("Eq.(4) Node-RED Delay       : N/A (Direct HTTP Baseline)")

    if peaks:
        print("-" * 72)
        print("Peak Container Resources:")
        for cname, (cpu, mem) in sorted(peaks.items()):
            print(f"  {cname:<20} CPU={cpu:6.2f}%   RAM={mem:7.2f} MB")
    print("=" * 72)

    summary_row = {
        "run_tag": args.run_tag,
        "pipeline": pipeline,
        "m_tx": m_tx,
        "m_rx_sensor": m_rx,
        "m_rx_actuation": actuation_cnt,
        "delta_t_total_s": round(delta_t_total_s, 3),
        "l_mean_ms": round(l_mean, 3),
        "l_p50_ms": round(l_p50, 3),
        "l_p95_ms": round(l_p95, 3),
        "l_p99_ms": round(l_p99, 3),
        "l_max_ms": round(l_max, 3),
        "packet_loss_pct": round(pl_pct, 4),
        "throughput_msg_s": round(th_msg_s, 3),
        "nodered_delay_mean_ms": round(nr_mean, 3) if nr_delays else "",
        "nodered_delay_p95_ms": round(nr_p95, 3) if nr_delays else "",
        "nodered_delay_p99_ms": round(nr_p99, 3) if nr_delays else "",
    }

    per_run_csv = results_dir / f"{args.run_tag}_summary.csv"
    with per_run_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_row.keys()))
        writer.writeheader()
        writer.writerow(summary_row)

    if not args.no_append:
        all_csv = results_dir / "benchmark_summary_all.csv"
        write_header = not all_csv.exists()
        with all_csv.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(summary_row.keys()))
            if write_header:
                writer.writeheader()
            writer.writerow(summary_row)

    pct_csv = results_dir / f"{args.run_tag}_percentiles.csv"
    with pct_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["percentile", "latency_l_ms", "nodered_delay_ms"])
        for p in (5, 10, 25, 50, 75, 90, 95, 99, 100):
            writer.writerow([
                p,
                round(percentile(latencies, p), 3),
                round(percentile(nr_delays, p), 3) if nr_delays else "",
            ])


if __name__ == "__main__":
    main()
