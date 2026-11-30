"""Tests for the forecasters (brief, section 6.3), including the no-leakage test.

"No leakage" means a forecast issued at hour t uses only what is known at t: PV, load and
grid state up to and including hour t (hour t is observed, see simulator.Observation),
plus values known in advance for the target hours (calendar, clear-sky PV, and the
synthetic temperature forecast). The tests build small synthetic data, so no file is needed.
"""

import numpy as np
import pandas as pd
import pytest

from src import config
from src.forecast_features import (
    HORIZON,
    issue_positions,
    lagged,
    load_features,
    solar_features,
    target_positions,
    temperature_noise,
)
from src.forecasting import (
    LOAD_COLUMNS,
    GridMarkovModel,
    LoadModel,
    ScenarioForecaster,
    fit_grid_climatology,
    fit_grid_markov,
    fit_load_column,
    fit_solar,
    known_at_issue,
)

SMALL_HGB = {"learning_rate": 0.1, "max_leaf_nodes": 7, "max_iter": 20}
OBSERVED_LATER = ["pv_kw", "load_critical_kw", "load_noncritical_kw", "load_kw", "grid_on"]


def synthetic_inputs(days=60, seed=1):
    """Hourly frame with the columns of a scenario file (made-up but plausible values)."""
    rng = np.random.default_rng(seed)
    index = pd.date_range("2024-11-15", periods=24 * days, freq="h", tz=config.TIMEZONE)
    sun = np.clip(np.sin(np.pi * (index.hour.to_numpy() - 6) / 12), 0, None)
    clearsky = 1.6 * sun
    pv = clearsky * rng.uniform(0.3, 1.1, len(index))
    lc = 0.25 + 0.05 * rng.standard_normal(len(index))
    ln = 0.05 * (index.hour.to_numpy() >= 8) * rng.uniform(0.5, 1.5, len(index))
    grid = (rng.random(len(index)) < 0.7).astype(int)
    return pd.DataFrame(
        {
            "pv_kw": pv,
            "pv_clearsky_kw": clearsky,
            "load_critical_kw": lc,
            "load_noncritical_kw": ln,
            "load_kw": lc + ln,
            "grid_on": grid,
            "temp_air": 27 + 3 * sun + rng.standard_normal(len(index)),
            "ghi": 900 * sun,
        },
        index=index,
    )


def scramble_after(df, pos, seed=99):
    """Copy of df where every value observed only after hour `pos` is replaced by noise."""
    out = df.copy()
    rng = np.random.default_rng(seed)
    later = out.index > out.index[pos]
    for c in OBSERVED_LATER:
        out[c] = out[c].astype(float)
        out.loc[later, c] = rng.uniform(0, 5, later.sum())
    return out


@pytest.fixture(scope="module")
def data():
    return synthetic_inputs()


@pytest.fixture(scope="module")
def forecaster(data):
    years = [2024, 2025]
    return ScenarioForecaster(
        solar=fit_solar(data, years, SMALL_HGB),
        load=LoadModel({c: fit_load_column(data, years, SMALL_HGB, c) for c in LOAD_COLUMNS}),
        grid=fit_grid_markov(data, years),
    )


# ---------------------------------------------------------------------------
# No leakage
# ---------------------------------------------------------------------------
def test_features_do_not_change_when_the_future_changes(data):
    """Features of an issue at hour t are identical if everything after t is scrambled."""
    for pos in [200, 500, 1000]:
        future_scrambled = scramble_after(data, pos)
        pd.testing.assert_frame_equal(
            solar_features(data, [pos]), solar_features(future_scrambled, [pos])
        )
        for c in LOAD_COLUMNS:
            pd.testing.assert_frame_equal(
                load_features(data, [pos], c), load_features(future_scrambled, [pos], c)
            )


def test_forecasts_do_not_change_when_the_future_changes(data, forecaster):
    for pos in [200, 777, 1100]:
        a = forecaster.predict_matrix(data, [pos])
        b = forecaster.predict_matrix(scramble_after(data, pos), [pos])
        for name in a:
            np.testing.assert_array_equal(a[name], b[name])


def test_forecaster_api_hides_the_future_and_matches_batch(data, forecaster):
    """The hourly API sees no PV/load/grid after t, and agrees with the batch forecasts."""
    pos = 600
    t = data.index[pos]
    window = known_at_issue(data, t)
    later = window.index > t
    assert later.sum() == HORIZON
    assert window.loc[later, OBSERVED_LATER].isna().all().all()
    assert window.loc[~later, OBSERVED_LATER].notna().all().all()

    f = forecaster.forecast(data, t)
    assert list(f.times) == list(data.index[pos + 1 : pos + 1 + HORIZON])
    batch = forecaster.predict_matrix(data, [pos])
    np.testing.assert_allclose(f.pv_kw, batch["pv_kw"][0])
    np.testing.assert_allclose(f.load_critical_kw, batch["load_critical_kw"][0])
    np.testing.assert_allclose(f.load_noncritical_kw, batch["load_noncritical_kw"][0])
    np.testing.assert_allclose(f.p_grid_on, batch["p_grid_on"][0])
    assert (f.pv_kw >= 0).all() and (f.load_kw >= 0).all()
    assert ((f.p_grid_on >= 0) & (f.p_grid_on <= 1)).all()


def test_a_lag_shorter_than_the_lead_is_refused():
    values = np.arange(1000.0)
    with pytest.raises(ValueError):
        lagged(values, [500], 12)  # lead 24 would need hour t + 12: the future
    assert lagged(values, [500], 24)[-1] == 500  # lead 24, same hour yesterday = hour t


def test_issue_positions_keep_targets_inside_the_years(data):
    pos = issue_positions(data.index, [2024])
    targets = data.index[target_positions(pos)]
    assert (targets.year == 2024).all()
    assert pos.min() >= 168  # one week of history for the weekly lag


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
def test_pv_forecast_is_zero_without_sun(data, forecaster):
    pos = issue_positions(data.index, [2024, 2025])[:50]
    pv = forecaster.solar.predict(data, pos)
    night = data["pv_clearsky_kw"].to_numpy()[target_positions(pos)].reshape(-1, HORIZON) == 0
    assert (pv[night] == 0).all()


def test_temperature_noise_is_reproducible_and_about_one_degree(data):
    times = data.index[:500]
    a, b = temperature_noise(times), temperature_noise(times)
    np.testing.assert_array_equal(a, b)
    assert len(a) == 500 * HORIZON
    assert abs(a.std() - config.FORECAST["temp_noise_sd_c"]) < 0.05
    assert len(np.unique(a)) == len(a)  # a fresh draw for every issue time and lead
    # The noise of one issue time does not depend on which other issues are forecast.
    np.testing.assert_array_equal(temperature_noise(times[7:8]), a[7 * HORIZON : 8 * HORIZON])


def test_markov_counts_with_laplace_smoothing():
    """Hand-made case: at 00:00 the grid goes on->off 1 time out of 3 (one January)."""
    index = pd.date_range("2024-01-01", periods=24 * 3, freq="h", tz=config.TIMEZONE)
    grid = np.ones(len(index), dtype=int)
    grid[24] = 1  # day 2, 00:00 on ...
    grid[25] = 0  # ... and off at 01:00
    df = pd.DataFrame({"grid_on": grid}, index=index)
    model = fit_grid_markov(df, [2024], alpha=1.0)
    # From 00:00 in January: 3 hours on, 1 of them followed by off.
    assert model.p_fail[0, 0] == pytest.approx((1 + 1) / (3 + 2))
    # From 01:00: 1 hour off (day 2), followed by on.
    assert model.p_restore[1, 0] == pytest.approx((1 + 1) / (1 + 2))
    # A state never seen gets 1/2 (no information).
    assert model.p_restore[5, 0] == pytest.approx(0.5)


def test_markov_propagation_from_the_observed_state():
    index = pd.date_range("2024-01-01", periods=48, freq="h", tz=config.TIMEZONE)
    df = pd.DataFrame({"grid_on": np.zeros(48, dtype=int)}, index=index)
    p_fail, p_restore = np.full((24, 12), 0.1), np.full((24, 12), 0.5)
    p = GridMarkovModel(p_fail, p_restore).predict(df, [0])[0]
    assert p[0] == pytest.approx(0.5)  # off now: P(on next hour) = P(restore)
    assert p[1] == pytest.approx(0.5 * 0.9 + 0.5 * 0.5)
    steady = 0.5 / (0.5 + 0.1)  # long-run availability of this chain
    assert p[-1] == pytest.approx(steady, abs=1e-6)


def test_grid_climatology_is_the_hourly_share_on(data):
    clim = fit_grid_climatology(data, [2024, 2025])
    expected = data["grid_on"].groupby(data.index.hour).mean().to_numpy()
    np.testing.assert_allclose(clim.by_hour, expected)
