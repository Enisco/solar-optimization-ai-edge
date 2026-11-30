"""Tests for the sensitivity analysis (milestone 5, brief section 7).

The tests on regenerated inputs need data/processed/ (python -m src.build_inputs) and the
NASA POWER cache; they are skipped without them.
"""

import numpy as np
import pandas as pd
import pytest

from src import config
from src.forecast_features import target_positions
from src.forecasting import as_matrix
from src.inputs import load_scenario, scenario_prices
from src.run_sensitivity import all_jobs, job_key
from src.sensitivity import (
    REFERENCE,
    NoisyActualForecaster,
    ScaledPVForecaster,
    Variant,
    all_variants,
    variant_inputs,
    variant_plant,
    variant_prices,
)

SCENARIOS = config.SENSITIVITY["scenarios"]


def needs_inputs(scenario):
    if not (config.PROCESSED_DIR / f"{scenario}.csv").exists():
        pytest.skip("run python -m src.build_inputs first")


# ---------------------------------------------------------------------------
# Variants
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_variants_are_unique_and_skip_the_reference_level(scenario):
    variants = all_variants(scenario)
    keys = [(v.factor, v.level) for v in variants]
    assert len(keys) == len(set(keys))
    assert variants[0] == REFERENCE
    # The reference values never appear as a separate level (they are the reference run).
    assert ("fuel_price", "NGN 1,596.25/L") not in keys
    assert ("battery", "5.12 kWh") not in keys
    assert ("pv", "2.2 kWp") not in keys


def test_grid_band_reference_depends_on_scenario():
    """lagos_bandB is a Band B customer; abuja_survey (6 h/day) is no NERC band."""
    lagos = {v.level for v in all_variants("lagos_bandB") if v.factor == "grid_band"}
    survey = {v.level for v in all_variants("abuja_survey") if v.factor == "grid_band"}
    assert lagos == {"Band A", "Band C"}
    assert survey == {"Band A", "Band B", "Band C"}


def test_runs_without_forecasts_are_shared_between_variants():
    """RB-LF, RB-CC and MPC-PF do not use forecasts: a forecast-quality variant must not
    trigger new runs of them, but every variant must find all four strategies."""
    jobs = all_jobs()
    keys = {job_key(*job) for job in jobs}
    assert len(keys) == len(jobs)
    noisy = Variant("forecast_quality", "x", forecast_noise=0.1, strategies=("MPC-F",))
    assert job_key("lagos_bandB", noisy, "RB-LF") == job_key("lagos_bandB", REFERENCE, "RB-LF")
    for scenario in SCENARIOS:
        for v in all_variants(scenario):
            for strategy in ("RB-LF", "RB-CC", "MPC-F", "MPC-PF"):
                assert job_key(scenario, v, strategy) in keys


def test_every_mismatch_run_has_a_refitted_twin():
    """Each mismatched MPC-F run is compared with a refitted one in the same world."""
    for scenario in SCENARIOS:
        variants = all_variants(scenario)
        for v in variants:
            if v.grid_forecaster == "reference":
                twins = [
                    t
                    for t in variants
                    if t.world() == v.world()
                    and t.grid_forecaster == "refit"
                    and "MPC-F" in t.strategies
                    and t.forecast_noise is None
                ]
                assert twins, v


# ---------------------------------------------------------------------------
# Prices and plant
# ---------------------------------------------------------------------------
def test_prices_change_only_the_varied_factor():
    ref = scenario_prices("lagos_bandB")
    fuel = variant_prices("lagos_bandB", Variant("fuel_price", "x", petrol_ngn_per_l=2500.0))
    assert fuel.petrol_ngn_per_l == 2500.0
    assert fuel.grid_ngn_per_kwh == ref.grid_ngn_per_kwh
    band = variant_prices("lagos_bandB", Variant("grid_band", "x", grid_band="A"))
    assert band.grid_ngn_per_kwh == config.TARIFF_NGN_PER_KWH["lagos"]["A"]
    assert band.petrol_ngn_per_l == ref.petrol_ngn_per_l


def test_battery_variant_changes_capacity_only():
    plant = variant_plant(Variant("battery", "x", battery_kwh=10.24))
    ref = variant_plant(REFERENCE)
    assert plant.battery_kwh == 10.24
    assert plant.e_max == pytest.approx(10.24)
    assert plant.max_discharge_kw == ref.max_discharge_kw


# ---------------------------------------------------------------------------
# Regenerated inputs (step-1 modules and seeds)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("scenario", SCENARIOS)
def test_regenerating_at_reference_values_reproduces_the_scenario_file(scenario):
    needs_inputs(scenario)
    ref = load_scenario(scenario)
    grid = variant_inputs(scenario, Variant("e", "x", evening_factor=1.5))
    assert np.array_equal(grid["grid_on"].to_numpy(), ref["grid_on"].to_numpy())
    load = variant_inputs(scenario, Variant("f", "x", fridge_use_factor=1.5))
    np.testing.assert_allclose(load["load_kw"], ref["load_kw"], rtol=0, atol=1e-12)


def test_fridge_use_factor_scales_critical_load_only():
    needs_inputs("lagos_bandB")
    ref = load_scenario("lagos_bandB")
    df = variant_inputs("lagos_bandB", Variant("f", "x", fridge_use_factor=1.8))
    np.testing.assert_allclose(df["load_critical_kw"], ref["load_critical_kw"] * 1.8 / 1.5)
    np.testing.assert_allclose(df["load_noncritical_kw"], ref["load_noncritical_kw"])
    np.testing.assert_allclose(df["load_kw"], df["load_critical_kw"] + df["load_noncritical_kw"])


def test_outage_variant_changes_outage_length():
    needs_inputs("lagos_bandB")
    ref = load_scenario("lagos_bandB")
    df = variant_inputs("lagos_bandB", Variant("o", "x", outage_multiplier=2.0))

    def mean_outage(g):
        g = g.to_numpy()
        starts = ((g[1:] == 0) & (g[:-1] == 1)).sum()
        return (g == 0).sum() / starts

    assert mean_outage(df["grid_on"]) > 1.5 * mean_outage(ref["grid_on"])
    assert np.array_equal(df["pv_kw"], ref["pv_kw"])


def test_pv_variant_scales_pv_and_clearsky():
    needs_inputs("abuja_survey")
    ref = load_scenario("abuja_survey")
    df = variant_inputs("abuja_survey", Variant("pv", "x", pv_kwp=3.3))
    np.testing.assert_allclose(df["pv_kw"], ref["pv_kw"] * 1.5)
    np.testing.assert_allclose(df["pv_clearsky_kw"], ref["pv_clearsky_kw"] * 1.5)
    assert np.array_equal(df["grid_on"], ref["grid_on"])


# ---------------------------------------------------------------------------
# Forecasters of the variants (toy data, no fitted models needed)
# ---------------------------------------------------------------------------
def toy_frame(days=12):
    index = pd.date_range("2025-01-01", periods=24 * days, freq="h", tz=config.TIMEZONE)
    hours = index.hour.to_numpy()
    sun = np.clip(np.sin(np.pi * (hours - 6) / 12), 0, None)
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "pv_kw": 1.5 * sun * rng.uniform(0.5, 1.0, len(index)),
            "pv_clearsky_kw": 2.0 * sun,
            "load_critical_kw": rng.uniform(0.2, 0.4, len(index)),
            "load_noncritical_kw": rng.uniform(0.0, 0.1, len(index)),
            "grid_on": rng.integers(0, 2, len(index)),
        },
        index=index,
    )
    df["load_kw"] = df["load_critical_kw"] + df["load_noncritical_kw"]
    return df


class ConstantGrid:
    def predict(self, df, issue_pos):
        return np.full((len(issue_pos), config.FORECAST["horizon_h"]), 0.7)


def noisy(level, grid=None, seed=1):
    scales = {"load_critical_kw": 0.3, "load_noncritical_kw": 0.05}
    return NoisyActualForecaster(level, 2.2, scales, grid, seed)


def test_noise_free_forecast_is_the_actual_future():
    df = toy_frame()
    pos = np.array([200, 201, 230])
    m = noisy(0.0).predict_matrix(df, pos)
    targets = target_positions(pos)
    for column in ("pv_kw", "load_critical_kw", "load_noncritical_kw"):
        np.testing.assert_allclose(m[column], as_matrix(df[column].to_numpy()[targets]))
    np.testing.assert_array_equal(m["p_grid_on"], as_matrix(df["grid_on"].to_numpy()[targets]))


def test_noisy_forecast_keeps_night_pv_zero_and_is_reproducible():
    df = toy_frame()
    pos = np.arange(170, 240)
    m = noisy(0.2, grid=ConstantGrid()).predict_matrix(df, pos)
    night = as_matrix(df["pv_clearsky_kw"].to_numpy()[target_positions(pos)]) <= 0
    assert (m["pv_kw"][night] == 0).all()
    assert (m["pv_kw"] >= 0).all() and (m["load_critical_kw"] >= 0).all()
    assert (m["p_grid_on"] == 0.7).all()  # grid comes from the given grid model
    again = noisy(0.2, grid=ConstantGrid()).predict_matrix(df, pos)
    np.testing.assert_array_equal(m["load_critical_kw"], again["load_critical_kw"])
    actual = as_matrix(df["load_critical_kw"].to_numpy()[target_positions(pos)])
    errors = m["load_critical_kw"] - actual
    assert np.std(errors) == pytest.approx(0.2 * 0.3, rel=0.1)


def test_scaled_pv_forecaster_scales_the_reference_forecast():
    class EchoPV:
        """Forecasts the PV of the frame it is given, so the scaling is visible."""

        def predict_matrix(self, df, issue_pos):
            targets = target_positions(issue_pos)
            return {"pv_kw": as_matrix(df["pv_kw"].to_numpy()[targets]), "seen": df}

    df = toy_frame()
    big = df.assign(pv_kw=df["pv_kw"] * 1.5, pv_clearsky_kw=df["pv_clearsky_kw"] * 1.5)
    pos = np.array([200])
    out = ScaledPVForecaster(EchoPV(), 1.5).predict_matrix(big, pos)
    np.testing.assert_allclose(out["seen"]["pv_kw"], df["pv_kw"])  # model sees 2.2 kWp
    np.testing.assert_allclose(out["pv_kw"], as_matrix(big["pv_kw"].to_numpy()[200 + 1 : 225]))
