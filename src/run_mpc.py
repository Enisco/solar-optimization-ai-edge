"""Milestone 4: main results, 4 scenarios x 4 strategies, test year 2025 (RQ2).

Run: python -m src.run_mpc   (about 3 minutes on 8 cores; needs the forecasters from
python -m src.run_forecasts and the weights chosen on 2024 in config.MPC_WEIGHTS)

Writes
- results/report_pack/tables/T3_annual_results.csv   table T3 (for the report)
- results/annual_results_2025.csv                    every metric, every run
- results/report_pack/figures/F2_dispatch_3day.png   F2
- results/report_pack/figures/F3_annual_cost.png     F3
- results/hourly/<scenario>_<strategy>.csv           hourly flows (not in git)
- results/mpc/solve_logs/<scenario>_<strategy>.csv   one row per MPC solve (not in git)
"""

from multiprocessing import Pool

import pandas as pd

from src import config, figures
from src.experiments import STRATEGIES, simulate
from src.metrics import add_savings, metrics_table

HOURLY_DIR = config.RESULTS_DIR / "hourly"
LOG_DIR = config.RESULTS_DIR / "mpc" / "solve_logs"
ALL_METRICS = config.RESULTS_DIR / "annual_results_2025.csv"
T3 = config.TABLES_DIR / "T3_annual_results.csv"
# F2: scenario shown, and how the 3-day window is picked (stated rule, not hand-picked).
F2_SCENARIO = "abuja_survey"
F2_DAYS = 3
F2_STRATEGIES = ["RB-LF", "MPC-F"]

T3_COLUMNS = [
    "cost_total_ngn",
    "cost_grid_ngn",
    "cost_fuel_ngn",
    "cost_wear_ngn",
    "saving_vs_rb_lf_pct",
    "saving_vs_rb_cc_pct",
    "saving_vs_rb_sbu_pct",
    "pf_saving_captured_pct",
    "unmet_critical_kwh",
    "unmet_critical_hours",
    "shed_noncritical_kwh",
    "penalty_shed_ngn",
    "penalty_start_ngn",
    "cost_plus_penalties_ngn",
    "gen_hours",
    "gen_starts",
    "gen_fallback_hours",
    "fuel_l",
    "gen_avg_loading_pct",
    "gen_low_load_hours_pct",
    "co2_kg",
    "grid_kwh",
    "battery_throughput_kwh",
    "battery_efc",
    "pv_curtailed_kwh",
    "renewable_fraction",
    "solve_ms_p50",
    "solve_ms_p95",
    "solve_ms_max",
    "solves_not_optimal",
    "fallbacks",
]
NOTE = (
    "Simulated, not measured. Test year 2025; MPC weights chosen on 2024. Cost = grid + fuel"
    " + battery wear; penalties reported separately. Outages synthetic. Solve times from the"
    " parallel run on the development laptop (edge benchmark: milestone 6)."
)


def run_job(job):
    """One scenario x strategy for the test year; saves hourly flows and the solve log."""
    scenario, strategy = job
    hourly, controller, metrics = simulate(scenario, strategy, config.TEST_YEAR)
    HOURLY_DIR.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(HOURLY_DIR / f"{scenario}_{strategy}.csv", index_label="time")
    if hasattr(controller, "log_frame"):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        controller.log_frame().to_csv(LOG_DIR / f"{scenario}_{strategy}.csv")
    return {"scenario": scenario, "strategy": strategy, **metrics}


def run_all():
    """All 16 runs, spread over the CPU cores (slowest jobs first)."""
    jobs = [(sc, st) for st in reversed(STRATEGIES) for sc in config.SCENARIOS]
    with Pool() as pool:
        rows = pool.map(run_job, jobs, chunksize=1)
    order = pd.MultiIndex.from_product([list(config.SCENARIOS), STRATEGIES])
    table = metrics_table(rows).reindex(order)
    table.index.names = ["scenario", "strategy"]
    return add_savings(table)


def read_hourly(scenario, strategy):
    path = HOURLY_DIR / f"{scenario}_{strategy}.csv"
    df = pd.read_csv(path, index_col="time", parse_dates=True)
    df.index = pd.to_datetime(df.index, utc=True).tz_convert(config.TIMEZONE)
    return df


def f2_window(hourly):
    """The F2_DAYS-day window (midnight to midnight) with the most RB-LF generator hours;
    the earliest one on a tie. Shows how the controllers differ when outages bite."""
    daily = hourly["gen_on"].resample("D").sum()
    total = daily.rolling(F2_DAYS).sum().shift(-(F2_DAYS - 1)).dropna()
    first_day = total.idxmax()
    return slice(first_day, first_day + pd.Timedelta(days=F2_DAYS) - pd.Timedelta(hours=1))


def make_figures(table):
    font = figures.set_style()
    print(f"Figure font: {font}")
    figures.annual_cost_figure(table, STRATEGIES)
    runs = {st: read_hourly(F2_SCENARIO, st) for st in F2_STRATEGIES}
    window = f2_window(runs["RB-LF"])
    figures.dispatch_figure(runs, window, F2_SCENARIO)
    print(f"F2 window ({F2_SCENARIO}): {window.start} to {window.stop}")


def write_t3(table):
    """Table T3: the report columns of the main results, plus the note."""
    t3 = table[T3_COLUMNS].copy()
    t3["note"] = NOTE
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    t3.to_csv(T3, float_format="%.4f")


def main():
    table = run_all()
    table.to_csv(ALL_METRICS)
    write_t3(table)
    show = [
        "cost_total_ngn",
        "saving_vs_rb_lf_pct",
        "pf_saving_captured_pct",
        "unmet_critical_kwh",
        "shed_noncritical_kwh",
        "gen_hours",
        "fuel_l",
        "fallbacks",
    ]
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(f"\nMain results, test year {config.TEST_YEAR} (simulated):")
        print(table[show].round(2).to_string())
    make_figures(table)
    print(f"\nWritten: {T3}, {ALL_METRICS}, figures in {config.REPORT_DIR / 'figures'}")


if __name__ == "__main__":
    main()
