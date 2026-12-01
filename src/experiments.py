"""Run one strategy on one scenario for one year: the building block of milestones 4-6.

Every strategy goes through the same plant simulator (simulator.run) with the same
inputs and prices; only the controller differs.

- RB-LF, RB-CC, RB-SBU: rule-based baselines (src/rule_based.py).
- MPC-F: forecast-driven, outage-aware MPC. Forecasts come from the milestone-3 models:
  the "validation" fits (2021-2023) when simulating 2024, the "final" fits (2021-2024)
  when simulating 2025, so no forecast is ever made by a model that saw its target year.
- MPC-PF: the same MILP with the actual future (perfect foresight, 48 h), the upper bound.
"""

import math

import numpy as np

from src import config
from src.forecasting import load_forecaster
from src.inputs import load_scenario, scenario_prices
from src.metrics import annual_metrics
from src.mpc import ForecastHorizon, MPCController, MPCWeights, PerfectForesight
from src.rule_based import STRATEGIES as RULE_STRATEGIES
from src.rule_based import make_rule
from src.simulator import check_run, reference_plant, run

STRATEGIES = ["RB-LF", "RB-CC", "RB-SBU", "MPC-F", "MPC-PF"]


def forecast_stage(year):
    """Which fitted forecasters may be used to simulate `year` (never in-sample)."""
    if year == config.TEST_YEAR:
        return "final"
    if year == config.VALIDATION_YEAR:
        return "validation"
    raise ValueError(f"no forecaster stage for year {year}")


def chosen_weights(scenario, strategy):
    """The MPC weights chosen on 2024 for this scenario (config.MPC_WEIGHTS)."""
    return MPCWeights(**config.MPC_WEIGHTS[scenario][strategy])


def make_controller(
    strategy, scenario, year, period, all_inputs, plant, prices, weights=None, forecaster=None
):
    """The controller object for one run. `period` is the simulated slice of `all_inputs`.

    forecaster: what MPC-F forecasts with; default the saved one for the scenario and year
    (the sensitivity runs pass refitted or noisy forecasters).
    """
    if strategy in RULE_STRATEGIES:
        return make_rule(strategy, plant)
    weights = chosen_weights(scenario, strategy) if weights is None else weights
    if strategy == "MPC-F":
        if forecaster is None:
            forecaster = load_forecaster(scenario, forecast_stage(year))
        source = ForecastHorizon(forecaster, all_inputs, period.index)
    elif strategy == "MPC-PF":
        source = PerfectForesight(period)
    else:
        raise ValueError(f"unknown strategy {strategy}")
    return MPCController(strategy, plant, prices, weights, source)


def compute_terms(controller):
    """Solver statistics of an MPC run (empty for rule-based controllers)."""
    log = getattr(controller, "log", None)
    if not log:
        return {}
    solve_ms = 1000 * np.array([row["solve_s"] for row in log])
    gaps = np.array([row["gap"] for row in log], dtype=float)
    return {
        "solves": len(log),
        "solve_ms_p50": float(np.percentile(solve_ms, 50)),
        "solve_ms_p95": float(np.percentile(solve_ms, 95)),
        "solve_ms_max": float(solve_ms.max()),
        "solves_not_optimal": int(sum(not row["optimal"] for row in log)),
        "fallbacks": int(sum(row["fallback"] for row in log)),
        "mip_gap_max": float(np.nanmax(gaps)) if np.isfinite(gaps).any() else math.nan,
    }


def penalised_cost(metrics):
    """Operating cost plus all penalties: the score used to choose MPC weights on 2024."""
    return (
        metrics["cost_total_ngn"]
        + metrics["penalty_start_ngn"]
        + metrics["penalty_unmet_critical_ngn"]
        + metrics["penalty_shed_ngn"]
    )


def simulate(scenario, strategy, year, weights=None):
    """Simulate one scenario-strategy-year. Returns (hourly flows, controller, metrics).

    weights: MPC weights to use instead of the chosen ones (for tuning on 2024).
    """
    return simulate_with(
        scenario,
        strategy,
        year,
        all_inputs=load_scenario(scenario),
        plant=reference_plant(),
        prices=scenario_prices(scenario),
        weights=weights,
    )


def simulate_with(
    scenario, strategy, year, all_inputs, plant, prices, weights=None, forecaster=None
):
    """Like simulate(), with the inputs (all years), plant, prices and forecaster given.

    The sensitivity runs (milestone 5) use this to change one factor at a time. The MPC
    weights are still the scenario's (chosen on 2024) unless `weights` is given.
    """
    period = all_inputs[all_inputs.index.year == year]
    controller = make_controller(
        strategy, scenario, year, period, all_inputs, plant, prices, weights, forecaster
    )
    hourly = run(plant, controller, period)
    check_run(plant, hourly)
    metrics = annual_metrics(hourly, plant, prices)
    metrics["cost_plus_penalties_ngn"] = penalised_cost(metrics)
    metrics.update(compute_terms(controller))
    return hourly, controller, metrics
