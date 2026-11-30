"""Forecast features (brief, section 6.3), built only from what is known at issue time.

A forecast is issued at the start of hour t (the "issue time"). Hour t itself is observed
(the inverter measures it, see simulator.Observation), so data up to and including hour t
may be used. The forecast covers the target hours t+1 .. t+24 ("lead" 1 .. 24).

Every feature row describes one (issue time, lead) pair. Rows are ordered issue by issue:
(t0, lead 1), (t0, lead 2), ..., (t0, lead 24), (t1, lead 1), ...

What a feature may use:
- calendar and clear-sky PV of the target hour: known in advance (astronomy);
- temperature of the target hour: a synthetic forecast = actual + N(0, 1 C) noise
  (ASSUMPTION, brief 6.3; there is no numerical weather prediction input);
- PV, load and grid state only at hours <= t.

Positions are row numbers in the hourly input frame (0, 1, 2, ...), so "t - 24" means the
same hour yesterday.
"""

import numpy as np
import pandas as pd

from src import config

HORIZON = config.FORECAST["horizon_h"]
LEADS = np.arange(1, HORIZON + 1)
WEEK_H = 168  # the longest lag used (load, same hour last week)
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def issue_positions(index, years):
    """Issue positions t whose 24 targets all fall in `years` and whose lags exist.

    Lags reach back up to one week before the first target, into earlier data if needed
    (that data is known at issue time, so this is not leakage).
    """
    pos = np.arange(WEEK_H, len(index) - HORIZON)
    in_years = np.isin(index.year[pos], years) & np.isin(index.year[pos + HORIZON], years)
    return pos[in_years]


def target_positions(issue_pos):
    """Positions of the targets t+1 .. t+24 for every issue position t (issue by issue)."""
    issue_pos = np.asarray(issue_pos)
    return (issue_pos[:, None] + LEADS[None, :]).ravel()


def lagged(values, issue_pos, lag):
    """Value at (target - lag) for every pair. Refuses to look past the issue time."""
    issue_pos = np.asarray(issue_pos)
    source = target_positions(issue_pos) - lag
    if (source > np.repeat(issue_pos, HORIZON)).any():
        raise ValueError(f"a lag of {lag} h would use data after the issue time")
    return values[source]


def at_issue(values, issue_pos):
    """Value at the issue hour itself, repeated for the 24 leads."""
    return np.repeat(values[np.asarray(issue_pos)], HORIZON)


def calendar(times):
    """Hour of day, weekday and day of year (as sin/cos, so 31 Dec sits next to 1 Jan)."""
    angle = 2 * np.pi * (times.day_of_year.to_numpy() - 1) / 365.25
    return {
        "hour": times.hour.to_numpy(),
        "weekday": times.day_of_week.to_numpy(),
        "doy_sin": np.sin(angle),
        "doy_cos": np.cos(angle),
    }


def latest_clearsky_index(df):
    """Clear-sky index (PV / clear-sky PV) of the latest sunny-enough hour, at every hour.

    Hours with little clear-sky PV (night, dawn, dusk) carry the last daytime value
    forward. The value at hour t uses only hours <= t.
    """
    min_cs = config.FORECAST["csi_min_clearsky_fraction"] * config.PV["kwp"]
    sunny = df["pv_clearsky_kw"] >= min_cs
    csi = (df["pv_kw"] / df["pv_clearsky_kw"]).where(sunny)
    return csi.clip(upper=config.FORECAST["csi_max"]).ffill().to_numpy()


def solar_features(df, issue_pos):
    """Features of the PV model (brief 6.3) for every (issue, lead) pair."""
    target = target_positions(issue_pos)
    cal = calendar(df.index[target])
    return pd.DataFrame(
        {
            "hour": cal["hour"],
            "doy_sin": cal["doy_sin"],
            "doy_cos": cal["doy_cos"],
            "clearsky_kw": df["pv_clearsky_kw"].to_numpy()[target],
            "lead": np.tile(LEADS, len(issue_pos)),
            "csi_latest": at_issue(latest_clearsky_index(df), issue_pos),
            "pv_yesterday": lagged(df["pv_kw"].to_numpy(), issue_pos, 24),
        }
    )


def temperature_noise(issue_times):
    """Error of the synthetic temperature forecast, N(0, 1 C), for 24 leads per issue.

    Each issue time has its own reproducible random draw (seeded by config.SEED and the
    issue hour), so the same forecast comes out whatever order forecasts are made in.
    """
    sd = config.FORECAST["temp_noise_sd_c"]
    hours = (pd.DatetimeIndex(issue_times) - EPOCH) // pd.Timedelta(hours=1)
    draws = [np.random.default_rng([config.SEED, int(h)]).normal(0.0, sd, HORIZON) for h in hours]
    return np.concatenate(draws) if draws else np.empty(0)


def load_features(df, issue_pos, column):
    """Features of a load model (brief 6.3) for one load column, every (issue, lead) pair."""
    target = target_positions(issue_pos)
    cal = calendar(df.index[target])
    values = df[column].to_numpy()
    temp = df["temp_air"].to_numpy()[target] + temperature_noise(df.index[issue_pos])
    return pd.DataFrame(
        {
            "hour": cal["hour"],
            "weekday": cal["weekday"],
            "temp_forecast_c": temp,
            "lag_24h": lagged(values, issue_pos, 24),
            "lag_168h": lagged(values, issue_pos, WEEK_H),
        }
    )
