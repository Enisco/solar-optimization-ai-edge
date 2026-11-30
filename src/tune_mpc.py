"""Milestone 4: choose the MPC weights on the 2024 validation year (never on 2025).

Run: python -m src.tune_mpc   (about 70 minutes on 8 cores; needs the forecasters from
python -m src.run_forecasts)

For every scenario, every combination in config.MPC["tuning_grid"] is simulated for the
whole of 2024 with MPC-F (forecasters fitted on 2021-2023), and every terminal factor
with MPC-PF (no reserve). The combination with the lowest 2024 cost + penalties wins.

Writes results/mpc/tuning_2024.csv (all runs) and prints the winners. The winners are
then copied by hand into config.MPC_WEIGHTS, so config stays the single source of truth.
At the end it checks that config.MPC_WEIGHTS still equals the 2024 winners and stops with
an error if not (so a full rerun, python -m src.run_all, never uses stale weights).
"""

import itertools
from multiprocessing import Pool

import pandas as pd

from src import config
from src.experiments import simulate
from src.mpc import MPCWeights

OUTPUT_DIR = config.RESULTS_DIR / "mpc"
OUTPUT = OUTPUT_DIR / "tuning_2024.csv"
KEEP = [
    "cost_plus_penalties_ngn",
    "cost_total_ngn",
    "cost_grid_ngn",
    "cost_fuel_ngn",
    "cost_wear_ngn",
    "gen_hours",
    "unmet_critical_kwh",
    "shed_noncritical_kwh",
    "pv_curtailed_kwh",
    "fallbacks",
    "solve_ms_p95",
]


def mpc_f_candidates():
    """Every MPC-F weight combination; with no reserve penalty, N does not matter."""
    grid = config.MPC["tuning_grid"]
    out = []
    for penalty, hours, factor in itertools.product(
        grid["reserve_penalty_ngn_per_kwh"], grid["reserve_hours"], grid["terminal_factor"]
    ):
        if penalty == 0 and hours != grid["reserve_hours"][0]:
            continue
        out.append(MPCWeights(penalty, hours, factor))
    return out


def mpc_pf_candidates():
    grid = config.MPC["tuning_grid"]
    penalty = config.MPC["pf_reserve_penalty_ngn_per_kwh"]
    hours = grid["reserve_hours"][0]  # unused when the penalty is 0
    return [MPCWeights(penalty, hours, f) for f in grid["terminal_factor"]]


def jobs():
    out = []
    for scenario in config.SCENARIOS:
        out += [(scenario, "MPC-F", w) for w in mpc_f_candidates()]
        out += [(scenario, "MPC-PF", w) for w in mpc_pf_candidates()]
    return out


def run_job(job):
    scenario, strategy, weights = job
    _, _, metrics = simulate(scenario, strategy, config.VALIDATION_YEAR, weights)
    row = {"scenario": scenario, "strategy": strategy, **weights.__dict__}
    return row | {k: metrics[k] for k in KEEP}


def winners(table):
    """Lowest 2024 cost + penalties per scenario and strategy (first one on a tie)."""
    best = table.loc[table.groupby(["scenario", "strategy"])["cost_plus_penalties_ngn"].idxmin()]
    return best.set_index(["scenario", "strategy"])


def config_mismatches(table):
    """Differences between the 2024 winners and config.MPC_WEIGHTS (empty = up to date)."""
    out = []
    for (scenario, strategy), row in winners(table).iterrows():
        for key, value in config.MPC_WEIGHTS[scenario][strategy].items():
            if row[key] != value:
                out.append(f"{scenario} {strategy} {key}: 2024 winner {row[key]}, config {value}")
    return out


def main():
    todo = jobs()
    print(f"Tuning on {config.VALIDATION_YEAR}: {len(todo)} runs")
    with Pool() as pool:
        rows = []
        for i, row in enumerate(pool.imap_unordered(run_job, todo), 1):
            rows.append(row)
            print(f"  {i}/{len(todo)} {row['scenario']} {row['strategy']} done", flush=True)
    table = pd.DataFrame(rows).sort_values(
        ["scenario", "strategy", "reserve_penalty_ngn_per_kwh", "reserve_hours", "terminal_factor"]
    )
    table = table.reset_index(drop=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUTPUT, index=False)
    cols = ["reserve_penalty_ngn_per_kwh", "reserve_hours", "terminal_factor"] + KEEP[:2]
    with pd.option_context("display.width", 200):
        print(winners(table)[cols].round(1).to_string())
    print(f"\nWritten: {OUTPUT}.")
    mismatches = config_mismatches(table)
    if mismatches:
        raise SystemExit("config.MPC_WEIGHTS differs from the 2024 winners; copy them in:\n  "
                         + "\n  ".join(mismatches))  # fmt: skip
    print("config.MPC_WEIGHTS equals the 2024 winners.")


if __name__ == "__main__":
    main()
