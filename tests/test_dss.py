"""Tests of the decision-support view (milestone 7, src/dss.py and src/dss_app.py).

The first tests use small hand-made inputs. The last ones need the data files, the
fitted forecasters and the saved MPC-F run (skipped without them).
"""

import math

import numpy as np
import pandas as pd
import pytest

from src import config, dss
from src.inputs import scenario_prices
from src.mpc import HorizonData
from src.simulator import reference_plant

SCENARIO = config.DSS["default_scenario"]
TIME = pd.Timestamp(config.DSS["default_time"]).tz_localize(config.TIMEZONE)
OK = {"ok": True}


def horizon(steps=3):
    return HorizonData(
        pv_kw=np.zeros(steps),
        load_critical_kw=np.full(steps, 0.2),
        load_noncritical_kw=np.full(steps, 0.05),
        p_grid_on=np.ones(steps),
    )


def schedule(**columns):
    """A 3-hour schedule of zeros, with the given columns filled in."""
    names = [
        "pv_kw", "load_critical_kw", "load_noncritical_kw", "p_grid_on", "grid_kw",
        "battery_charge_kw", "battery_discharge_kw", "generator_on", "generator_kw",
        "shed_noncritical_kw", "unmet_critical_kw", "reserve_short_kwh", "soc_end",
    ]  # fmt: skip
    index = pd.date_range("2025-08-20 17:00", periods=3, freq="h", tz=config.TIMEZONE)
    table = pd.DataFrame(0.0, index=index, columns=names)
    for name, values in columns.items():
        table[name] = values
    return table


def test_relabel_moves_load_groups_and_keeps_the_total():
    data = horizon()
    same = dss.relabel(data, ["refrigeration"])
    np.testing.assert_array_equal(same.load_critical_kw, data.load_critical_kw)
    np.testing.assert_array_equal(same.load_noncritical_kw, data.load_noncritical_kw)

    both = dss.relabel(data, ["refrigeration", "other"])
    np.testing.assert_allclose(both.load_critical_kw, 0.25)
    np.testing.assert_allclose(both.load_noncritical_kw, 0.0)

    swapped = dss.relabel(data, ["other"])
    np.testing.assert_allclose(swapped.load_critical_kw, 0.05)
    np.testing.assert_allclose(swapped.load_noncritical_kw, 0.2)
    np.testing.assert_array_equal(swapped.p_grid_on, data.p_grid_on)


def test_expected_cost_uses_the_metrics_definition():
    plant, prices = reference_plant(), scenario_prices(SCENARIO)
    s = schedule(grid_kw=[1.0, 0.5, 0.0], battery_discharge_kw=[0.0, 0.0, 0.3])
    s["generator_on"] = [0, 0, 1]
    s["generator_kw"] = [0.0, 0.0, 1.1]
    cost = dss.expected_cost(s, plant, prices)
    fuel = plant.fuel_l(1.1)
    assert cost["fuel_l"] == pytest.approx(fuel)
    assert cost["grid_ngn"] == pytest.approx(1.5 * prices.grid_ngn_per_kwh)
    assert cost["fuel_ngn"] == pytest.approx(fuel * prices.petrol_ngn_per_l)
    assert cost["wear_ngn"] == pytest.approx(0.3 * prices.battery_wear_ngn_per_kwh)
    assert cost["total_ngn"] == pytest.approx(
        cost["grid_ngn"] + cost["fuel_ngn"] + cost["wear_ngn"]
    )


def test_warnings_name_the_hours_at_risk():
    assert dss.risk_warnings(schedule(), OK) == []
    unmet = dss.risk_warnings(schedule(unmet_critical_kw=[0.0, 0.1, 0.2]), OK)
    assert len(unmet) == 1 and "18:00 and 19:00" in unmet[0] and "0.30 kWh" in unmet[0]
    short = dss.risk_warnings(schedule(reserve_short_kwh=[0.4, 0.0, 0.0]), OK)
    assert len(short) == 1 and "17:00" in short[0] and "0.40 kWh" in short[0]
    tiny = dss.risk_warnings(schedule(unmet_critical_kw=[1e-6, 0.0, 0.0]), OK)
    assert tiny == []  # solver round-off is not a warning
    failed = dss.risk_warnings(pd.DataFrame(), {"ok": False})
    assert len(failed) == 1 and "falls back" in failed[0]


def test_first_hour_text_says_what_to_do_now():
    s = schedule(grid_kw=[0.4, 0, 0], shed_noncritical_kw=[0.05, 0, 0])
    assert dss.first_hour_text(s) == (
        "Now (17:00): take 0.40 kW from the grid and switch off 0.05 kW of non-critical load."
    )
    assert dss.first_hour_text(schedule()) == "Now (17:00): run the shop on solar only."


# ---------------------------------------------------------------------------
# With the real forecaster and MPC
# ---------------------------------------------------------------------------
def needs_saved_run():
    from src.forecasting import model_path

    if not (config.PROCESSED_DIR / f"{SCENARIO}.csv").exists():
        pytest.skip("run python -m src.build_inputs first")
    if not model_path("grid", SCENARIO, "final").exists():
        pytest.skip("run python -m src.run_forecasts first")
    path = dss.HOURLY_DIR / f"{SCENARIO}_MPC-F.csv"
    if not path.exists():
        pytest.skip("run python -m src.run_mpc first")
    return pd.read_csv(path, index_col="time")


def test_first_hour_is_the_decision_of_the_simulation():
    """With the reference load labels and the simulated state, the view's first hour is
    exactly what MPC-F told the simulator at that hour (same code, no mock data)."""
    hourly = needs_saved_run()
    rec = dss.recommend(SCENARIO, TIME)
    row = hourly.loc[str(TIME)]
    sp = rec.setpoints
    assert rec.state.source.startswith("simulated")
    assert rec.state.soc == pytest.approx(row["soc"], abs=1e-12)
    assert sp.gen_on == bool(row["sp_gen_on"])
    assert sp.grid_charge_kw == pytest.approx(row["sp_grid_charge_kw"], abs=1e-9)
    assert sp.gen_charge_kw == pytest.approx(row["sp_gen_charge_kw"], abs=1e-9)
    assert sp.shed_noncritical_kw == pytest.approx(row["shed_planned_kw"], abs=1e-9)
    cap = row["sp_grid_import_max_kw"]
    assert (math.isinf(sp.grid_import_max_kw) and math.isinf(cap)) or (
        sp.grid_import_max_kw == pytest.approx(cap, abs=1e-9)
    )

    s = rec.schedule
    plant = reference_plant()
    assert len(s) == config.FORECAST["horizon_h"]
    assert s["soc_end"].between(plant.soc_min - 1e-9, plant.soc_max + 1e-9).all()
    assert rec.solver["ok"] and np.isfinite(rec.cost["total_ngn"])


def test_marking_every_load_critical_stops_shedding():
    needs_saved_run()
    rec = dss.recommend(SCENARIO, TIME, critical_groups=["refrigeration", "other"], soc=0.2)
    s = rec.schedule
    assert s["load_noncritical_kw"].max() == 0.0
    assert s["shed_noncritical_kw"].max() < 1e-9
    assert rec.state.source == "set by the user" and rec.state.soc == 0.2


def test_app_runs_and_shows_the_plan():
    """The Streamlit page itself runs without errors on the default hour."""
    needs_saved_run()
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(config.ROOT / "src" / "dss_app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    labels = [m.label for m in app.metric]
    assert "Expected cost, next 24 h" in labels
    assert any(text.value.startswith("Now (17:00)") for text in app.info)
