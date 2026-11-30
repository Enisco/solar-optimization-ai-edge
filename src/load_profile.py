"""Hourly electricity demand of the reference provision store.

A bottom-up, stochastic profile in the spirit of RAMP (Lombardi et al., 2019): each
appliance is switched on for a random number of hours inside its usual time window,
and opening hours vary a little from day to day.

- Critical load: refrigeration (chest freezers + display cooler). Runs 24 h. Energy
  follows the datasheet rating x use factor, rises with ambient temperature
  (heat gain proportional to ambient minus setpoint) and is higher while the shop is
  open (door openings).
- Non-critical load: lights, fan, phone charging, POS/router, security light.

Run: python -m src.load_profile   (prints daily energy for Lagos and Abuja)
"""

import numpy as np
import pandas as pd

from src import config

HOURS = np.arange(24)


def overlap(start, end):
    """Fraction of each clock hour 0..23 covered by the interval [start, end).

    Times are in hours from midnight. An interval past 24 wraps to the morning of the
    same day (a simplification: neighbouring days look alike).
    """
    out = np.zeros(24)
    for s, e in ((start, min(end, 24.0)), (0.0, max(end - 24.0, 0.0))):
        if e > s:
            out += np.clip(np.minimum(HOURS + 1, e) - np.maximum(HOURS, s), 0, 1)
    return np.minimum(out, 1.0)


def opening_times(dates, rng):
    """Random opening and closing time (hours) for each day."""
    open_h = np.where(
        dates.day_of_week == 6, config.SHOP["sunday_open_hour"], config.SHOP["open_hour"]
    )
    sd = config.SHOP["hours_jitter_sd"]
    open_h = open_h + rng.normal(0, sd, len(dates))
    close_h = config.SHOP["close_hour"] + rng.normal(0, sd, len(dates))
    return np.clip(open_h, 5, 14), np.clip(close_h, 17, 23.5)


def place_block(window_start, window_end, hours, rng):
    """Put `hours` of use at a random start inside [window_start, window_end)."""
    length = max(window_end - window_start, 0.0)
    hours = min(hours, length)
    if hours <= 0:
        return np.zeros(24)
    start = window_start + rng.uniform(0, length - hours)
    return overlap(start, start + hours)


def refrigeration_kw(temp_air, open_frac, use_factor=None):
    """Critical load (kW) per hour. Deterministic part, before random noise.

    use_factor: real / rated energy; default config.REFRIGERATION["use_factor"]
    (other values for the sensitivity runs).
    """
    r = config.REFRIGERATION
    use_factor = r["use_factor"] if use_factor is None else use_factor
    # Normalise the door-opening effect so a standard day (weekday hours) averages 1,
    # so that `use_factor` keeps its meaning: real daily energy / rated daily energy.
    std_open = config.SHOP["close_hour"] - config.SHOP["open_hour"]
    norm = (std_open * r["open_hours_factor"] + (24 - std_open)) / 24
    door = (1 + (r["open_hours_factor"] - 1) * open_frac) / norm
    total = np.zeros(len(temp_air))
    for a in r["appliances"].values():
        mean_kw = a["count"] * a["rated_kwh_day"] / 24 * use_factor
        heat = (temp_air - a["setpoint_c"]) / (r["rated_ambient_c"] - a["setpoint_c"])
        total += mean_kw * np.clip(heat, 0, None)
    return total * door


def noncritical_day(open_h, close_h, t_day_mean, rng):
    """Non-critical demand (kW) for the 24 hours of one day."""
    kw = np.zeros(24)
    sd = config.NONCRITICAL_HOURS_SD
    for name, a in config.NONCRITICAL.items():
        scale = 1.0
        if name == "fan":
            scale = max(
                0.0, 1 + config.FAN_TEMP["k_per_c"] * (t_day_mean - config.FAN_TEMP["t_ref_c"])
            )
        day_h = a["day_h"] * scale * max(0.0, 1 + rng.normal(0, sd))
        night_h = a["night_h"] * scale * max(0.0, 1 + rng.normal(0, sd))
        if a.get("when_closed"):
            use = place_block(close_h, open_h + 24, night_h, rng)  # overnight, shop shut
        else:
            use = place_block(max(open_h, 5), min(close_h, 17), day_h, rng) + place_block(
                max(open_h, 17), close_h, night_h, rng
            )
        kw += np.minimum(use, 1.0) * a["count"] * a["watts"] / 1000.0
    return kw


def generate_load(weather, seed, use_factor=None):
    """Hourly load for the index of `weather` (needs column temp_air).

    Returns columns load_critical_kw, load_noncritical_kw, load_kw. use_factor: fridge
    use factor (default from config); the random draws do not depend on it.
    """
    rng = np.random.default_rng(seed)
    idx = weather.index
    days = pd.DatetimeIndex(idx.normalize().unique())
    temp = weather["temp_air"].to_numpy()
    t_daily = weather["temp_air"].groupby(idx.normalize()).mean()

    open_h, close_h = opening_times(days, rng)
    open_frac = np.zeros(len(idx))
    noncrit = np.zeros(len(idx))
    for i, day in enumerate(days):
        rows = slice(i * 24, i * 24 + 24)
        open_frac[rows] = overlap(open_h[i], close_h[i])
        noncrit[rows] = noncritical_day(open_h[i], close_h[i], t_daily.loc[day], rng)

    noise = rng.normal(1.0, config.REFRIGERATION["hourly_noise_sd"], len(idx))
    critical = refrigeration_kw(temp, open_frac, use_factor) * np.clip(noise, 0.2, None)
    out = pd.DataFrame({"load_critical_kw": critical, "load_noncritical_kw": noncrit}, index=idx)
    out["load_kw"] = out["load_critical_kw"] + out["load_noncritical_kw"]
    return out


def main():
    from src.weather import load_weather

    for i, site in enumerate(config.SITES):
        w = load_weather(site)
        load = generate_load(w, config.SEED + i)
        test = load[load.index.year == config.TEST_YEAR]
        daily = test.sum() / (len(test) / 24)
        print(
            f"{site} {config.TEST_YEAR}: load {daily['load_kw']:.2f} kWh/day, "
            f"critical share {daily['load_critical_kw'] / daily['load_kw']:.2f}, "
            f"peak {test['load_kw'].max():.2f} kW"
        )


if __name__ == "__main__":
    main()
