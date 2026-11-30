"""Forecasting models (brief, section 6.3) and the forecaster the MPC calls every hour.

Three forecasts, each for the next 24 hours, issued at the start of every hour:
- PV: one gradient-boosting model (HistGradientBoostingRegressor) for all 24 leads, with
  the lead as a feature ("direct multi-horizon"). Baselines: persistence (same hour
  yesterday) and climatology (hour x month mean).
- Load: two gradient-boosting models, critical and non-critical load.
  Baseline: seasonal naive (same hour yesterday).
- Grid: probability that the grid is on, from a two-state Markov chain whose hour x month
  transition probabilities are counted on past data (with Laplace smoothing) and
  propagated from the grid state observed now. Baseline: hour-of-day climatology.

The grid data are SYNTHETIC (a Markov chain of the same kind, step 1), so the Markov
forecaster is close to ideal here; see the model-mismatch test in run_forecasts.

Use in the MPC (milestone 4):
    fc = load_forecaster("lagos_bandA")            # models fitted on 2021-2024
    f = fc.forecast(inputs, issue_time)            # a Forecast for t+1 .. t+24
    f.pv_kw, f.load_critical_kw, f.load_noncritical_kw, f.p_grid_on
"""

from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from src import config
from src.forecast_features import (
    HORIZON,
    issue_positions,
    lagged,
    load_features,
    solar_features,
    target_positions,
)

LOAD_COLUMNS = ("load_critical_kw", "load_noncritical_kw")
# Columns that are known in advance for the target hours. temp_air is included only
# because the synthetic temperature forecast is built from it (actual + noise).
KNOWN_IN_ADVANCE = ("pv_clearsky_kw", "temp_air")
# Grid state transitions (state now, state next hour); 1 = on, 0 = off.
TRANSITIONS = {"on_off": (1, 0), "on_on": (1, 1), "off_on": (0, 1), "off_off": (0, 0)}
STAGES = {"validation": config.TRAIN_YEARS, "final": config.FINAL_TRAIN_YEARS}


def as_matrix(values):
    """Reshape a flat (issue, lead) vector into one row per issue, one column per lead."""
    return np.asarray(values, dtype=float).reshape(-1, HORIZON)


def fit_hgb(features, target, params):
    """Fit one gradient-boosting regressor with the fixed settings of config plus `params`."""
    model = HistGradientBoostingRegressor(
        random_state=config.SEED, **config.FORECAST["hgb_fixed"], **params
    )
    return model.fit(features, target)


# ---------------------------------------------------------------------------
# PV
# ---------------------------------------------------------------------------
@dataclass
class SolarModel:
    """Gradient-boosting PV forecaster (kW for the PV size in config)."""

    model: HistGradientBoostingRegressor

    def predict(self, df, issue_pos):
        x = solar_features(df, issue_pos)
        y = np.clip(self.model.predict(x), 0.0, None)
        y[x["clearsky_kw"].to_numpy() <= 0] = 0.0  # no sun, no PV (known in advance)
        return as_matrix(y)


def fit_solar(df, years, params):
    """Fit the PV model on all (issue, lead) pairs of `years` whose target hour has sun."""
    pos = issue_positions(df.index, years)
    x = solar_features(df, pos)
    y = df["pv_kw"].to_numpy()[target_positions(pos)]
    day = x["clearsky_kw"].to_numpy() > 0
    return SolarModel(fit_hgb(x[day], y[day], params))


def pv_persistence(df, issue_pos):
    """Baseline: PV of the same hour yesterday."""
    return as_matrix(lagged(df["pv_kw"].to_numpy(), issue_pos, 24))


@dataclass
class HourMonthClimatology:
    """Baseline: mean of a column by hour of day and month, from the fitting years."""

    table: pd.Series  # indexed by (hour, month)

    def predict(self, df, issue_pos):
        times = df.index[target_positions(issue_pos)]
        keys = pd.MultiIndex.from_arrays([times.hour, times.month])
        return as_matrix(self.table.reindex(keys).to_numpy())


def fit_climatology(df, years, column):
    past = df[np.isin(df.index.year, years)]
    return HourMonthClimatology(past[column].groupby([past.index.hour, past.index.month]).mean())


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
@dataclass
class LoadModel:
    """Two gradient-boosting load forecasters: critical and non-critical (kW)."""

    models: dict  # load column -> fitted regressor

    def predict(self, df, issue_pos):
        """Dict load column -> forecast matrix (issues x 24 leads)."""
        out = {}
        for column, model in self.models.items():
            y = model.predict(load_features(df, issue_pos, column))
            out[column] = as_matrix(np.clip(y, 0.0, None))
        return out


def fit_load_column(df, years, params, column):
    """Fit one load model (column = critical or non-critical) on all pairs of `years`."""
    pos = issue_positions(df.index, years)
    y = df[column].to_numpy()[target_positions(pos)]
    return fit_hgb(load_features(df, pos, column), y, params)


def predict_load_column(model, df, issue_pos, column):
    """Forecast matrix of one fitted load model (used while tuning)."""
    return LoadModel({column: model}).predict(df, issue_pos)[column]


def load_seasonal_naive(df, issue_pos, column):
    """Baseline: load of the same hour yesterday."""
    return as_matrix(lagged(df[column].to_numpy(), issue_pos, 24))


# ---------------------------------------------------------------------------
# Grid availability
# ---------------------------------------------------------------------------
@dataclass
class GridMarkovModel:
    """P(grid on) from a two-state Markov chain with hour-of-day x month transitions.

    p_fail[h, m]    = P(off at the next hour | on at hour h of month m)
    p_restore[h, m] = P(on at the next hour | off at hour h of month m)
    (h = 0..23, m = 0..11)
    """

    p_fail: np.ndarray
    p_restore: np.ndarray

    def predict(self, df, issue_pos):
        """Propagate P(on) from the state observed at the issue hour, 24 steps ahead."""
        issue_pos = np.asarray(issue_pos)
        p_on = df["grid_on"].to_numpy(float)[issue_pos]  # observed now: 0 or 1
        out = np.empty((len(issue_pos), HORIZON))
        for k in range(HORIZON):
            now = df.index[issue_pos + k]  # the hour the transition starts from
            h, m = now.hour.to_numpy(), now.month.to_numpy() - 1
            p_on = p_on * (1 - self.p_fail[h, m]) + (1 - p_on) * self.p_restore[h, m]
            out[:, k] = p_on
        return out


def count_transitions(grid_on, index, years):
    """Counts of (on->on, on->off, off->on, off->off) by hour and month, inside `years`."""
    g = np.asarray(grid_on, dtype=int)
    both = np.isin(index.year[:-1], years) & np.isin(index.year[1:], years)
    h, m = index.hour[:-1][both], index.month[:-1][both] - 1
    now, nxt = g[:-1][both], g[1:][both]
    counts = {}
    for name, (a, b) in TRANSITIONS.items():
        sel = (now == a) & (nxt == b)
        c = np.zeros((24, 12))
        np.add.at(c, (h[sel], m[sel]), 1)  # add 1 for every transition of this kind
        counts[name] = c
    return counts


def fit_grid_markov(df, years, alpha=None):
    """Transition probabilities by hour and month, with Laplace (add-alpha) smoothing."""
    alpha = config.FORECAST["laplace_alpha"] if alpha is None else alpha
    c = count_transitions(df["grid_on"], df.index, years)
    p_fail = (c["on_off"] + alpha) / (c["on_off"] + c["on_on"] + 2 * alpha)
    p_restore = (c["off_on"] + alpha) / (c["off_on"] + c["off_off"] + 2 * alpha)
    return GridMarkovModel(p_fail, p_restore)


@dataclass
class HourClimatology:
    """Baseline: P(grid on) = share of hours the grid was on at that hour of day."""

    by_hour: np.ndarray  # 24 values

    def predict(self, df, issue_pos):
        return as_matrix(self.by_hour[df.index[target_positions(issue_pos)].hour])


def fit_grid_climatology(df, years):
    past = df[np.isin(df.index.year, years)]
    return HourClimatology(past["grid_on"].groupby(past.index.hour).mean().to_numpy())


# ---------------------------------------------------------------------------
# The forecaster the MPC calls
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Forecast:
    """24 h forecast issued at `issue_time` for the hours in `times` (t+1 .. t+24)."""

    issue_time: pd.Timestamp
    times: pd.DatetimeIndex
    pv_kw: np.ndarray
    load_critical_kw: np.ndarray
    load_noncritical_kw: np.ndarray
    p_grid_on: np.ndarray

    @property
    def load_kw(self):
        return self.load_critical_kw + self.load_noncritical_kw


def known_at_issue(inputs, issue_time):
    """The part of `inputs` the forecaster may see at `issue_time`.

    Hours up to and including the issue hour: everything. The 24 target hours: only the
    columns known in advance (clear-sky PV, and temperature for the synthetic forecast);
    PV, load and grid state are blanked out. Older hours than a week are not needed.
    """
    pos = inputs.index.get_loc(issue_time)
    start = pos - (HORIZON + 168)  # enough history for every lag
    if start < 0 or pos + HORIZON >= len(inputs):
        raise ValueError("issue time too close to the start or end of the data")
    window = inputs.iloc[start : pos + HORIZON + 1].copy()
    future = window.index > issue_time
    hidden = [c for c in window.columns if c not in KNOWN_IN_ADVANCE]
    window.loc[future, hidden] = np.nan
    return window


@dataclass
class ScenarioForecaster:
    """PV, load and grid forecasters for one scenario, fitted on one set of years."""

    solar: SolarModel
    load: LoadModel
    grid: GridMarkovModel

    def predict_matrix(self, df, issue_pos):
        """Batch forecasts for many issue positions (used for evaluation)."""
        loads = self.load.predict(df, issue_pos)
        return {
            "pv_kw": self.solar.predict(df, issue_pos),
            "load_critical_kw": loads["load_critical_kw"],
            "load_noncritical_kw": loads["load_noncritical_kw"],
            "p_grid_on": self.grid.predict(df, issue_pos),
        }

    def forecast(self, inputs, issue_time):
        """One 24 h forecast issued at `issue_time`, seeing only what is known then."""
        window = known_at_issue(inputs, issue_time)
        issue_pos = [window.index.get_loc(issue_time)]
        m = self.predict_matrix(window, issue_pos)
        return Forecast(
            issue_time=issue_time,
            times=window.index[issue_pos[0] + 1 :],
            **{name: values[0] for name, values in m.items()},
        )


# ---------------------------------------------------------------------------
# Saving and loading (joblib)
# ---------------------------------------------------------------------------
def model_path(kind, key, stage):
    """results/models/<stage>/<kind>_<key>.joblib, e.g. final/solar_lagos.joblib."""
    return config.MODELS_DIR / stage / f"{kind}_{key}.joblib"


def save_model(model, kind, key, stage):
    path = model_path(kind, key, stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)
    return path


def load_forecaster(scenario, stage="final"):
    """The saved forecaster of a scenario (run `python -m src.run_forecasts` first).

    stage "final": fitted on 2021-2024, for the 2025 test runs.
    stage "validation": fitted on 2021-2023, for choosing MPC settings on 2024.
    """
    site = config.SCENARIOS[scenario]["site"]
    return ScenarioForecaster(
        solar=joblib.load(model_path("solar", site, stage)),
        load=joblib.load(model_path("load", site, stage)),
        grid=joblib.load(model_path("grid", scenario, stage)),
    )
