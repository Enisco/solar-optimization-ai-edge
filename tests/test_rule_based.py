"""Rule-based logic on hand-made cases (brief, sections 6.2 and 9)."""

import pandas as pd
import pytest

from src import config
from src.rule_based import CycleCharging, LoadFollowing
from src.simulator import Observation, Setpoints, reference_plant, run

T0 = pd.Timestamp("2025-01-01 20:00", tz=config.TIMEZONE)


def obs(grid_on=False, soc=0.5, pv=0.0, load_c=0.3, load_n=0.1, gen_was_on=False):
    return Observation(0, T0, grid_on, soc, pv, load_c, load_n, gen_was_on)


@pytest.mark.parametrize("rule", [LoadFollowing(), CycleCharging()])
def test_grid_on_charges_battery_and_keeps_generator_off(rule):
    sp = rule.decide(obs(grid_on=True, soc=0.2, gen_was_on=True))
    assert not sp.gen_on
    assert sp.grid_charge_kw == config.INVERTER["max_ac_charge_kw"]
    assert sp.charge_soc_target == config.RULES["grid_charge_target_soc"]


@pytest.mark.parametrize("rule", [LoadFollowing(), CycleCharging()])
def test_generator_starts_at_trigger_soc(rule):
    trigger = config.RULES["gen_start_soc"]
    assert rule.decide(obs(soc=trigger)).gen_on
    assert rule.decide(obs(soc=trigger - 0.05)).gen_on
    assert not rule.decide(obs(soc=trigger + 0.05)).gen_on


def test_lf_generator_serves_load_only():
    sp = LoadFollowing().decide(obs(soc=0.2))
    assert sp.gen_on and sp.gen_charge_kw == 0.0


def test_lf_keeps_running_until_pv_covers_load():
    lf = LoadFollowing()
    assert lf.decide(obs(soc=0.6, pv=0.2, gen_was_on=True)).gen_on  # PV 0.2 < load 0.4
    assert not lf.decide(obs(soc=0.2, pv=0.5, gen_was_on=True)).gen_on  # PV covers load


def test_cc_charges_until_stop_soc():
    cc = CycleCharging()
    stop = config.RULES["cc_stop_soc"]
    sp = cc.decide(obs(soc=0.6, gen_was_on=True))
    assert sp.gen_on
    assert sp.gen_charge_kw == config.GENERATOR["rated_kw"]
    assert sp.charge_soc_target == stop
    assert cc.decide(obs(soc=stop, gen_was_on=True)) == Setpoints()


def test_cc_ignores_pv_once_running():
    # Unlike RB-LF, RB-CC keeps going while SOC < 80 %, even if PV covers the load.
    assert CycleCharging().decide(obs(soc=0.5, pv=2.0, gen_was_on=True)).gen_on


def outage_night(hours=12, soc_start=0.35):
    """A night-time outage with a constant 0.4 kW load, starting near the trigger SOC."""
    index = pd.date_range("2025-01-01 18:00", periods=hours, freq="h", tz=config.TIMEZONE)
    inputs = pd.DataFrame(
        {"pv_kw": 0.0, "load_critical_kw": 0.3, "load_noncritical_kw": 0.1, "grid_on": 0},
        index=index,
    )
    plant = reference_plant()
    plant = type(plant)(**{**plant.__dict__, "initial_soc": soc_start})
    return plant, inputs


def test_lf_and_cc_differ_on_a_night_outage():
    plant, inputs = outage_night()
    lf = run(plant, LoadFollowing(), inputs)
    cc = run(plant, CycleCharging(), inputs)
    # LF: generator runs from the trigger until the end (no PV, no grid), at minimum load.
    assert lf["gen_on"].iloc[-1] == 1
    assert (lf.loc[lf["gen_on"] == 1, "gen_to_batt_kw"] == 0).all()
    # CC: generator charges the battery and stops once SOC reaches 80 %.
    assert cc["gen_to_batt_kw"].sum() > 0
    assert cc["soc"].max() == pytest.approx(config.RULES["cc_stop_soc"])
    reached = cc.index[cc["soc"] >= config.RULES["cc_stop_soc"] - 1e-9][0]
    assert cc.loc[reached, "gen_on"] == 0  # the hour it sees 80 %, it stops
    for hourly in (lf, cc):
        assert hourly["unmet_critical_kw"].sum() == 0
        assert hourly["gen_fallback"].sum() == 0
