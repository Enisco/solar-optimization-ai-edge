"""Tests for the MPC (brief 6.4, 6.5). Run: python -m pytest -q

None of these needs the data files or the fitted forecasters.
"""

import math

import numpy as np
import pandas as pd
import pyomo.environ as pyo
import pytest

from src import config, mpc
from src.inputs import scenario_prices
from src.mpc import (
    ForecastHorizon,
    HorizonData,
    MPCController,
    MPCWeights,
    PerfectForesight,
    build_model,
    first_hour_setpoints,
    make_solver,
    plan_frame,
    reserve_kwh,
    set_horizon,
    solve,
)
from src.simulator import Observation, check_run, reference_plant, run, simulate_hour

PLANT = reference_plant()
WEIGHTS = MPCWeights(reserve_penalty_ngn_per_kwh=300.0, reserve_hours=4, terminal_factor=2.0)
TOL = 1e-6


def toy_day():
    """24 hours of a hand-made shop day: sunny midday, grid off 18:00-22:00."""
    hours = np.arange(24)
    pv = np.clip(1.8 * np.sin(np.pi * (hours - 6) / 12), 0, None)
    lc = np.full(24, 0.25)
    ln = np.where((hours >= 8) & (hours < 21), 0.10, 0.03)
    grid = np.where((hours >= 18) & (hours < 22), 0.0, 1.0)
    return HorizonData(pv, lc, ln, grid)


def solve_toy(data, energy_kwh=2.0, scenario="lagos_bandB"):
    m = build_model(PLANT, scenario_prices(scenario), WEIGHTS, data.steps)
    res = reserve_kwh(
        data.load_critical_kw,
        data.p_grid_on,
        WEIGHTS.reserve_hours,
        PLANT.eta_discharge,
        PLANT.e_max - PLANT.e_min,
    )
    set_horizon(m, data, energy_kwh, gen_was_on=False, reserve=res)
    return m, solve(m, make_solver())


def test_mpc_returns_feasible_plan_on_toy_day():
    """Brief section 9: the MPC returns a feasible plan on a toy day."""
    data = toy_day()
    m, status = solve_toy(data)
    assert status["ok"] and status["optimal"]
    plan = plan_frame(m)
    supply = plan.pv - plan.q + plan.g + plan.p + plan.d
    use = plan.lc + plan.ln - plan.r - plan.x + plan.c_pv + plan.c_g + plan.c_u + plan.w
    assert np.abs(supply - use).max() < TOL  # energy balance every hour
    assert plan.e_end.min() >= PLANT.e_min - TOL and plan.e_end.max() <= PLANT.e_max + TOL
    assert (plan.g <= PLANT.grid_limit_kw * plan.pi + TOL).all()  # no grid when it is off
    assert plan.x.max() < TOL  # no unmet critical load: the battery rides the outage
    assert plan.r.max() < TOL  # and no shedding is needed either
    assert plan.u.sum() == 0  # nor the generator


def test_toy_day_plan_matches_the_simulator_in_hour_0():
    """Applying the first hour's setpoints in the plant gives the planned hour 0."""
    data = toy_day()
    for start_hour in (3, 12, 19):  # night with grid, sunny, outage
        shifted = HorizonData(*(np.roll(a, -start_hour) for a in data.__dict__.values()))
        m, _ = solve_toy(shifted)
        plan = plan_frame(m).iloc[0]
        grid_on = bool(shifted.p_grid_on[0])
        sp = first_hour_setpoints(m, grid_on)
        row = simulate_hour(
            PLANT,
            sp,
            2.0,
            shifted.pv_kw[0],
            shifted.load_critical_kw[0],
            shifted.load_noncritical_kw[0],
            grid_on,
        )
        assert row["energy_end_kwh"] == pytest.approx(plan.e_end, abs=TOL)
        grid = row["grid_to_load_kw"] + row["grid_to_batt_kw"]
        assert grid == pytest.approx(plan.g, abs=TOL)
        assert row["unmet_critical_kw"] == 0


def test_reserve_by_hand():
    lc = [1.0, 1.0, 1.0, 1.0]
    p_on = [1.0, 0.0, 0.5, 1.0]
    r = reserve_kwh(lc, p_on, hours=2, eta_discharge=0.5, usable_kwh=10.0)
    # R[0] = (1*1 + 1*0.5) / 0.5; R[1] = (0.5 + 0) / 0.5; nothing after the horizon.
    assert r.tolist() == [3.0, 1.0, 0.0, 0.0]
    assert reserve_kwh(lc, p_on, 2, 0.5, usable_kwh=2.0).tolist() == [2.0, 1.0, 0.0, 0.0]


def test_mpc_uses_battery_while_grid_on_when_grid_is_dear():
    """Band A grid (NGN 209.50) costs more than battery wear: at night with a full battery
    and the grid surely on all day, the plan uses the battery (the grid cap is the lever)."""
    data = toy_day()
    always_on = HorizonData(
        data.pv_kw, data.load_critical_kw, data.load_noncritical_kw, np.ones(24)
    )
    shifted = HorizonData(*(np.roll(a, -2) for a in always_on.__dict__.values()))  # 02:00
    m, _ = solve_toy(shifted, energy_kwh=PLANT.e_max, scenario="lagos_bandA")
    plan = plan_frame(m).iloc[0]
    assert plan.d > 0 and plan.g < TOL
    sp = first_hour_setpoints(m, grid_on=True)
    assert sp.grid_import_max_kw == pytest.approx(0.0, abs=TOL)


def random_inputs(hours, seed):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-03-01", periods=hours, freq="h", tz=config.TIMEZONE)
    hour = index.hour.to_numpy()
    return pd.DataFrame(
        {
            "pv_kw": np.clip(2.0 * np.sin(np.pi * (hour - 6) / 12), 0, None)
            * rng.uniform(0.2, 1.0, hours),
            "load_critical_kw": rng.uniform(0.15, 0.4, hours),
            "load_noncritical_kw": rng.uniform(0.0, 0.15, hours),
            "grid_on": (rng.random(hours) < 0.4).astype(int),  # a very poor grid
        },
        index=index,
    )


def test_perfect_foresight_runs_through_the_plant():
    """MPC-PF through the shared simulator: balance closes, SOC in bounds, no fallbacks."""
    inputs = random_inputs(72, seed=3)
    prices = scenario_prices("abuja_survey")
    weights = MPCWeights(0.0, 4, 2.0)
    controller = MPCController("MPC-PF", PLANT, prices, weights, PerfectForesight(inputs))
    hourly = run(PLANT, controller, inputs)
    check_run(PLANT, hourly)
    log = controller.log_frame()
    assert log["fallback"].sum() == 0 and log["optimal"].all()
    assert hourly["unmet_critical_kw"].sum() == 0
    # Grid import only when the grid is actually on.
    assert (hourly.loc[hourly.grid_on == 0, "grid_to_load_kw"] == 0).all()


def test_perfect_foresight_horizon():
    inputs = random_inputs(60, seed=1)
    pf = PerfectForesight(inputs, hours=48)
    obs = observation(inputs, 5)
    data = pf(obs)
    assert data.steps == 48
    assert data.p_grid_on[1:].tolist() == inputs["grid_on"].iloc[6:53].astype(float).tolist()
    near_end = pf(observation(inputs, 55))
    assert near_end.steps == 5  # stops at the end of the period


def observation(inputs, k, soc=0.5):
    row = inputs.iloc[k]
    return Observation(
        k,
        inputs.index[k],
        bool(row.grid_on),
        soc,
        row.pv_kw,
        row.load_critical_kw,
        row.load_noncritical_kw,
        False,
    )


class LeadCodedForecaster:
    """Fake forecaster: the value of each forecast is the target hour's row number."""

    def predict_matrix(self, df, issue_pos):
        target = np.asarray(issue_pos)[:, None] + np.arange(1, 25)[None, :]
        return {n: target.astype(float) for n in mpc.FORECAST_COLUMNS}


def test_forecast_horizon_lines_up_targets_and_handles_the_data_end():
    inputs = random_inputs(300, seed=2)
    period = inputs.iloc[250:]  # the last 50 hours of the data
    source = ForecastHorizon(LeadCodedForecaster(), inputs, period.index)
    for k in (0, 10, 30, 48, 49):
        obs = observation(period, k)
        data = source(obs)
        hours_left = len(period) - 1 - k
        assert data.steps == 1 + min(24, hours_left)
        assert data.pv_kw[0] == obs.pv_kw  # hour 0 is measured, not forecast
        expected = 250 + k + np.arange(1, data.steps)  # row numbers of hours 1, 2, ...
        assert data.pv_kw[1:].tolist() == expected.astype(float).tolist()


def test_solver_failure_falls_back_to_rb_lf(monkeypatch):
    """A failed solve gives the RB-LF setpoints for that hour and is logged."""
    inputs = random_inputs(5, seed=4)

    def failed(model, solver):
        return {
            "ok": False,
            "status": "error",
            "optimal": False,
            "objective": None,
            "gap": math.nan,
            "solve_s": 0.0,
        }

    monkeypatch.setattr(mpc, "solve", failed)
    prices = scenario_prices("abuja_survey")
    controller = MPCController("MPC-PF", PLANT, prices, WEIGHTS, PerfectForesight(inputs))
    obs = observation(inputs, 0, soc=0.2)
    assert controller.decide(obs) == controller.fallback.decide(obs)
    assert controller.log_frame()["fallback"].tolist() == [1]


def test_terminal_value_keeps_energy_at_the_end():
    """A higher terminal value never leaves less energy at the end of the horizon."""
    data = toy_day()
    ends = []
    for factor in (0.0, 4.0):
        weights = MPCWeights(0.0, 4, factor)
        m = build_model(PLANT, scenario_prices("lagos_bandB"), weights, data.steps)
        set_horizon(m, data, 2.0, False, np.zeros(data.steps))
        solve(m, make_solver())
        ends.append(pyo.value(m.e[data.steps]))
    assert ends[1] >= ends[0] - TOL
    assert ends[0] == pytest.approx(PLANT.e_min, abs=1e-3)  # worthless energy is used up


def test_forecaster_stage_is_never_in_sample():
    from src.experiments import forecast_stage

    assert forecast_stage(config.TEST_YEAR) == "final"  # fitted on 2021-2024
    assert forecast_stage(config.VALIDATION_YEAR) == "validation"  # fitted on 2021-2023
    with pytest.raises(ValueError):
        forecast_stage(2023)
