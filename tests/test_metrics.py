"""Tests for the annual metrics (brief, section 8)."""

import pandas as pd
import pytest

from src import config
from src.inputs import Prices, scenario_prices
from src.metrics import add_savings, annual_metrics, metrics_table, saving_pct
from src.simulator import Setpoints, reference_plant, run

PLANT = reference_plant()
PRICES = Prices(100.0, 1000.0, 50.0, 200.0, 10_000.0, 1_000.0, 2.0)


def two_hours():
    index = pd.date_range("2025-01-01", periods=2, freq="h", tz=config.TIMEZONE)
    inputs = pd.DataFrame(
        {"pv_kw": 0.0, "load_critical_kw": 1.1, "load_noncritical_kw": 0.0, "grid_on": [1, 0]},
        index=index,
    )

    class GenSecondHour:
        name = "test"

        def decide(self, obs):
            return Setpoints(gen_on=obs.step == 1)

    return run(PLANT, GenSecondHour(), inputs)


def test_costs_by_hand():
    m = annual_metrics(two_hours(), PLANT, PRICES)
    f0, f1 = config.fuel_curve()
    litres = f0 * PLANT.gen_rated_kw + f1 * 1.1
    assert m["cost_grid_ngn"] == pytest.approx(1.1 * 100)
    assert m["fuel_l"] == pytest.approx(litres)
    assert m["cost_fuel_ngn"] == pytest.approx(litres * 1000)
    assert m["cost_wear_ngn"] == 0.0
    assert m["cost_total_ngn"] == pytest.approx(110 + litres * 1000)
    assert m["penalty_start_ngn"] == 200.0
    assert m["gen_hours"] == 1 and m["gen_starts"] == 1
    assert m["gen_avg_loading_pct"] == pytest.approx(100 * 1.1 / PLANT.gen_rated_kw)
    assert m["gen_low_load_hours_pct"] == 0.0
    assert m["co2_kg"] == pytest.approx(2 * litres)
    assert m["renewable_fraction"] == 0.0


def test_low_load_hours_are_a_percentage():
    # Generator at minimum load (30 % of rated) in every running hour -> 100 % below 50 %.
    index = pd.date_range("2025-01-01", periods=3, freq="h", tz=config.TIMEZONE)
    inputs = pd.DataFrame(
        {"pv_kw": 0.0, "load_critical_kw": 0.2, "load_noncritical_kw": 0.0, "grid_on": 0},
        index=index,
    )

    class AlwaysOn:
        name = "on"

        def decide(self, obs):
            return Setpoints(gen_on=True)

    m = annual_metrics(run(PLANT, AlwaysOn(), inputs), PLANT, PRICES)
    assert m["gen_low_load_hours_pct"] == pytest.approx(100.0)


def test_savings_against_references():
    rows = [
        {"scenario": "s", "strategy": "RB-LF", "cost_total_ngn": 200.0},
        {"scenario": "s", "strategy": "RB-CC", "cost_total_ngn": 250.0},
        {"scenario": "s", "strategy": "RB-SBU", "cost_total_ngn": 300.0},
        {"scenario": "s", "strategy": "MPC-F", "cost_total_ngn": 150.0},
        {"scenario": "s", "strategy": "MPC-PF", "cost_total_ngn": 100.0},
    ]
    t = add_savings(metrics_table(rows))
    assert t.loc[("s", "MPC-F"), "saving_vs_rb_lf_pct"] == pytest.approx(25.0)
    assert t.loc[("s", "MPC-F"), "saving_vs_rb_cc_pct"] == pytest.approx(40.0)
    assert t.loc[("s", "MPC-F"), "saving_vs_rb_sbu_pct"] == pytest.approx(50.0)
    assert t.loc[("s", "MPC-F"), "pf_saving_captured_pct"] == pytest.approx(50.0)
    assert saving_pct(90, 100) == pytest.approx(10.0)


def test_survey_scenario_uses_band_b_tariff():
    assert (
        scenario_prices("abuja_survey").grid_ngn_per_kwh == config.TARIFF_NGN_PER_KWH["abuja"]["B"]
    )
