#!/usr/bin/env python3
"""
Generate publication-ready 300-DPI Figure 7 for JAIC Section 3.3:
  (a) End-to-End Latency L (Mean, p50, p95) on log scale
  (b) Sustained Throughput (Th) & Packet Loss (PL%)
  (c) Backend Compute Load (Laravel + MySQL Mean CPU %)

Reads locust/results/benchmark_results.md automatically if present,
averaging repeated runs per concurrency tier, and outputs PNG (300 DPI) + PDF.
"""

from collections import defaultdict
from pathlib import Path
from statistics import mean
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

RESULTS_DIR = Path(__file__).resolve().parent / "results"
BENCHMARK_MD = RESULTS_DIR / "benchmark_results.md"
OUT_PNG = RESULTS_DIR / "figure7_stress_benchmark_300dpi.png"
OUT_PDF = RESULTS_DIR / "figure7_stress_benchmark.pdf"

TIERS = ["10 Nodes\n(10 msg/s)", "250 Nodes\n(250 msg/s)", "500 Nodes\n(500 msg/s)"]
TIER_KEYS = ["baseline", "stress250", "stress500"]

# Locked fallback values matching benchmark_results.md (used only if MD file is absent)
FALLBACK = {
    "http": {
        "baseline":  {"l_mean": 5.48,  "l_p50": 5.0,  "l_p95": 7.0,   "pl": 0.00, "th": 10.03,  "laravel_cpu": 5.00,   "mysql_cpu": 3.05},
        "stress250": {"l_mean": 73.00, "l_p50": 65.0, "l_p95": 157.0, "pl": 0.00, "th": 247.05, "laravel_cpu": 136.54, "mysql_cpu": 44.36},
        "stress500": {"l_mean": 69.87, "l_p50": 54.0, "l_p95": 180.0, "pl": 5.50, "th": 458.39, "laravel_cpu": 325.56, "mysql_cpu": 88.21},
    },
    "mqtt": {
        "baseline":  {"l_mean": 710.03, "l_p50": 1007.0, "l_p95": 1011.0, "pl": 0.00, "th": 10.03,  "laravel_cpu": 0.66,  "mysql_cpu": 1.43},
        "stress250": {"l_mean": 51.91,  "l_p50": 12.0,   "l_p95": 24.0,   "pl": 0.00, "th": 247.07, "laravel_cpu": 5.89,  "mysql_cpu": 4.31},
        "stress500": {"l_mean": 33.69,  "l_p50": 12.5,   "l_p95": 86.5,   "pl": 0.00, "th": 485.75, "laravel_cpu": 11.87, "mysql_cpu": 8.53},
    },
}


def parse_md_tables(md_path: Path) -> list[list[dict[str, str]]]:
    """Parse all Markdown tables in benchmark_results.md into lists of row dicts."""
    lines = md_path.read_text(encoding="utf-8").splitlines()
    tables: list[list[dict[str, str]]] = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and "---" in lines[i + 1]:
            headers = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                vals = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if len(vals) == len(headers):
                    rows.append(dict(zip(headers, vals)))
                i += 1
            tables.append(rows)
        else:
            i += 1
    return tables


def classify_run(run_tag: str) -> tuple[str | None, str | None]:
    tier = next((t for t in TIER_KEYS if run_tag.startswith(t)), None)
    pipe = "http" if "_http_" in run_tag else ("mqtt" if "_mqtt_" in run_tag else None)
    return pipe, tier


def load_metrics() -> dict[str, dict[str, dict[str, float]]]:
    if not BENCHMARK_MD.exists():
        print(f"[INFO] {BENCHMARK_MD} not found; using locked Section 3.3 fallback values.")
        return FALLBACK

    tables = parse_md_tables(BENCHMARK_MD)
    if len(tables) < 2:
        print("[WARN] Expected 2 tables in benchmark_results.md; using fallback values.")
        return FALLBACK

    perf_rows, cpu_rows = tables[0], tables[1]
    agg = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))

    for r in perf_rows:
        pipe, tier = classify_run(r["run_tag"])
        if not pipe or not tier:
            continue
        agg[pipe][tier]["l_mean"].append(float(r["l_mean_ms"]))
        agg[pipe][tier]["l_p50"].append(float(r["l_p50_ms"]))
        agg[pipe][tier]["l_p95"].append(float(r["l_p95_ms"]))
        agg[pipe][tier]["pl"].append(float(r["packet_loss_pct"]))
        agg[pipe][tier]["th"].append(float(r["throughput_msg_s"]))

    for r in cpu_rows:
        pipe, tier = classify_run(r["Run Tag"])
        if not pipe or not tier:
            continue
        if r["Container"] == "hydro_laravel_app":
            agg[pipe][tier]["laravel_cpu"].append(float(r["Mean CPU (%)"]))
        elif r["Container"] == "hydro_mysql":
            agg[pipe][tier]["mysql_cpu"].append(float(r["Mean CPU (%)"]))

    data = {"http": {}, "mqtt": {}}
    for pipe in ("http", "mqtt"):
        for tier in TIER_KEYS:
            data[pipe][tier] = {
                k: mean(agg[pipe][tier][k]) if agg[pipe][tier][k] else FALLBACK[pipe][tier][k]
                for k in ("l_mean", "l_p50", "l_p95", "pl", "th", "laravel_cpu", "mysql_cpu")
            }
    print(f"[OK] Loaded and averaged metrics directly from {BENCHMARK_MD}")
    return data


def plot_figure7(data: dict) -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "font.size": 9.0,
        "axes.titlesize": 10.0,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.0,
        "axes.edgecolor": "#444444",
        "axes.linewidth": 0.8,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.fontsize": 8.0,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    # Colorblind-safe Okabe-Ito palette
    C_HTTP = "#D55E00"        # Vermilion (Direct HTTP Baseline)
    C_HTTP_LIGHT = "#F2A97E"  # Soft vermilion (MySQL stack for HTTP)
    C_MQTT = "#0072B2"        # Deep Blue (Proposed MQTT + Node-RED)
    C_MQTT_LIGHT = "#7FBCE0"  # Soft blue (MySQL stack for MQTT)
    C_DARK = "#222222"

    x = np.arange(len(TIER_KEYS))
    w = 0.34

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.3), dpi=300)
    fig.subplots_adjust(left=0.055, right=0.985, top=0.80, bottom=0.17, wspace=0.29)

    # ------------------------------------------------------------------
    # Panel (a): End-to-End Latency L (Mean bars + p50 & p95 markers)
    # ------------------------------------------------------------------
    ax = axes[0]
    http_mean = [data["http"][t]["l_mean"] for t in TIER_KEYS]
    mqtt_mean = [data["mqtt"][t]["l_mean"] for t in TIER_KEYS]
    http_p50  = [data["http"][t]["l_p50"]  for t in TIER_KEYS]
    mqtt_p50  = [data["mqtt"][t]["l_p50"]  for t in TIER_KEYS]
    http_p95  = [data["http"][t]["l_p95"]  for t in TIER_KEYS]
    mqtt_p95  = [data["mqtt"][t]["l_p95"]  for t in TIER_KEYS]

    ax.bar(x - w/2, http_mean, width=w, color=C_HTTP, alpha=0.82, edgecolor=C_DARK, linewidth=0.6, zorder=3)
    ax.bar(x + w/2, mqtt_mean, width=w, color=C_MQTT, alpha=0.82, edgecolor=C_DARK, linewidth=0.6, zorder=3)

    # Overlay p50 (white-filled circle) and p95 (dark triangle)
    ax.scatter(x - w/2, http_p50, s=34, marker="o", facecolor="white", edgecolor=C_DARK, linewidth=1.1, zorder=5)
    ax.scatter(x + w/2, mqtt_p50, s=34, marker="o", facecolor="white", edgecolor=C_DARK, linewidth=1.1, zorder=5)
    ax.scatter(x - w/2, http_p95, s=40, marker="^", facecolor=C_DARK, edgecolor="white", linewidth=0.4, zorder=6)
    ax.scatter(x + w/2, mqtt_p95, s=40, marker="^", facecolor=C_DARK, edgecolor="white", linewidth=0.4, zorder=6)

    ax.set_yscale("log")
    ax.set_ylim(2, 3500)
    ax.set_ylabel("End-to-End Latency $L$ (ms, log scale)")
    ax.set_title("(a) End-to-End Latency Distribution")
    ax.set_xticks(x)
    ax.set_xticklabels(TIERS)
    ax.grid(axis="y", which="major", linestyle="--", alpha=0.4, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Direct numeric callouts for Mean / p50
    for i in range(len(TIER_KEYS)):
        top_h = max(http_mean[i], http_p95[i])
        top_m = max(mqtt_mean[i], mqtt_p95[i])
        ax.text(x[i] - w/2, top_h * 1.24, f"{http_mean[i]:.1f}\n(p50:{http_p50[i]:.0f})",
                ha="center", va="bottom", fontsize=7.0, color=C_HTTP, fontweight="bold")
        ax.text(x[i] + w/2, top_m * 1.24, f"{mqtt_mean[i]:.1f}\n(p50:{mqtt_p50[i]:.0f})",
                ha="center", va="bottom", fontsize=7.0, color=C_MQTT, fontweight="bold")

    # Small marker legend inside panel (a)
    marker_handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white", markeredgecolor=C_DARK, markersize=5.5, label="p50 (Median)"),
        Line2D([0], [0], marker="^", color="none", markerfacecolor=C_DARK, markeredgecolor="white", markersize=6.0, label="p95"),
    ]
    ax.legend(handles=marker_handles, loc="lower right", frameon=True, framealpha=0.92, edgecolor="#CCCCCC")

    # ------------------------------------------------------------------
    # Panel (b): Sustained Throughput (Th) & Packet Loss (PL%)
    # ------------------------------------------------------------------
    ax = axes[1]
    http_th = [data["http"][t]["th"] for t in TIER_KEYS]
    mqtt_th = [data["mqtt"][t]["th"] for t in TIER_KEYS]
    http_pl = [data["http"][t]["pl"] for t in TIER_KEYS]
    mqtt_pl = [data["mqtt"][t]["pl"] for t in TIER_KEYS]

    ax.bar(x - w/2, http_th, width=w, color=C_HTTP, alpha=0.85, edgecolor=C_DARK, linewidth=0.6, zorder=3)
    ax.bar(x + w/2, mqtt_th, width=w, color=C_MQTT, alpha=0.85, edgecolor=C_DARK, linewidth=0.6, zorder=3)

    ax.set_ylim(0, 610)
    ax.set_ylabel("Sustained Throughput $Th$ (msg/s)")
    ax.set_title("(b) Throughput & Packet Loss ($PL\\%$)")
    ax.set_xticks(x)
    ax.set_xticklabels(TIERS)
    ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for i in range(len(TIER_KEYS)):
        h_lbl = f"{http_th[i]:.1f}\nPL: {http_pl[i]:.2f}%"
        m_lbl = f"{mqtt_th[i]:.1f}\nPL: {mqtt_pl[i]:.2f}%"
        h_box = dict(boxstyle="round,pad=0.22", facecolor="#FFF0E8", edgecolor=C_HTTP, lw=0.8) if http_pl[i] > 0 else None
        ax.text(x[i] - w/2, http_th[i] + 14, h_lbl, ha="center", va="bottom",
                fontsize=7.2, color=C_HTTP, fontweight="bold", bbox=h_box)
        ax.text(x[i] + w/2, mqtt_th[i] + 14, m_lbl, ha="center", va="bottom",
                fontsize=7.2, color=C_MQTT, fontweight="bold")

    # ------------------------------------------------------------------
    # Panel (c): Backend Compute Utilization (Laravel + MySQL Mean CPU %)
    # ------------------------------------------------------------------
    ax = axes[2]
    http_lar = np.array([data["http"][t]["laravel_cpu"] for t in TIER_KEYS])
    http_sql = np.array([data["http"][t]["mysql_cpu"]   for t in TIER_KEYS])
    mqtt_lar = np.array([data["mqtt"][t]["laravel_cpu"] for t in TIER_KEYS])
    mqtt_sql = np.array([data["mqtt"][t]["mysql_cpu"]   for t in TIER_KEYS])

    ax.bar(x - w/2, http_lar, width=w, color=C_HTTP, edgecolor=C_DARK, linewidth=0.6, zorder=3)
    ax.bar(x - w/2, http_sql, width=w, bottom=http_lar, color=C_HTTP_LIGHT, edgecolor=C_DARK, linewidth=0.6, hatch="///", zorder=3)
    ax.bar(x + w/2, mqtt_lar, width=w, color=C_MQTT, edgecolor=C_DARK, linewidth=0.6, zorder=3)
    ax.bar(x + w/2, mqtt_sql, width=w, bottom=mqtt_lar, color=C_MQTT_LIGHT, edgecolor=C_DARK, linewidth=0.6, hatch="///", zorder=3)

    ax.set_ylim(0, 495)
    ax.set_ylabel("Combined Mean CPU Utilization (%)")
    ax.set_title("(c) Backend Compute Load (Laravel + MySQL)")
    ax.set_xticks(x)
    ax.set_xticklabels(TIERS)
    ax.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for i in range(len(TIER_KEYS)):
        ht = http_lar[i] + http_sql[i]
        mt = mqtt_lar[i] + mqtt_sql[i]
        ax.text(x[i] - w/2, ht + 8, f"{ht:.1f}%", ha="center", va="bottom", fontsize=7.5, color=C_HTTP, fontweight="bold")
        ax.text(x[i] + w/2, mt + 8, f"{mt:.1f}%", ha="center", va="bottom", fontsize=7.5, color=C_MQTT, fontweight="bold")

    # Highlight 500-node CPU reduction ratio
    ratio_500 = (http_lar[2] + http_sql[2]) / (mqtt_lar[2] + mqtt_sql[2])
    ax.annotate(
        f"{ratio_500:.1f}× lower\nbackend CPU",
        xy=(x[2] + w/2, mqtt_lar[2] + mqtt_sql[2] + 32),
        xytext=(x[1] + 0.45, 290),
        ha="center", fontsize=7.8, fontweight="bold", color=C_MQTT,
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#EEF6FC", edgecolor=C_MQTT, lw=0.8),
        arrowprops=dict(arrowstyle="->", color=C_MQTT, lw=1.1, connectionstyle="arc3,rad=-0.18"),
    )

    # Panel (c) stack legend
    stack_handles = [
        Patch(facecolor="#777777", edgecolor=C_DARK, label="Laravel (PHP-FPM)"),
        Patch(facecolor="#DDDDDD", edgecolor=C_DARK, hatch="///", label="MySQL 8.0"),
    ]
    ax.legend(handles=stack_handles, loc="upper left", frameon=True, framealpha=0.92, edgecolor="#CCCCCC")

    # ------------------------------------------------------------------
    # Shared Top Legend
    # ------------------------------------------------------------------
    top_handles = [
        Patch(facecolor=C_HTTP, edgecolor=C_DARK, label="Direct HTTP Baseline (POST /api/v1/ingest/direct)"),
        Patch(facecolor=C_MQTT, edgecolor=C_DARK, label="Proposed MQTT QoS 0 + Node-RED Micro-Batching (1 s / 20 msgs)"),
    ]
    fig.legend(
        handles=top_handles, loc="upper center", ncol=2, frameon=True,
        bbox_to_anchor=(0.52, 0.975), fontsize=8.8, edgecolor="#CCCCCC"
    )

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=300)
    fig.savefig(OUT_PDF)
    plt.close(fig)
    print(f"[OK] Saved {OUT_PNG}")
    print(f"[OK] Saved {OUT_PDF}")


if __name__ == "__main__":
    plot_figure7(load_metrics())