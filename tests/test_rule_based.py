"""Rule-based logic on hand-made cases (brief, sections 6.2 and 9)."""

import pandas as pd
import pytest

from src import config
from src.rule_based import CycleCharging, LoadFollowing, SolarBatteryFirst, make_rule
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


# RB-SBU (solar/battery first, milestone 9)
SBU_POINT = config.SBU["back_to_grid_soc"]
SBU_RETURN = config.SBU["back_to_battery_soc"]


def sbu():
    return SolarBatteryFirst(reference_plant())


def test_sbu_uses_battery_not_grid_while_above_back_to_grid_point():
    sp = sbu().decide(obs(grid_on=True, soc=0.9, pv=0.0))  # night, load 0.4 kW
    assert sp.grid_import_max_kw == 0.0  # the battery covers the whole load
    assert sp.grid_charge_kw == 0.0 and not sp.gen_on


def test_sbu_stops_battery_at_back_to_grid_point_within_the_hour():
    plant = reference_plant()
    soc = SBU_POINT + 0.02  # only about 0.1 kWh above the point: less than the hour's load
    sp = SolarBatteryFirst(plant).decide(obs(grid_on=True, soc=soc, load_c=1.5, load_n=0.5))
    battery = 0.02 * plant.battery_kwh * plant.eta_discharge
    assert sp.grid_import_max_kw == pytest.approx(2.0 - battery)


def test_sbu_hysteresis_between_program_12_and_13():
    rule = sbu()
    assert rule.decide(obs(grid_on=True, soc=SBU_POINT)) == Setpoints()  # switch to grid
    assert rule.decide(obs(grid_on=True, soc=0.8)) == Setpoints()  # stays on grid below 95 %
    back = rule.decide(obs(grid_on=True, soc=SBU_RETURN))
    assert back.grid_import_max_kw == 0.0  # back on the battery


def test_sbu_grid_never_charges_the_battery():
    rule = sbu()
    for soc in (0.2, 0.5, 0.7, 0.99):
        assert rule.decide(obs(grid_on=True, soc=soc)).grid_charge_kw == 0.0


def test_sbu_uses_rb_lf_generator_rule_in_an_outage():
    for soc in (0.25, 0.3, 0.6):
        for gen_was_on in (False, True):
            o = obs(grid_on=False, soc=soc, pv=0.2, gen_was_on=gen_was_on)
            assert sbu().decide(o) == LoadFollowing().decide(o)


def test_sbu_in_simulation_discharges_to_point_then_imports():
    index = pd.date_range("2025-01-01 18:00", periods=12, freq="h", tz=config.TIMEZONE)
    inputs = pd.DataFrame(
        {"pv_kw": 0.0, "load_critical_kw": 0.3, "load_noncritical_kw": 0.2, "grid_on": 1},
        index=index,
    )
    plant = reference_plant()
    plant = type(plant)(**{**plant.__dict__, "initial_soc": 0.8})
    hourly = run(plant, make_rule("RB-SBU", plant), inputs)
    end_soc = hourly["energy_end_kwh"] / plant.battery_kwh
    assert end_soc.min() == pytest.approx(SBU_POINT)  # never below program 12
    assert hourly["grid_to_batt_kw"].sum() == 0
    assert hourly["grid_to_load_kw"].iloc[-1] == pytest.approx(0.5)  # on grid at the end
    assert hourly["gen_on"].sum() == 0 and hourly["unmet_critical_kw"].sum() == 0


def test_sbu_solar_first_charging_uses_grid_only_at_night_in_grid_mode():
    rule = SolarBatteryFirst(reference_plant(), grid_charging=True)
    assert rule.decide(obs(grid_on=True, soc=SBU_POINT)).grid_charge_kw > 0  # night, grid mode
    assert rule.decide(obs(grid_on=True, soc=0.6, pv=1.0)).grid_charge_kw == 0  # sun is up
    assert sbu().decide(obs(grid_on=True, soc=SBU_POINT)).grid_charge_kw == 0  # Only Solar
