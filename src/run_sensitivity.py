"""Milestone 5: sensitivity analysis for RQ3 (brief, section 7), test year 2025.

Run: python -m src.run_sensitivity   (about 35 minutes on 8 cores; needs the forecasters
from python -m src.run_forecasts)

One factor at a time on the two representative scenarios of config.SENSITIVITY, whole
2025 test year, the same simulator and the same 2024-chosen MPC weights as the main
results. See src/sensitivity.py for what each variant changes.

Writes
- results/report_pack/tables/T4_sensitivity.csv    table T4 (for the report)
- results/report_pack/figures/F4_sensitivity.png   figure F4 (for the report)
- results/sensitivity/sensitivity_runs.csv         every metric of every run
"""

from multiprocessing import Pool

import numpy as np
import pandas as pd

from src import config, figures
from src.metrics import saving_pct
from src.sensitivity import (
    REFERENCE,
    WORLD_FACTORS,
    all_variants,
    reference_label,
    run_variant,
)

OUTPUT_DIR = config.RESULTS_DIR / "sensitivity"
RUNS = OUTPUT_DIR / "sensitivity_runs.csv"
T4 = config.TABLES_DIR / "T4_sensitivity.csv"
MAIN_RESULTS = config.RESULTS_DIR / "annual_results_2025.csv"
# Order of the factor blocks in T4 and F4.
FACTORS = [*WORLD_FACTORS, "forecast_quality", "outage_model_mismatch"]
REFERENCE_LABELS = {
    "forecast_quality": "ML forecasts (reference)",
    "outage_model_mismatch": "none (reference parameters)",
}
NOTE = (
    "Simulated, not measured. Test year 2025, one factor at a time, all else at reference;"
    " MPC weights chosen on 2024 for the scenario (not re-tuned). Cost = grid + fuel +"
    " battery wear. Outages synthetic. RB-LF, RB-CC, RB-SBU and MPC-PF do not use forecasts,"
    " so forecast-quality and mismatch rows share their runs with the matching set-up."
)


# ---------------------------------------------------------------------------
# Jobs: every (scenario, variant, strategy) run, without duplicates
# ---------------------------------------------------------------------------
def job_key(scenario, variant, strategy):
    """Runs that cannot differ share a key: only MPC-F depends on the forecaster."""
    if strategy == "MPC-F":
        return (scenario, variant, strategy)
    return (scenario, variant.world(), strategy)


def all_jobs():
    """Unique jobs, slowest strategies first (better use of the CPU cores)."""
    jobs = {}
    for scenario in config.SENSITIVITY["scenarios"]:
        for variant in all_variants(scenario):
            for strategy in variant.strategies:
                jobs.setdefault(job_key(scenario, variant, strategy), (scenario, variant, strategy))
    speed = {"MPC-PF": 0, "MPC-F": 1, "RB-CC": 2, "RB-SBU": 3, "RB-LF": 4}
    return sorted(jobs.values(), key=lambda job: speed[job[2]])


def run_job(job):
    scenario, variant, strategy = job
    metrics = run_variant(scenario, variant, strategy)
    return {
        "scenario": scenario,
        "factor": variant.factor,
        "level": variant.level,
        "strategy": strategy,
        "grid_forecaster": variant.grid_forecaster,
        **metrics,
    }, job


# ---------------------------------------------------------------------------
# Table T4: one row per scenario x factor x level
# ---------------------------------------------------------------------------
def forecaster_label(variant):
    """Which forecasts MPC-F used in this row."""
    if variant.forecast_noise is not None:
        grid = "actual grid" if variant.perfect_grid_forecast else "Markov grid forecast"
        return f"actual PV and load + noise ({100 * variant.forecast_noise:g} %), {grid}"
    if variant.changes_grid():
        if variant.grid_forecaster == "reference":
            return "ML; grid model fitted on the reference outage series (mismatch)"
        return "ML; grid model refitted on 2021-2024 of the new series"
    if variant.fridge_use_factor is not None:
        return "ML; load models refitted on 2021-2024 of the new load"
    if variant.pv_kwp is not None:
        return "ML; PV forecast scaled by kWp / 2.2"
    return "ML (milestone 3, fitted 2021-2024)"


def t4_row(scenario, factor, level, variant, results):
    """Costs of every strategy in one variant and what MPC-F achieved."""
    rules_and_bound = ("RB-LF", "RB-CC", "RB-SBU", "MPC-PF")
    world = {st: results[job_key(scenario, variant, st)] for st in rules_and_bound}
    mpc = results[job_key(scenario, variant, "MPC-F")]
    lf, cc, sbu, pf = world["RB-LF"], world["RB-CC"], world["RB-SBU"], world["MPC-PF"]
    possible = lf["cost_total_ngn"] - pf["cost_total_ngn"]
    captured = lf["cost_total_ngn"] - mpc["cost_total_ngn"]
    return {
        "scenario": scenario,
        "factor": factor,
        "level": level,
        "is_reference": variant == REFERENCE,
        "mpc_f_forecasts": forecaster_label(variant),
        "test_grid_h_per_day": lf["test_grid_h_per_day"],
        "test_mean_outage_h": lf["test_mean_outage_h"],
        "test_load_kwh_day": lf["test_load_kwh_day"],
        "test_pv_kwh_day": lf["test_pv_kwh_day"],
        "forecast_pv_nmae_pct": mpc.get("forecast_pv_nmae_pct", np.nan),
        "forecast_load_nmae_pct": mpc.get("forecast_load_nmae_pct", np.nan),
        "rb_lf_cost_ngn": lf["cost_total_ngn"],
        "rb_cc_cost_ngn": cc["cost_total_ngn"],
        "rb_sbu_cost_ngn": sbu["cost_total_ngn"],
        "mpc_f_cost_ngn": mpc["cost_total_ngn"],
        "mpc_pf_cost_ngn": pf["cost_total_ngn"],
        "mpc_f_saving_vs_rb_lf_pct": saving_pct(mpc["cost_total_ngn"], lf["cost_total_ngn"]),
        "mpc_f_saving_vs_rb_cc_pct": saving_pct(mpc["cost_total_ngn"], cc["cost_total_ngn"]),
        "mpc_f_saving_vs_rb_sbu_pct": saving_pct(mpc["cost_total_ngn"], sbu["cost_total_ngn"]),
        "mpc_f_saving_vs_rb_lf_with_penalties_pct": saving_pct(
            mpc["cost_plus_penalties_ngn"], lf["cost_plus_penalties_ngn"]
        ),
        "mpc_pf_saving_vs_rb_lf_pct": saving_pct(pf["cost_total_ngn"], lf["cost_total_ngn"]),
        "pf_saving_captured_pct": 100 * captured / possible if possible > 0 else np.nan,
        "rb_lf_unmet_critical_kwh": lf["unmet_critical_kwh"],
        "mpc_f_unmet_critical_kwh": mpc["unmet_critical_kwh"],
        "mpc_f_unmet_critical_hours": mpc["unmet_critical_hours"],
        "mpc_f_shed_noncritical_kwh": mpc["shed_noncritical_kwh"],
        "rb_lf_gen_hours": lf["gen_hours"],
        "mpc_f_gen_hours": mpc["gen_hours"],
        "rb_lf_fuel_l": lf["fuel_l"],
        "mpc_f_fuel_l": mpc["fuel_l"],
        "mpc_f_gen_fallback_hours": mpc["gen_fallback_hours"],
        "mpc_f_battery_efc": mpc["battery_efc"],
        "mpc_f_solver_fallbacks": mpc["fallbacks"],
        "note": NOTE,
    }


def refitted_twin(scenario, variant, variants, results):
    """MPC-F result in the same world with the grid model refitted (or the reference
    forecaster where the world is the reference), to compare with a mismatch run."""
    for twin in variants:
        same = twin.world() == variant.world() and "MPC-F" in twin.strategies
        if same and twin.grid_forecaster == "refit" and twin.forecast_noise is None:
            return results[job_key(scenario, twin, "MPC-F")]
    raise KeyError(f"no refitted run for {variant}")


def build_t4(results):
    rows = []
    for scenario in config.SENSITIVITY["scenarios"]:
        variants = all_variants(scenario)
        for factor in FACTORS:
            label = REFERENCE_LABELS.get(factor) or reference_label(scenario, factor)
            rows.append(t4_row(scenario, factor, label, REFERENCE, results))
            for v in variants:
                if v.factor != factor:
                    continue
                row = t4_row(scenario, factor, v.level, v, results)
                if v.grid_forecaster == "reference":
                    twin = refitted_twin(scenario, v, variants, results)
                    row["mpc_f_refitted_saving_vs_rb_lf_pct"] = saving_pct(
                        twin["cost_total_ngn"], row["rb_lf_cost_ngn"]
                    )
                rows.append(row)
    t4 = pd.DataFrame(rows)
    note = t4.pop("note")
    t4["note"] = note  # keep the note as the last column
    return t4


# ---------------------------------------------------------------------------
# Checks and main
# ---------------------------------------------------------------------------
def check_reference(t4):
    """The reference rows must reproduce the main results (T3) exactly."""
    if not MAIN_RESULTS.exists():
        print("Main results not found; reference check skipped.")
        return
    main = pd.read_csv(MAIN_RESULTS, index_col=["scenario", "strategy"])
    columns = {
        "rb_lf": "RB-LF",
        "rb_cc": "RB-CC",
        "rb_sbu": "RB-SBU",
        "mpc_f": "MPC-F",
        "mpc_pf": "MPC-PF",
    }
    worst = 0.0
    for scenario in config.SENSITIVITY["scenarios"]:
        row = t4[(t4["scenario"] == scenario) & t4["is_reference"]].iloc[0]
        for short, strategy in columns.items():
            diff = abs(row[f"{short}_cost_ngn"] - main.loc[(scenario, strategy), "cost_total_ngn"])
            worst = max(worst, diff)
    print(f"Reference rows vs main results (T3): largest cost difference {worst:.3g} NGN")


def main():
    jobs = all_jobs()
    print(f"{len(jobs)} runs (test year {config.TEST_YEAR}) ...")
    with Pool() as pool:
        out = pool.map(run_job, jobs, chunksize=1)
    results = {job_key(*job): row for row, job in out}
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([row for row, _ in out]).to_csv(RUNS, index=False)
    t4 = build_t4(results)
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    t4.to_csv(T4, index=False, float_format="%.4f")
    check_reference(t4)
    show = [
        "scenario",
        "factor",
        "level",
        "rb_lf_cost_ngn",
        "rb_sbu_cost_ngn",
        "mpc_f_cost_ngn",
        "mpc_pf_cost_ngn",
        "mpc_f_saving_vs_rb_lf_pct",
        "mpc_f_saving_vs_rb_lf_with_penalties_pct",
        "pf_saving_captured_pct",
        "mpc_f_unmet_critical_kwh",
        "mpc_f_gen_hours",
    ]
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        print(t4[show].round(2).to_string(index=False))
    font = figures.set_style()
    print(f"Figure font: {font}")
    figures.sensitivity_figure(t4, config.SENSITIVITY["scenarios"])
    print(f"\nWritten: {T4}, {RUNS}, F4 in {config.REPORT_DIR / 'figures'}")


if __name__ == "__main__":
    main()
