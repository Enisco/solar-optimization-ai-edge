"""Tests for the plant simulator (brief, section 6.1). Run: python -m pytest -q"""

import numpy as np
import pandas as pd
import pytest

from src import config
from src.rule_based import CycleCharging, LoadFollowing, SolarBatteryFirst
from src.simulator import Setpoints, check_run, reference_plant, run, simulate_hour

PLANT = reference_plant()
TOL = config.SIMULATION["balance_tolerance_kwh"]


def random_inputs(hours, seed):
    """Random but plausible hourly conditions (no file needed)."""
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-01-01", periods=hours, freq="h", tz=config.TIMEZONE)
    return pd.DataFrame(
        {
            "pv_kw": rng.uniform(0, 2.5, hours) * (rng.random(hours) < 0.5),
            "load_critical_kw": rng.uniform(0.1, 1.5, hours),
            "load_noncritical_kw": rng.uniform(0.0, 0.6, hours),
            "grid_on": (rng.random(hours) < 0.4).astype(int),
        },
        index=index,
    )


class RandomController:
    """Sends random (even silly) setpoints, to stress the simulator."""

    name = "random"

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)

    def decide(self, obs):
        r = self.rng
        return Setpoints(
            gen_on=bool(r.random() < 0.3),
            grid_charge_kw=float(r.uniform(-1, 4)),
            gen_charge_kw=float(r.uniform(-1, 4)),
            charge_soc_target=float(r.uniform(0, 1.2)),
            shed_noncritical_kw=float(r.uniform(-0.5, 1.0)),
            grid_import_max_kw=float(r.choice([np.inf, r.uniform(-0.5, 3.5)])),
        )


@pytest.mark.parametrize(
    "controller", [LoadFollowing(), CycleCharging(), SolarBatteryFirst(PLANT), RandomController(7)]
)
def test_energy_balance_and_soc_bounds_every_hour(controller):
    hourly = run(PLANT, controller, random_inputs(24 * 60, seed=3))
    assert np.abs(hourly["balance_residual_kw"]).max() < TOL
    assert hourly["energy_end_kwh"].min() >= PLANT.e_min - TOL
    assert hourly["energy_end_kwh"].max() <= PLANT.e_max + TOL
    check_run(PLANT, hourly)  # the same check the main script uses


def test_no_flow_is_negative_and_limits_hold():
    hourly = run(PLANT, RandomController(11), random_inputs(24 * 30, seed=5))
    # Physical flows only: sp_* columns echo the controller's raw (here random) requests.
    flows = [
        c
        for c in hourly.columns
        if c.endswith("_kw") and c != "balance_residual_kw" and not c.startswith("sp_")
    ]
    assert (hourly[flows] >= -TOL).all().all()
    assert (hourly["batt_charge_kw"] <= PLANT.max_charge_kw + TOL).all()
    assert (hourly["batt_discharge_kw"] <= PLANT.max_discharge_kw + TOL).all()
    ac_charge = hourly["grid_to_batt_kw"] + hourly["gen_to_batt_kw"]
    assert (ac_charge <= PLANT.max_ac_charge_kw + TOL).all()
    grid = hourly["grid_to_load_kw"] + hourly["grid_to_batt_kw"]
    assert (grid <= PLANT.grid_limit_kw * hourly["grid_on"] + TOL).all()
    on = hourly["gen_on"] == 1
    assert (hourly.loc[on, "gen_kw"] >= PLANT.gen_min_kw - TOL).all()
    assert (hourly["gen_kw"] <= PLANT.gen_rated_kw + TOL).all()


@pytest.mark.parametrize("load_fraction", [0.3, 0.5, 0.75, 1.0])
def test_fuel_matches_config_fuel_curve(load_fraction):
    f0, f1 = config.fuel_curve()
    rated = config.GENERATOR["rated_kw"]
    load = load_fraction * rated
    row = simulate_hour(PLANT, Setpoints(gen_on=True), PLANT.e_min, 0.0, load, 0.0, False)
    assert row["gen_kw"] == pytest.approx(load)
    assert row["fuel_l"] == pytest.approx(f0 * rated + f1 * load)


def test_fuel_is_zero_when_generator_off():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_max, 0.0, 0.3, 0.0, True)
    assert row["gen_on"] == 0 and row["fuel_l"] == 0.0


def test_pv_surplus_with_full_battery_is_curtailed():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_max, 2.0, 0.3, 0.2, False)
    assert row["pv_to_load_kw"] == pytest.approx(0.5)
    assert row["pv_to_batt_kw"] == pytest.approx(0.0)
    assert row["pv_curtailed_kw"] == pytest.approx(1.5)


def test_pv_surplus_charges_battery_first():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_min, 2.0, 0.5, 0.0, False)
    assert row["pv_to_batt_kw"] == pytest.approx(1.5)
    assert row["pv_curtailed_kw"] == pytest.approx(0.0)
    assert row["energy_end_kwh"] == pytest.approx(PLANT.e_min + 1.5 * PLANT.eta_charge)


def test_grid_serves_load_before_battery():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_max, 0.0, 0.4, 0.1, True)
    assert row["grid_to_load_kw"] == pytest.approx(0.5)
    assert row["batt_discharge_kw"] == 0.0


def test_grid_charging_stops_at_soc_target():
    energy = 0.5 * PLANT.battery_kwh
    sp = Setpoints(grid_charge_kw=2.5, charge_soc_target=0.55)
    row = simulate_hour(PLANT, sp, energy, 0.0, 0.3, 0.0, True)
    assert row["energy_end_kwh"] == pytest.approx(0.55 * PLANT.battery_kwh)


def test_battery_covers_outage_when_generator_off():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_max, 0.0, 0.4, 0.1, False)
    assert row["batt_discharge_kw"] == pytest.approx(0.5)
    assert row["gen_on"] == 0


def test_fallback_starts_generator_when_battery_empty():
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_min, 0.0, 0.4, 0.1, False)
    assert row["gen_fallback"] == 1 and row["gen_on"] == 1
    assert row["gen_to_load_kw"] == pytest.approx(0.5)
    assert row["gen_kw"] == pytest.approx(PLANT.gen_min_kw)  # runs at minimum load
    assert row["gen_dump_kw"] == pytest.approx(PLANT.gen_min_kw - 0.5)
    assert row["unmet_critical_kw"] == 0.0


def test_commanded_generator_serves_load_before_battery():
    row = simulate_hour(PLANT, Setpoints(gen_on=True), PLANT.e_max, 0.0, 1.0, 0.0, False)
    assert row["gen_to_load_kw"] == pytest.approx(1.0)
    assert row["batt_discharge_kw"] == 0.0
    assert row["gen_fallback"] == 0


def test_shed_noncritical_before_unmet_critical():
    # Empty battery, no grid; load above what the generator can give.
    rated = PLANT.gen_rated_kw
    row = simulate_hour(PLANT, Setpoints(), PLANT.e_min, 0.0, rated + 0.2, 0.5, False)
    assert row["shed_noncritical_kw"] == pytest.approx(0.5)
    assert row["unmet_critical_kw"] == pytest.approx(0.2)


def test_planned_shedding_is_capped_at_noncritical_load():
    row = simulate_hour(PLANT, Setpoints(shed_noncritical_kw=5.0), PLANT.e_max, 0, 0.3, 0.2, True)
    assert row["shed_noncritical_kw"] == pytest.approx(0.2)
    assert row["grid_to_load_kw"] == pytest.approx(0.3)


def test_generator_starts_are_counted_once_per_run():
    index = pd.date_range("2025-01-01", periods=6, freq="h", tz=config.TIMEZONE)
    inputs = pd.DataFrame(
        {"pv_kw": 0.0, "load_critical_kw": 0.3, "load_noncritical_kw": 0.0, "grid_on": 0},
        index=index,
    )

    class OnOff:
        name = "on-off"

        def decide(self, obs):
            return Setpoints(gen_on=obs.step in (1, 2, 4))

    hourly = run(PLANT, OnOff(), inputs)
    assert hourly["gen_start"].tolist() == [0, 1, 0, 0, 1, 0]


def test_grid_cap_lets_battery_serve_load_while_grid_is_on():
    # The MPC can plan "battery, not grid" in an hour with grid; the simulator obeys.
    sp = Setpoints(grid_import_max_kw=0.0)
    row = simulate_hour(PLANT, sp, PLANT.e_max, 0.0, 0.4, 0.1, True)
    assert row["grid_to_load_kw"] == 0.0
    assert row["batt_discharge_kw"] == pytest.approx(0.5)
    assert abs(row["balance_residual_kw"]) < TOL


def test_grid_cap_splits_load_between_grid_and_battery():
    sp = Setpoints(grid_import_max_kw=0.3)
    row = simulate_hour(PLANT, sp, PLANT.e_max, 0.0, 0.4, 0.1, True)
    assert row["grid_to_load_kw"] == pytest.approx(0.3)
    assert row["batt_discharge_kw"] == pytest.approx(0.2)


def test_grid_cap_also_limits_grid_charging():
    sp = Setpoints(grid_charge_kw=2.5, grid_import_max_kw=1.0)
    row = simulate_hour(PLANT, sp, PLANT.e_min, 0.0, 0.4, 0.0, True)
    assert row["grid_to_load_kw"] == pytest.approx(0.4)
    assert row["grid_to_batt_kw"] == pytest.approx(0.6)


def test_grid_backs_up_an_empty_battery_despite_cap():
    # A cap never causes lost load or a generator start while the grid is on.
    sp = Setpoints(grid_import_max_kw=0.0)
    row = simulate_hour(PLANT, sp, PLANT.e_min, 0.0, 0.4, 0.1, True)
    assert row["grid_to_load_kw"] == pytest.approx(0.5)
    assert row["grid_backup_kw"] == pytest.approx(0.5)
    assert row["gen_on"] == 0 and row["unmet_critical_kw"] == 0.0


def test_default_cap_keeps_grid_first_order():
    # No cap and a cap at the physical limit give exactly the same hour.
    for energy in (PLANT.e_min, 0.5 * PLANT.battery_kwh, PLANT.e_max):
        for grid_on in (True, False):
            args = (energy, 0.2, 1.0, 0.5, grid_on)
            a = simulate_hour(PLANT, Setpoints(grid_charge_kw=2.5), *args)
            capped = Setpoints(grid_charge_kw=2.5, grid_import_max_kw=PLANT.grid_limit_kw)
            b = simulate_hour(PLANT, capped, *args)
            assert a == b
            assert a["grid_backup_kw"] == 0.0


def test_rounding_noise_is_not_unmet_load():
    """A deficit of 1e-15 kW left by float rounding is not counted as unmet critical load."""
    e_min = PLANT.e_min
    # Battery exactly at SOC min plus what it needs for the load, minus a hair of rounding.
    load = 0.2
    energy = e_min + load / PLANT.eta_discharge - 1e-16
    row = simulate_hour(PLANT, Setpoints(grid_import_max_kw=0.0), energy, 0.0, load, 0.0, False)
    assert row["unmet_critical_kw"] == 0.0
    assert abs(row["balance_residual_kw"]) < TOL
