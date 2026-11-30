"""Milestone 2: run the two rule-based baselines for the test year on every scenario.

Run: python -m src.run_baselines   (needs data/processed/, from python -m src.build_inputs)

Writes
- results/annual_baselines.csv          scenario x strategy, section-8 metrics
- results/hourly/<scenario>_<strategy>.csv  hourly flows (not in git; for checking/plots)
"""

import pandas as pd

from src import config
from src.inputs import load_scenario, scenario_prices
from src.metrics import add_savings, annual_metrics, metrics_table
from src.rule_based import STRATEGIES
from src.simulator import check_run, reference_plant, run

HOURLY_DIR = config.RESULTS_DIR / "hourly"
OUTPUT = config.RESULTS_DIR / "annual_baselines.csv"

# Columns printed to the screen (the CSV has all of them).
SHOW = [
    "cost_total_ngn",
    "cost_grid_ngn",
    "cost_fuel_ngn",
    "cost_wear_ngn",
    "saving_vs_rb_lf_pct",
    "unmet_critical_kwh",
    "gen_hours",
    "gen_starts",
    "fuel_l",
    "gen_avg_loading_pct",
    "grid_kwh",
    "battery_efc",
    "renewable_fraction",
]


def run_one(scenario, strategy, plant):
    """Simulate one scenario with one rule-based strategy for the test year."""
    inputs = load_scenario(scenario, config.TEST_YEAR)
    hourly = run(plant, STRATEGIES[strategy](), inputs)
    check_run(plant, hourly)
    HOURLY_DIR.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(HOURLY_DIR / f"{scenario}_{strategy}.csv", index_label="time")
    metrics = annual_metrics(hourly, plant, scenario_prices(scenario))
    return {"scenario": scenario, "strategy": strategy, **metrics}


def main():
    plant = reference_plant()
    rows = [run_one(sc, st, plant) for sc in config.SCENARIOS for st in STRATEGIES]
    table = add_savings(metrics_table(rows), references=("RB-LF", "RB-CC"))
    table.to_csv(OUTPUT)
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(f"\nRule-based baselines, test year {config.TEST_YEAR} (simulated):")
        print(table[SHOW].round(2).to_string())
    print(f"\nWritten: {OUTPUT}")


if __name__ == "__main__":
    main()
