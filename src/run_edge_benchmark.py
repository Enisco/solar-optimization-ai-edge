"""Milestone 6: edge benchmark for RQ4 (brief, section 6.7), test year 2025.

Run: python -m src.run_edge_benchmark   (about 40 minutes; needs the forecasters from
python -m src.run_forecasts and results/annual_results_2025.csv from python -m src.run_mpc)
     python -m src.run_edge_benchmark --docker-only   (only the container part, see below)

1. Laptop: every strategy x scenario for the whole 2025 test year, each in its own new
   process, one after the other (never two at once), with one thread for HiGHS and for
   numpy / scikit-learn. MPC-F forecasts with the hourly forecaster API, as a device would.
2. Container: if Docker is running, MPC-F on a two-week window in
   `docker run --cpus=1 --memory=1g python:3.13-slim` (arm64), plus the same window on
   the laptop for comparison. If Docker is not running this is skipped and T5 says so.

Writes
- results/report_pack/tables/T5_compute_benchmark.csv   table T5 (for the report)
- results/report_pack/figures/F5_tradeoffs.png          figure F5 (for the report)
- results/edge/lines_of_code.csv, results/edge/machine.json, results/edge/docker_status.json
- results/edge/runs/*.json (one summary per run), results/edge/timing/*.csv (per hour)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from importlib import metadata

import numpy as np
import pandas as pd

from src import config, figures
from src.edge_benchmark import (
    PACKAGES,
    RUNS_DIR,
    controller_code_lines,
    lines_of_code_table,
    machine_info,
    model_file_kb,
    single_thread_env,
)
from src.experiments import STRATEGIES

EDGE = config.EDGE_BENCHMARK
DOCKER = EDGE["docker"]
T5 = config.TABLES_DIR / "T5_compute_benchmark.csv"
MAIN_RESULTS = config.RESULTS_DIR / "annual_results_2025.csv"
LOC_CSV = EDGE["dir"] / "lines_of_code.csv"
MACHINE_JSON = EDGE["dir"] / "machine.json"
DOCKER_STATUS = EDGE["dir"] / "docker_status.json"

T5_COLUMNS = [
    "label",
    "environment",
    "scenario",
    "strategy",
    "period_start",
    "hours",
    "decide_ms_p50",
    "decide_ms_p95",
    "decide_ms_max",
    "forecast_ms_p50",
    "forecast_ms_p95",
    "forecast_ms_max",
    "solve_ms_p50",
    "solve_ms_p95",
    "solve_ms_max",
    "first_decide_ms",
    "setup_ms",
    "solves",
    "solver_status",
    "solves_not_optimal",
    "solves_at_time_limit",
    "fallbacks",
    "mip_gap_p50",
    "mip_gap_max",
    "rss_after_imports_mb",
    "rss_peak_mb",
    "max_rss_os_mb",
    "library_threads",
    "solver_threads",
    "model_files_kb",
    "controller_code_lines",
    "wall_s",
    "cost_total_ngn",
    "cost_diff_vs_t3_ngn",
    "cost_plus_penalties_ngn",
    "unmet_critical_kwh",
    "shed_noncritical_kwh",
    "gen_hours",
    "note",
]
NOTE = (
    "Simulated plant; compute measured on the development laptop (not a Raspberry Pi), one"
    " process at a time, 1 thread. decide = whole hourly decision (forecast + MILP update +"
    " solve); memory = whole Python process incl. simulator and 5 years of inputs."
)


# ---------------------------------------------------------------------------
# Running the workers
# ---------------------------------------------------------------------------
def run_worker(scenario, strategy, label="laptop", start=None, hours=None):
    """One benchmark run in a new Python process with the single-thread environment."""
    cmd = [sys.executable, "-m", "src.edge_benchmark", "--scenario", scenario]
    cmd += ["--strategy", strategy, "--label", label]
    if start is not None:
        cmd += ["--start", start, "--hours", str(hours)]
    env = {**os.environ, **single_thread_env()}
    subprocess.run(cmd, check=True, cwd=config.ROOT, env=env, stdout=subprocess.DEVNULL)


def run_laptop():
    """Every strategy x scenario for the whole test year, one process at a time."""
    for scenario in config.SCENARIOS:
        for strategy in STRATEGIES:
            start = time.perf_counter()
            run_worker(scenario, strategy)
            print(f"  laptop {scenario} {strategy}: {time.perf_counter() - start:.0f} s")


# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------
def docker_status():
    """(running, message): is the docker command there and its daemon answering?"""
    if shutil.which("docker") is None:
        return False, "Docker is not installed on this machine"
    out = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True
    )
    if out.returncode != 0:
        first = (out.stderr.strip().splitlines() or ["no answer"])[0]
        return False, f"Docker is installed but its daemon is not running ({first})"
    return True, f"Docker server {out.stdout.strip()}"


def pinned_packages():
    """The laptop's versions of the packages the worker needs, for pip in the container
    (the joblib models must be read by the same scikit-learn version)."""
    return [f"{name}=={metadata.version(name)}" for name in PACKAGES]


def docker_command():
    """The `docker run` command of the two-week container benchmark (brief 6.7)."""
    worker = (
        f"python -m src.edge_benchmark --scenario {DOCKER['scenario']}"
        f" --strategy {DOCKER['strategy']} --label docker"
        f" --start '{DOCKER['start']}' --hours {DOCKER['hours']}"
    )
    install = "pip install --quiet --root-user-action=ignore " + " ".join(pinned_packages())
    env = [arg for k, v in single_thread_env().items() for arg in ("-e", f"{k}={v}")]
    return [
        "docker", "run", "--rm", "--platform", DOCKER["platform"],
        f"--cpus={DOCKER['cpus']}", f"--memory={DOCKER['memory']}", *env,
        "-v", f"{config.ROOT}:/work", "-w", "/work", DOCKER["image"],
        "sh", "-c", f"{install} && {worker}",
    ]  # fmt: skip


def run_docker_part():
    """Container run + the same window on the laptop, if Docker is running."""
    running, message = docker_status()
    status = {"ran": False, "message": message, "command": " ".join(docker_command())}
    if running:
        args = (DOCKER["scenario"], DOCKER["strategy"])
        run_worker(*args, label="laptop_window", start=DOCKER["start"], hours=DOCKER["hours"])
        subprocess.run(docker_command(), check=True, cwd=config.ROOT)
        status["ran"] = True
    EDGE["dir"].mkdir(parents=True, exist_ok=True)
    DOCKER_STATUS.write_text(json.dumps(status, indent=2))
    print(f"Docker: {message}; container run {'done' if running else 'SKIPPED'}")
    return status


# ---------------------------------------------------------------------------
# T5
# ---------------------------------------------------------------------------
def environment_label(summary):
    m = summary["machine"]
    if summary["label"] == "docker":
        return (
            f"Docker {DOCKER['image']} ({m['machine']}, {m['os']}), --cpus={DOCKER['cpus']}"
            f" --memory={DOCKER['memory']}, on the development laptop"
        )
    return f"laptop: {m['cpu']}, {m['logical_cpus']} cores, {m['memory_gb']:.0f} GB, {m['os']}"


def load_summaries():
    return [json.loads(p.read_text()) for p in sorted(RUNS_DIR.glob("*.json"))]


def t3_costs():
    """Operating cost of each scenario x strategy in the main 2025 runs (T3)."""
    main = pd.read_csv(MAIN_RESULTS, index_col=[0, 1])
    return main["cost_total_ngn"]


def t5_rows(summaries, loc_table, t3_cost):
    rows = []
    for s in summaries:
        row = {k: v for k, v in s.items() if k != "machine"}
        row["environment"] = environment_label(s)
        row["controller_code_lines"] = controller_code_lines(s["strategy"], loc_table)
        if s["strategy"] == "MPC-F":
            row["model_files_kb"] = model_file_kb(s["scenario"])
        if s["label"] == "laptop":  # whole year: must equal the main run
            main_cost = t3_cost[(s["scenario"], s["strategy"])]
            row["cost_diff_vs_t3_ngn"] = s["cost_total_ngn"] - main_cost
        rows.append(row)
    return rows


def skipped_docker_row(status):
    return {
        "label": "docker",
        "environment": f"Docker {DOCKER['image']} ({DOCKER['platform']}), --cpus="
        f"{DOCKER['cpus']} --memory={DOCKER['memory']}",
        "scenario": DOCKER["scenario"],
        "strategy": DOCKER["strategy"],
        "period_start": DOCKER["start"],
        "hours": DOCKER["hours"],
        "note": f"NOT RUN: {status['message']}. No container numbers were measured.",
    }


def build_t5(status):
    loc_table = lines_of_code_table()
    loc_table.to_csv(LOC_CSV, index=False)
    rows = t5_rows(load_summaries(), loc_table, t3_costs())
    if not status["ran"]:
        rows.append(skipped_docker_row(status))
    t5 = pd.DataFrame(rows)
    t5["note"] = t5.get("note", pd.Series(index=t5.index, dtype=object)).fillna(NOTE)
    label_order = {"laptop": 0, "laptop_window": 1, "docker": 2}
    t5["_label"] = t5["label"].map(label_order)
    t5["_scenario"] = t5["scenario"].map({s: i for i, s in enumerate(config.SCENARIOS)})
    t5["_strategy"] = t5["strategy"].map({s: i for i, s in enumerate(STRATEGIES)})
    t5 = t5.sort_values(["_label", "_scenario", "_strategy"]).reindex(columns=T5_COLUMNS)
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    t5.to_csv(T5, index=False, float_format="%.4f")
    return t5


def print_summary(t5):
    show = ["label", "scenario", "strategy", "decide_ms_p50", "decide_ms_p95", "decide_ms_max",
            "forecast_ms_p50", "solve_ms_p95", "rss_peak_mb", "max_rss_os_mb", "fallbacks",
            "cost_diff_vs_t3_ngn"]  # fmt: skip
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(t5[show].round(3).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description="Edge benchmark (milestone 6).")
    parser.add_argument("--docker-only", action="store_true", help="skip the laptop runs")
    args = parser.parse_args()
    EDGE["dir"].mkdir(parents=True, exist_ok=True)
    MACHINE_JSON.write_text(json.dumps(machine_info(), indent=2))
    if not args.docker_only:
        print("Laptop runs (one process at a time, 1 thread):")
        run_laptop()
    status = run_docker_part()
    t5 = build_t5(status)
    print_summary(t5)
    font = figures.set_style()
    laptop = t5[t5["label"] == "laptop"]
    if not np.isfinite(laptop["decide_ms_p50"]).all():
        raise RuntimeError("missing laptop runs: run without --docker-only first")
    figures.tradeoff_figure(laptop, STRATEGIES)
    print(f"Figure font: {font}\nWritten: {T5}, F5, {LOC_CSV}, {MACHINE_JSON}")


if __name__ == "__main__":
    main()
