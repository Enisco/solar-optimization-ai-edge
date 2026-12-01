"""Edge benchmark (brief, section 6.7; milestone 6, RQ4): how much computer the controller needs.

One benchmark run = one strategy on one scenario through the shared plant simulator, in a
fresh process with one thread. Per hour it records how long the controller took to decide,
and for the MPC also the forecast time, the solve time, the solver status and MIP gap, and
the process memory (psutil RSS). MPC-F forecasts with the hourly forecaster API
(mpc.LiveForecastHorizon), as a device would: one forecast call per hour, timed.

The memory figure is the whole Python process (controller + forecaster + the simulator
and the five years of input data around it), so it is an upper bound for the controller.

Worker mode (used by run_edge_benchmark, also inside the Docker container):
    python -m src.edge_benchmark --scenario abuja_survey --strategy MPC-F \
        --label docker --start "2025-07-01 00:00" --hours 336
"""

import argparse
import json
import os
import resource
import sys
import time
from collections import Counter
from importlib import metadata

import numpy as np
import pandas as pd
import psutil

from src import config

EDGE = config.EDGE_BENCHMARK
RUNS_DIR = EDGE["dir"] / "runs"  # one JSON summary per run
TIMING_DIR = EDGE["dir"] / "timing"  # one CSV per run, one row per hour
MB = 1024 * 1024
# Packages whose versions are recorded (and pinned in the container).
PACKAGES = ["numpy", "pandas", "scikit-learn", "scipy", "joblib", "threadpoolctl", "pyomo",
            "highspy", "psutil"]  # fmt: skip
# Source files a device would need for each strategy (for lines of code). The plant
# simulator is not on the list: on a device the real plant replaces it.
CONTROLLER_FILES = {
    "RB-LF": ["rule_based.py", "config.py"],
    "RB-CC": ["rule_based.py", "config.py"],
    "RB-SBU": ["rule_based.py", "config.py"],
    "MPC-F": ["mpc.py", "forecasting.py", "forecast_features.py", "rule_based.py", "config.py"],
    "MPC-PF": ["mpc.py", "rule_based.py", "config.py"],
}


# ---------------------------------------------------------------------------
# Threads and memory
# ---------------------------------------------------------------------------
def single_thread_env():
    """Environment variables that cap numpy / scikit-learn thread pools at one thread.
    They must be set before those libraries are imported (i.e. in a new process)."""
    return {name: str(EDGE["threads"]) for name in EDGE["thread_env"]}


def rss_mb():
    """Resident memory of this process now (psutil), MB."""
    return psutil.Process().memory_info().rss / MB


def max_rss_mb():
    """Highest resident memory of this process so far, as kept by the operating system.
    getrusage reports bytes on macOS and kilobytes on Linux."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / MB if sys.platform == "darwin" else peak / 1024


def library_threads():
    """Largest thread count of any numpy / scikit-learn thread pool (should be 1)."""
    from threadpoolctl import threadpool_info

    pools = threadpool_info()
    return max((p["num_threads"] for p in pools), default=1)


# ---------------------------------------------------------------------------
# Timing wrapper
# ---------------------------------------------------------------------------
class TimedController:
    """Wraps any controller: times each decide() call and samples the process memory."""

    def __init__(self, controller):
        self.controller = controller
        self.name = controller.name
        self.decide_s = []
        self.rss_mb = []

    def decide(self, obs):
        start = time.perf_counter()
        setpoints = self.controller.decide(obs)
        self.decide_s.append(time.perf_counter() - start)
        self.rss_mb.append(rss_mb())
        return setpoints


def timing_frame(timed, period_index, source=None):
    """One row per hour: decision time, memory and, for the MPC, the solver log and the
    forecast time (ms)."""
    frame = pd.DataFrame(
        {"decide_ms": 1000 * np.array(timed.decide_s), "rss_mb": timed.rss_mb},
        index=period_index,
    )
    log = getattr(timed.controller, "log", None)
    if log:
        solves = pd.DataFrame(log).set_index("time")
        frame["solve_ms"] = 1000 * solves["solve_s"].to_numpy()
        for name in ("status", "optimal", "gap", "fallback"):
            frame[name] = solves[name].to_numpy()
    if source is not None and hasattr(source, "forecast_s"):
        frame["forecast_ms"] = 1000 * np.array(source.forecast_s)
    return frame


def percentiles(values, prefix):
    """p50, p95 and max of a series of times (ms)."""
    v = np.asarray(values, dtype=float)
    return {
        f"{prefix}_p50": float(np.percentile(v, 50)),
        f"{prefix}_p95": float(np.percentile(v, 95)),
        f"{prefix}_max": float(v.max()),
    }


def solver_summary(frame):
    """Solver status counts, MIP gaps, time-limit hits and fallbacks of an MPC run."""
    if "solve_ms" not in frame:
        return {}
    gaps = frame["gap"].astype(float)
    statuses = Counter(frame["status"])
    limit_ms = 1000 * config.MPC["solver"]["time_limit_s"]
    return {
        **percentiles(frame["solve_ms"], "solve_ms"),
        "solves": len(frame),
        "solver_status": "; ".join(f"{s}: {n}" for s, n in sorted(statuses.items())),
        "solves_not_optimal": int((~frame["optimal"].astype(bool)).sum()),
        "solves_at_time_limit": int((frame["solve_ms"] >= limit_ms).sum()),
        "fallbacks": int(frame["fallback"].sum()),
        "mip_gap_p50": float(gaps.median()) if gaps.notna().any() else np.nan,
        "mip_gap_max": float(gaps.max()) if gaps.notna().any() else np.nan,
    }


# ---------------------------------------------------------------------------
# Code and model size
# ---------------------------------------------------------------------------
def code_lines(path):
    """(all lines, code lines) of a Python file. Code lines: not blank and not a comment
    line; docstrings count as code."""
    lines = path.read_text().splitlines()
    code = [ln for ln in lines if ln.strip() and not ln.strip().startswith("#")]
    return len(lines), len(code)


def lines_of_code_table():
    """Lines of every module in src/, with a column per strategy marking the files a
    device running that strategy needs."""
    rows = []
    for path in sorted((config.ROOT / "src").glob("*.py")):
        total, code = code_lines(path)
        row = {"file": f"src/{path.name}", "lines": total, "code_lines": code}
        for strategy, files in CONTROLLER_FILES.items():
            row[f"needed_by_{strategy}"] = path.name in files
        rows.append(row)
    return pd.DataFrame(rows)


def controller_code_lines(strategy, loc_table):
    """Code lines of the files the strategy needs (CONTROLLER_FILES)."""
    return int(loc_table.loc[loc_table[f"needed_by_{strategy}"], "code_lines"].sum())


def model_file_kb(scenario):
    """Size (kB) of the three joblib files MPC-F loads for a scenario: PV, load, grid."""
    from src.forecasting import model_path

    site = config.SCENARIOS[scenario]["site"]
    paths = [
        model_path("solar", site, "final"),
        model_path("load", site, "final"),
        model_path("grid", scenario, "final"),
    ]
    return sum(p.stat().st_size for p in paths) / 1024


# ---------------------------------------------------------------------------
# Machine
# ---------------------------------------------------------------------------
def cpu_name():
    """CPU model: sysctl on macOS, /proc/cpuinfo on Linux, else the platform string."""
    import platform
    import subprocess

    if sys.platform == "darwin":
        out = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
        )
        return out.stdout.strip() or platform.processor()
    return platform.machine()


def machine_info():
    """Machine and software versions of the benchmark run."""
    import platform

    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "not installed"
    return {
        "cpu": cpu_name(),
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "memory_gb": psutil.virtual_memory().total / 1024**3,
        "os": platform.platform(),
        "python": platform.python_version(),
        "packages": versions,
    }


# ---------------------------------------------------------------------------
# One benchmark run
# ---------------------------------------------------------------------------
def benchmark_period(all_inputs, start=None, hours=None):
    """The hours to simulate: the whole test year, or `hours` hours from `start`."""
    period = all_inputs[all_inputs.index.year == config.TEST_YEAR]
    if start is None:
        return period
    first = period.index.get_loc(pd.Timestamp(start, tz=config.TIMEZONE))
    return period.iloc[first : first + hours]


def benchmark_controller(strategy, scenario, period, all_inputs, plant, prices):
    """The controller to time, and its horizon source (MPC-F only, for forecast times).

    MPC-F gets the live hourly forecaster; the other strategies are built exactly as in
    the main runs (experiments.make_controller).
    """
    from src.experiments import chosen_weights, make_controller
    from src.forecasting import load_forecaster
    from src.mpc import LiveForecastHorizon, MPCController

    if strategy != "MPC-F":
        controller = make_controller(
            strategy, scenario, config.TEST_YEAR, period, all_inputs, plant, prices
        )
        return controller, None
    source = LiveForecastHorizon(load_forecaster(scenario, "final"), all_inputs, period.index)
    weights = chosen_weights(scenario, strategy)
    return MPCController(strategy, plant, prices, weights, source), source


def benchmark_run(scenario, strategy, label="laptop", start=None, hours=None):
    """Run and time one strategy; saves the hourly timing CSV and a JSON summary.

    Returns the summary dict. Call it in a fresh process with single_thread_env() set
    (run_edge_benchmark does that) so the memory and thread figures are clean.
    """
    from threadpoolctl import threadpool_limits

    from src.experiments import penalised_cost
    from src.inputs import load_scenario, scenario_prices
    from src.metrics import annual_metrics
    from src.simulator import check_run, reference_plant, run

    wall_start = time.perf_counter()
    with threadpool_limits(limits=EDGE["threads"]):
        rss_imports = rss_mb()
        all_inputs = load_scenario(scenario)
        period = benchmark_period(all_inputs, start, hours)
        plant, prices = reference_plant(), scenario_prices(scenario)
        load_start = time.perf_counter()
        controller, source = benchmark_controller(
            strategy, scenario, period, all_inputs, plant, prices
        )
        setup_s = time.perf_counter() - load_start
        rss_setup = rss_mb()
        timed = TimedController(controller)
        hourly = run(plant, timed, period)
        threads = library_threads()
    check_run(plant, hourly)
    metrics = annual_metrics(hourly, plant, prices)
    frame = timing_frame(timed, period.index, source)
    run_name = f"{label}_{scenario}_{strategy}"
    TIMING_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(TIMING_DIR / f"{run_name}.csv", index_label="time")
    summary = {
        "label": label,
        "scenario": scenario,
        "strategy": strategy,
        "period_start": str(period.index[0]),
        "hours": len(period),
        **percentiles(frame["decide_ms"], "decide_ms"),
        "first_decide_ms": float(frame["decide_ms"].iloc[0]),  # includes building the MILP
        "setup_ms": 1000 * setup_s,  # load forecaster files / build controller
        **solver_summary(frame),
        "rss_after_imports_mb": rss_imports,
        "rss_after_setup_mb": rss_setup,
        "rss_peak_mb": max(frame["rss_mb"].max(), rss_setup),
        "max_rss_os_mb": max_rss_mb(),
        "library_threads": threads,
        "solver_threads": config.MPC["solver"]["threads"],
        "wall_s": time.perf_counter() - wall_start,
        "cost_total_ngn": metrics["cost_total_ngn"],
        "cost_plus_penalties_ngn": penalised_cost(metrics),
        "unmet_critical_kwh": metrics["unmet_critical_kwh"],
        "shed_noncritical_kwh": metrics["shed_noncritical_kwh"],
        "gen_hours": metrics["gen_hours"],
        "machine": machine_info(),
    }
    if "forecast_ms" in frame:
        summary.update(percentiles(frame["forecast_ms"], "forecast_ms"))
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    (RUNS_DIR / f"{run_name}.json").write_text(json.dumps(summary, indent=2, default=float))
    return summary


def main():
    parser = argparse.ArgumentParser(description="One edge-benchmark run (worker mode).")
    parser.add_argument("--scenario", required=True, choices=list(config.SCENARIOS))
    parser.add_argument("--strategy", required=True, choices=list(CONTROLLER_FILES))
    parser.add_argument("--label", default="laptop")
    parser.add_argument("--start", default=None, help="first hour, e.g. '2025-07-01 00:00'")
    parser.add_argument("--hours", type=int, default=None)
    args = parser.parse_args()
    summary = benchmark_run(args.scenario, args.strategy, args.label, args.start, args.hours)
    print(json.dumps({k: v for k, v in summary.items() if k != "machine"}, default=float))


if __name__ == "__main__":
    main()
