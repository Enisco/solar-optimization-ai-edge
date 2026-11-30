"""Checks on the parameter file and the formulas derived from it."""

import pytest

from src import config


def test_fuel_curve_passes_through_both_points():
    f0, f1 = config.fuel_curve()
    rated = config.GENERATOR["rated_kw"]
    for load_fraction, litres_per_hour in config.GENERATOR["fuel_points"]:
        assert f0 * rated + f1 * load_fraction * rated == pytest.approx(litres_per_hour)


def test_fuel_curve_matches_brief_values():
    f0, f1 = config.fuel_curve()  # brief, section 5: F1 ~ 0.30 L/kWh, F0 ~ 0.34 L/h/kW
    assert f1 == pytest.approx(0.30, abs=0.01)
    assert f0 == pytest.approx(0.34, abs=0.01)


def test_battery_wear_cost():
    b = config.BATTERY
    expected = b["price_ngn"] / (b["cycle_life"] * b["capacity_kwh"] * b["cycle_life_dod"])
    assert config.battery_wear_cost_ngn_per_kwh() == pytest.approx(expected)
    assert 20 < expected < 100  # NGN per kWh discharged: plausible range


def test_every_scenario_has_a_tariff():
    for sc in config.SCENARIOS.values():
        assert config.TARIFF_NGN_PER_KWH[sc["site"]][sc["band"]] > 0


def test_battery_limits_are_consistent():
    b = config.BATTERY
    assert 0 <= b["soc_min"] < b["initial_soc"] <= b["soc_max"] <= 1
    assert config.INVERTER["max_ac_charge_kw"] <= b["max_charge_kw"]
    assert max(config.PV["kwp_sensitivity"]) <= config.INVERTER["max_pv_kw"]
