"""Milestone 2: run the rule-based baselines for the test year on every scenario.

Run: python -m src.run_baselines   (needs data/processed/, from python -m src.build_inputs)

Writes
- results/annual_baselines.csv          scenario x strategy, section-8 metrics
- results/hourly/<scenario>_<strategy>.csv  hourly flows (not in git; for checking/plots)
- results/report_pack/tables/T3b_sbu_setting_check_2024.csv  RB-SBU at other
  program-12 settings, 2024 only (table T3b, supporting)
"""

from itertools import product

import pandas as pd

from src import config
from src.inputs import load_scenario, scenario_prices
from src.metrics import add_savings, annual_metrics, metrics_table, saving_pct
from src.rule_based import STRATEGIES, LoadFollowing, SolarBatteryFirst, make_rule
from src.simulator import check_run, reference_plant, run

HOURLY_DIR = config.RESULTS_DIR / "hourly"
OUTPUT = config.RESULTS_DIR / "annual_baselines.csv"
SBU_CHECK = config.TABLES_DIR / "T3b_sbu_setting_check_2024.csv"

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
    hourly = run(plant, make_rule(strategy, plant), inputs)
    check_run(plant, hourly)
    HOURLY_DIR.mkdir(parents=True, exist_ok=True)
    hourly.to_csv(HOURLY_DIR / f"{scenario}_{strategy}.csv", index_label="time")
    metrics = annual_metrics(hourly, plant, scenario_prices(scenario))
    return {"scenario": scenario, "strategy": strategy, **metrics}


def sbu_setting_check(plant):
    """RB-SBU cost at each program-12 setting of config.SBU and both charger priorities
    (program 14), on 2024 (never 2025), next to RB-LF: is the main result an artefact of
    the manual's default of 50 % or of the "Only Solar" assumption?"""
    year = config.VALIDATION_YEAR
    rows = []
    for scenario in config.SCENARIOS:
        inputs, prices = load_scenario(scenario, year), scenario_prices(scenario)
        lf = annual_metrics(run(plant, LoadFollowing(), inputs), plant, prices)
        for grid_charging, soc in product([False, True], config.SBU["check_back_to_grid_socs"]):
            rule = SolarBatteryFirst(plant, back_to_grid_soc=soc, grid_charging=grid_charging)
            hourly = run(plant, rule, inputs)
            check_run(plant, hourly)
            m = annual_metrics(hourly, plant, prices)
            main = (soc == config.SBU["back_to_grid_soc"]
                    and grid_charging == config.SBU["grid_charging"])  # fmt: skip
            rows.append({
                "scenario": scenario,
                "year": year,
                "charger_priority": "Solar first" if grid_charging else "Only Solar",
                "back_to_grid_soc": soc,
                "is_main_setting": main,
                "rb_sbu_cost_ngn": m["cost_total_ngn"],
                "rb_sbu_gen_hours": m["gen_hours"],
                "rb_sbu_unmet_critical_kwh": m["unmet_critical_kwh"],
                "rb_lf_cost_ngn": lf["cost_total_ngn"],
                "rb_sbu_saving_vs_rb_lf_pct": saving_pct(m["cost_total_ngn"], lf["cost_total_ngn"]),
            })  # fmt: skip
    return pd.DataFrame(rows)


def main():
    plant = reference_plant()
    rows = [run_one(sc, st, plant) for sc in config.SCENARIOS for st in STRATEGIES]
    table = add_savings(metrics_table(rows))
    table.to_csv(OUTPUT)
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(f"\nRule-based baselines, test year {config.TEST_YEAR} (simulated):")
        print(table[SHOW].round(2).to_string())
    check = sbu_setting_check(plant)
    check.to_csv(SBU_CHECK, index=False, float_format="%.4f")
    print(f"\nRB-SBU program-12 setting check, {config.VALIDATION_YEAR} (cost, NGN/yr):")
    by_setting = check.pivot(
        index="scenario", columns=["charger_priority", "back_to_grid_soc"], values="rb_sbu_cost_ngn"
    )
    rb_lf = check.groupby("scenario")["rb_lf_cost_ngn"].first()
    print(by_setting.join(rb_lf).round(0).to_string())
    print(f"\nWritten: {OUTPUT}, {SBU_CHECK}")


if __name__ == "__main__":
    main()
