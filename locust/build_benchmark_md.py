#!/usr/bin/env python3
"""
Merge Locust benchmark summaries (summary_all.csv) and Docker resource logs
(*docker_stats*.csv) into a single clean benchmark_results.md for Section 3.3.
Uses Python 3 standard library only.
"""

import csv
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

RESULTS_DIR = Path(__file__).resolve().parent / "results"
SUMMARY_ALL = RESULTS_DIR / "summary_all.csv"
OUTPUT_MD = RESULTS_DIR / "benchmark_results.md"

MEM_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(KiB|MiB|GiB|TiB|kB|KB|MB|GB|TB|B)\b")
CPU_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)?)\s*%$")
UNIT_TO_MIB = {
    "B": 1 / (1024 * 1024),
    "KiB": 1 / 1024,
    "MiB": 1.0,
    "GiB": 1024.0,
    "TiB": 1024.0 * 1024.0,
    "kB": 1000 / (1024 * 1024),
    "KB": 1000 / (1024 * 1024),
    "MB": 1000**2 / (1024**2),
    "GB": 1000**3 / (1024**2),
    "TB": 1000**4 / (1024**2),
}


def fmt_cell(val: str) -> str:
    if val is None or str(val).strip() == "":
        return "-"
    s = str(val).strip()
    try:
        # Preserve pure integers (e.g., M_tx, M_rx, virtual nodes)
        if re.fullmatch(r"-?\d+", s):
            return s
        return f"{float(s):.2f}"
    except ValueError:
        return s.replace("|", "\\|")


def make_md_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def load_summary_rows() -> tuple[list[str], list[list[str]]]:
    if SUMMARY_ALL.exists():
        files = [SUMMARY_ALL]
    else:
        # Fallback to individual *_summary.csv files if summary_all.csv wasn't created
        files = sorted(RESULTS_DIR.glob("*_summary.csv"))

    if not files:
        raise FileNotFoundError(
            f"No summary_all.csv or *_summary.csv found in {RESULTS_DIR}"
        )

    headers: list[str] = []
    rows: list[list[str]] = []
    for path in files:
        with path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if not headers and reader.fieldnames:
                headers = list(reader.fieldnames)
            for row in reader:
                rows.append([fmt_cell(row.get(h, "")) for h in headers])
    return headers, rows


def parse_mem_mib(text: str) -> float | None:
    # Take the used-memory side before '/' (e.g., "145.2MiB / 15.6GiB")
    used_part = text.split("/")[0].strip()
    m = MEM_RE.search(used_part)
    if not m:
        return None
    return float(m.group(1)) * UNIT_TO_MIB[m.group(2)]


def parse_docker_stats_file(path: Path) -> dict[str, dict[str, list[float]]]:
    """Return {container_name: {'cpu': [...], 'mem': [...]}}."""
    stats: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"cpu": [], "mem": []}
    )
    with path.open(newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.reader(f)
        for raw_row in reader:
            cols = [c.strip() for c in raw_row if c.strip() != ""]
            if len(cols) < 3:
                continue

            cpu_val = None
            mem_val = None
            cpu_idx = None
            mem_idx = None

            for idx, col in enumerate(cols):
                m_cpu = CPU_RE.match(col)
                if m_cpu and cpu_val is None:
                    cpu_val = float(m_cpu.group(1))
                    cpu_idx = idx
                    continue
                if ("/" in col or MEM_RE.search(col)) and mem_val is None:
                    parsed = parse_mem_mib(col)
                    if parsed is not None:
                        mem_val = parsed
                        mem_idx = idx

            if cpu_val is None or mem_val is None:
                continue  # Skip headers or malformed lines

            # Identify container name (prefer 'hydro_*', else last text col before CPU)
            name = None
            for idx, col in enumerate(cols):
                if idx in (cpu_idx, mem_idx):
                    continue
                if col.startswith("hydro_"):
                    name = col
                    break
            if name is None:
                candidates = [
                    c for i, c in enumerate(cols)
                    if i not in (cpu_idx, mem_idx) and not re.match(r"^\d{4}-\d{2}-\d{2}", c)
                ]
                name = candidates[-1] if candidates else "unknown"

            stats[name]["cpu"].append(cpu_val)
            stats[name]["mem"].append(mem_val)

    return stats


def build_docker_stats_table() -> tuple[str, int]:
    stat_files = sorted(RESULTS_DIR.glob("*docker_stats*.csv"))
    if not stat_files:
        return "_No `*docker_stats*.csv` files found in `locust/results/`._", 0

    headers = [
        "Run Tag",
        "Container",
        "Samples",
        "Mean CPU (%)",
        "Peak CPU (%)",
        "Mean RAM (MiB)",
        "Peak RAM (MiB)",
    ]
    rows: list[list[str]] = []

    for path in stat_files:
        run_tag = re.sub(r"_?docker_stats$", "", path.stem) or "all"
        per_container = parse_docker_stats_file(path)
        for container in sorted(per_container.keys()):
            cpus = per_container[container]["cpu"]
            mems = per_container[container]["mem"]
            if not cpus or not mems:
                continue
            rows.append([
                run_tag,
                container,
                str(len(cpus)),
                f"{mean(cpus):.2f}",
                f"{max(cpus):.2f}",
                f"{mean(mems):.2f}",
                f"{max(mems):.2f}",
            ])

    return make_md_table(headers, rows), len(stat_files)


def main() -> None:
    if not RESULTS_DIR.exists():
        raise FileNotFoundError(f"Results directory not found: {RESULTS_DIR}")

    sum_headers, sum_rows = load_summary_rows()
    summary_md = make_md_table(sum_headers, sum_rows)
    docker_md, n_stat_files = build_docker_stats_table()

    md_lines = [
        "# Stress-Test Benchmark Results (Section 3.3)",
        "",
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- **Host Environment:** Asus Strix G16 G614JZR (Intel Core i9-14900HX, 32 GB DDR5-5600, Windows 11, Docker Desktop over WSL 2)",
        "- **Pipelines Compared:** Direct HTTP Baseline (`POST /api/v1/ingest/direct`) vs. MQTT QoS 0 + Stateless Node-RED Micro-Batching (`1 s` or `20` messages -> `POST /api/v1/ingest/batch`)",
        f"- **Runs Aggregated:** {len(sum_rows)} benchmark run(s); {n_stat_files} Docker resource log(s)",
        "",
        "## 1. Equations (1)–(4) Quantitative Performance Summary",
        "",
        summary_md,
        "",
        "## 2. Container Resource Utilization Summary (Peak & Mean)",
        "",
        docker_md,
        "",
    ]

    OUTPUT_MD.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"[OK] Wrote {OUTPUT_MD}")
    print(f"     - Summary runs merged: {len(sum_rows)}")
    print(f"     - Docker stats files summarized: {n_stat_files}")


if __name__ == "__main__":
    main()