"""Read the hourly scenario files and the prices that apply to each scenario.

The files are built by `python -m src.build_inputs` (step 1). Every strategy reads its
inputs through these two functions, so they all see exactly the same data and prices.
"""

from dataclasses import dataclass

import pandas as pd

from src import config


def load_scenario(name, year=None):
    """Hourly inputs of one scenario, optionally cut to one calendar year.

    Columns: pv_kw, pv_clearsky_kw, load_critical_kw, load_noncritical_kw, load_kw,
    grid_on, temp_air, ghi. PV is for config.PV["kwp"].
    """
    path = config.PROCESSED_DIR / f"{name}.csv"
    df = pd.read_csv(path, index_col="time", parse_dates=True)
    df.index = pd.to_datetime(df.index, utc=True).tz_convert(config.TIMEZONE)
    if year is not None:
        df = df[df.index.year == year]
    return df


@dataclass(frozen=True)
class Prices:
    """Prices and penalty weights used to cost one simulated year (all in NGN)."""

    grid_ngn_per_kwh: float
    petrol_ngn_per_l: float
    battery_wear_ngn_per_kwh: float
    gen_start_ngn: float
    voll_critical_ngn_per_kwh: float
    voll_noncritical_ngn_per_kwh: float
    co2_kg_per_l: float


def scenario_prices(name, petrol_ngn_per_l=None):
    """Prices for a scenario: the grid tariff of its site and band, plus the shared prices.

    `abuja_survey` uses the Band B tariff (student decision, 2026-11-30: a Band B customer
    who does not get the promised supply).
    """
    sc = config.SCENARIOS[name]
    petrol = config.PETROL["price_ngn_per_l"] if petrol_ngn_per_l is None else petrol_ngn_per_l
    return Prices(
        grid_ngn_per_kwh=config.TARIFF_NGN_PER_KWH[sc["site"]][sc["band"]],
        petrol_ngn_per_l=petrol,
        battery_wear_ngn_per_kwh=config.battery_wear_cost_ngn_per_kwh(),
        gen_start_ngn=config.GENERATOR["start_cost_ngn"],
        voll_critical_ngn_per_kwh=config.PENALTY["voll_critical_ngn_per_kwh"],
        voll_noncritical_ngn_per_kwh=config.PENALTY["voll_noncritical_ngn_per_kwh"],
        co2_kg_per_l=config.PETROL["co2_kg_per_l"],
    )
