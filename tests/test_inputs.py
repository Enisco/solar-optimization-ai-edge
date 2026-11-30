"""Tests for step 1 (inputs). Run: python -m pytest -q"""
import numpy as np
import pandas as pd
import pytest

from src import config
from src.load_profile import generate_load, overlap
from src.outages import calibrate, expected_availability, outage_stats, simulate_grid

ONE_YEAR = pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h", tz=config.TIMEZONE)


def test_overlap_covers_fractional_hours():
    f = overlap(7.5, 9.0)
    assert f[7] == pytest.approx(0.5) and f[8] == pytest.approx(1.0)
    assert f.sum() == pytest.approx(1.5)


def test_overlap_wraps_past_midnight():
    f = overlap(21.0, 31.0)          # 21:00 to 07:00
    assert f.sum() == pytest.approx(10.0)
    assert f[22] == 1 and f[3] == 1 and f[12] == 0


@pytest.mark.parametrize("target, duration", [(20, 2), (16, 3), (6, 8)])
def test_outage_calibration_hits_target(target, duration):
    p_fail, p_restore = calibrate(ONE_YEAR, target, duration, evening_factor=1.5)
    assert expected_availability(p_fail, p_restore) * 24 == pytest.approx(target, abs=0.01)


def test_outage_series_is_binary_and_close_to_target():
    g = simulate_grid(ONE_YEAR, 16, 3, seed=1)
    assert set(np.unique(g)) <= {0, 1}
    stats = outage_stats(g)
    assert abs(stats["grid_h_per_day"] - 16) < 1.0
    assert abs(stats["mean_outage_h"] - 3) < 0.5


def test_outages_are_reproducible():
    a = simulate_grid(ONE_YEAR, 16, 3, seed=config.SEED)
    b = simulate_grid(ONE_YEAR, 16, 3, seed=config.SEED)
    assert a.equals(b)


def test_load_is_reproducible_and_sane():
    weather = pd.DataFrame({"temp_air": 27.0}, index=ONE_YEAR)
    a = generate_load(weather, seed=config.SEED)
    b = generate_load(weather, seed=config.SEED)
    pd.testing.assert_frame_equal(a, b)
    assert (a >= 0).all().all()
    assert np.allclose(a["load_kw"], a["load_critical_kw"] + a["load_noncritical_kw"])
    assert 4 < a["load_kw"].sum() / 365 < 10          # kWh/day for a small shop


def test_processed_files_if_built():
    path = config.PROCESSED_DIR / "lagos_bandA.csv"
    if not path.exists():
        pytest.skip("run python -m src.build_inputs first")
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    assert len(df) == 43824                       # 2021-2025, hourly
    assert not df.isna().any().any()
    night = df[df.index.hour.isin([0, 1, 2, 3, 22, 23])]
    assert night["pv_kw"].max() == 0
    assert df["pv_kw"].max() <= config.PV["kwp"]
