"""Synthetic grid availability: a two-state Markov chain by hour of day and month.

Each hour the grid is either on (1) or off (0).
- P(on -> off) at hour h of month m = base * month_factor[m] * evening_factor (18-23 h)
- P(off -> on) = 1 / mean_outage_h, so outages last mean_outage_h hours on average.
`base` is found by bisection so that the expected grid hours per day over the whole
period equal the scenario's target (NERC band minimum, or the PeopleSuN survey median).

These data are SYNTHETIC. They are calibrated to NERC band hours and PeopleSuN patterns,
not measured on real feeders.

Run: python -m src.outages   (prints a summary per scenario)
"""
import json

import numpy as np
import pandas as pd

from src import config


def month_factors(amplitude=None):
    """Hazard multiplier per month (index 0 = January) from PeopleSuN worst-month shares."""
    amplitude = config.OUTAGE["seasonal_amplitude"] if amplitude is None else amplitude
    summary = json.loads((config.PROCESSED_DIR / "peoplesun_summary.json").read_text())
    share = np.array(list(summary["worst_month_share"].values()))
    return 1 + amplitude * (share / share.mean() - 1)


def hazard_shape(index, evening_factor, amplitude=None):
    """Relative P(on -> off) for every hour of `index` (before scaling by `base`)."""
    month = month_factors(amplitude)[index.month - 1]
    evening = np.where(np.isin(index.hour, config.OUTAGE["evening_hours"]), evening_factor, 1.0)
    return month * evening


def expected_availability(p_fail, p_restore):
    """Propagate P(grid on) hour by hour from the long-run start; return the mean."""
    p_on = p_restore / (p_restore + p_fail.mean())
    total = 0.0
    for pf in p_fail:
        total += p_on
        p_on = p_on * (1 - pf) + (1 - p_on) * p_restore
    return total / len(p_fail)


def calibrate(index, target_hours, mean_outage_h, evening_factor, amplitude=None):
    """Find P(on -> off) per hour so the expected grid hours per day match the target."""
    shape = hazard_shape(index, evening_factor, amplitude)
    p_restore = 1.0 / mean_outage_h
    target = target_hours / 24.0
    lo, hi = 0.0, 1.0 / shape.max()
    for _ in range(50):
        base = (lo + hi) / 2
        if expected_availability(base * shape, p_restore) > target:
            lo = base
        else:
            hi = base
    return np.clip(base * shape, 0, 1), p_restore


def simulate_grid(index, target_hours, mean_outage_h, seed,
                  evening_factor=None, amplitude=None):
    """Sample a grid on/off series (1 = on) for every hour of `index`."""
    evening_factor = config.OUTAGE["evening_factor"] if evening_factor is None else evening_factor
    p_fail, p_restore = calibrate(index, target_hours, mean_outage_h, evening_factor, amplitude)
    rng = np.random.default_rng(seed)
    u = rng.random(len(index))
    state = np.empty(len(index), dtype=int)
    on = u[0] < target_hours / 24.0
    for t in range(len(index)):
        state[t] = int(on)
        on = (u[t] >= p_fail[t]) if on else (u[t] < p_restore)
    return pd.Series(state, index=index, name="grid_on")


def outage_stats(grid_on):
    """Grid hours per day, outages per day and mean outage length."""
    g = grid_on.to_numpy()
    days = len(g) / 24
    starts = int(((g[1:] == 0) & (g[:-1] == 1)).sum() + (g[0] == 0))
    off_hours = int((g == 0).sum())
    return {
        "grid_h_per_day": g.sum() / days,
        "outages_per_day": starts / days,
        "mean_outage_h": off_hours / starts if starts else 0.0,
    }


def main():
    index = pd.date_range(f"{config.YEARS[0]}-01-01", f"{config.YEARS[-1]}-12-31 23:00",
                          freq="h", tz=config.TIMEZONE)
    for i, (name, sc) in enumerate(config.SCENARIOS.items()):
        g = simulate_grid(index, sc["target_hours"], sc["mean_outage_h"], config.SEED + 100 + i)
        s = outage_stats(g[g.index.year == config.TEST_YEAR])
        print(f"{name:<13} " + "  ".join(f"{k} {v:.2f}" for k, v in s.items()))


if __name__ == "__main__":
    main()
