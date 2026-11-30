"""Sensitivity analysis (brief, section 7; milestone 5, RQ3): one factor at a time.

A *variant* changes one factor of the reference set-up of a scenario; everything else
stays at its reference value. A variant can change:
- the world the shop lives in (petrol price, grid band and tariff, outage length,
  evening outage factor, fridge use factor, battery size, PV size), or
- only what the MPC-F forecaster knows (forecast quality; the outage-model mismatch).

Inputs that change are regenerated with the step-1 modules and the step-1 seeds
(outages.simulate_grid with build_inputs.grid_seed, load_profile.generate_load with
build_inputs.load_seed), so a variant at the reference level reproduces the scenario file
exactly (tested). Every run goes through the same simulator as the main results
(experiments.simulate_with). The MPC weights stay the ones chosen on 2024; nothing is
re-tuned and nothing is chosen on 2025.

Forecasters in a variant (MPC-F):
- default: the saved milestone-3 models fitted on 2021-2024 (stage "final");
- if the grid series changes: the Markov grid model is refitted on 2021-2024 of the new
  series ("refit": the forecaster has learnt the new outage behaviour), or kept as fitted
  on the reference series ("reference": the model-mismatch test of brief 6.3);
- if the load changes (fridge use factor): both load models are refitted on 2021-2024 of
  the new load with the settings chosen in milestone 3 (no new tuning);
- if PV size changes: the PV forecast is scaled linearly by kWp / 2.2 kWp;
- forecast quality: PV and load forecasts are replaced by actual + Gaussian noise.
"""

from dataclasses import dataclass, replace

import numpy as np

from src import config
from src.build_inputs import grid_seed, load_seed
from src.experiments import STRATEGIES, simulate_with
from src.forecast_features import issue_positions, load_features, target_positions
from src.forecasting import (
    LOAD_COLUMNS,
    LoadModel,
    as_matrix,
    fit_grid_markov,
    fit_hgb,
    load_forecaster,
)
from src.inputs import load_scenario, scenario_prices
from src.load_profile import generate_load
from src.outages import outage_stats, simulate_grid
from src.simulator import reference_plant
from src.weather import load_weather

SENS = config.SENSITIVITY
HGB_SETTINGS = tuple(config.FORECAST["hgb_grid"])  # the tuned settings (milestone 3)
FORECAST_ONLY = ("MPC-F",)


# ---------------------------------------------------------------------------
# What a variant changes
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Variant:
    """One level of one factor. None (or 1.0 for the multiplier) means "reference"."""

    factor: str
    level: str  # label for tables and the figure
    petrol_ngn_per_l: float | None = None
    grid_band: str | None = None  # NERC band: its minimum hours and its tariff
    outage_multiplier: float = 1.0  # x mean outage length
    evening_factor: float | None = None
    fridge_use_factor: float | None = None
    battery_kwh: float | None = None
    pv_kwp: float | None = None
    grid_forecaster: str = "refit"  # "refit" or "reference" (mismatch test)
    forecast_noise: float | None = None  # actual + noise forecasts (level x scale)
    perfect_grid_forecast: bool = False  # with forecast_noise: P(grid on) = actual 0/1
    strategies: tuple = tuple(STRATEGIES)

    def world(self):
        """The physical set-up (everything but the forecaster). Runs of the rule-based
        controllers and MPC-PF are shared by all variants with the same world."""
        return (
            self.petrol_ngn_per_l,
            self.grid_band,
            self.outage_multiplier,
            self.evening_factor,
            self.fridge_use_factor,
            self.battery_kwh,
            self.pv_kwp,
        )

    def changes_grid(self):
        return (
            self.grid_band is not None
            or self.outage_multiplier != 1.0
            or self.evening_factor is not None
        )


REFERENCE = Variant("reference", "reference")


# factor -> (Variant field it sets, levels from config, label format)
WORLD_FACTORS = {
    "fuel_price": ("petrol_ngn_per_l", config.PETROL["price_sensitivity"], "NGN {:,.2f}/L"),
    "grid_band": ("grid_band", SENS["grid_bands"], "Band {}"),
    "outage_length": (
        "outage_multiplier",
        config.OUTAGE["duration_multiplier_sensitivity"],
        "x{:g}",
    ),
    "evening_factor": ("evening_factor", config.OUTAGE["evening_factor_sensitivity"], "{:.1f}"),
    "fridge_use_factor": (
        "fridge_use_factor",
        config.REFRIGERATION["use_factor_sensitivity"],
        "{:.1f}",
    ),
    "battery": ("battery_kwh", config.BATTERY["capacity_sensitivity_kwh"], "{:g} kWh"),
    "pv": ("pv_kwp", config.PV["kwp_sensitivity"], "{:g} kWp"),
}


def reference_value(scenario, factor):
    """The scenario's reference value of a factor (None if no level of it is the
    reference, e.g. the grid band of abuja_survey, whose 6 h/day is no NERC band)."""
    sc = config.SCENARIOS[scenario]
    if factor == "grid_band":
        is_band = config.NERC_BAND_HOURS[sc["band"]] == sc["target_hours"]
        return sc["band"] if is_band else None
    return {
        "fuel_price": config.PETROL["price_ngn_per_l"],
        "outage_length": 1.0,
        "evening_factor": config.OUTAGE["evening_factor"],
        "fridge_use_factor": config.REFRIGERATION["use_factor"],
        "battery": config.BATTERY["capacity_kwh"],
        "pv": config.PV["kwp"],
    }[factor]


def reference_label(scenario, factor):
    """How the reference row of a factor is labelled in T4 and F4."""
    value = reference_value(scenario, factor)
    if value is None:  # abuja_survey grid band
        sc = config.SCENARIOS[scenario]
        return f"survey {sc['target_hours']:g} h/day, Band {sc['band']} tariff"
    return WORLD_FACTORS[factor][2].format(value)


def world_variants(scenario):
    """Variants that change the physical set-up: all four strategies are run."""
    out = []
    for factor, (field, values, label) in WORLD_FACTORS.items():
        for value in values:
            if value != reference_value(scenario, factor):
                out.append(Variant(factor, label.format(value), **{field: value}))
    return out


def mismatch_variants():
    """Outage-model mismatch (brief 6.3): the 2025 grid comes from other outage parameters,
    MPC-F keeps the grid forecaster fitted on the reference series. The cases are those of
    milestone 3 (config.OUTAGE_MISMATCH). For the combined case the matching world (with a
    refitted forecaster) does not exist among the single-factor variants, so it is added."""
    out = []
    for case, p in config.OUTAGE_MISMATCH["cases"].items():
        change = {"outage_multiplier": p["duration_multiplier"]}
        if p["evening_factor"] != config.OUTAGE["evening_factor"]:
            change["evening_factor"] = p["evening_factor"]
        n_changed = (change["outage_multiplier"] != 1.0) + ("evening_factor" in change)
        if n_changed > 1:
            out.append(Variant("outage_model_mismatch", f"{case} (refitted)", **change))
        out.append(
            Variant(
                "outage_model_mismatch",
                case,
                grid_forecaster="reference",
                strategies=FORECAST_ONLY,
                **change,
            )
        )
    return out


def forecast_variants():
    """Forecast quality: ML forecasts replaced by actual + noise (MPC-F only)."""
    out = [
        Variant(
            "forecast_quality",
            f"actual + noise {100 * level:g} %",
            forecast_noise=level,
            strategies=FORECAST_ONLY,
        )
        for level in SENS["forecast_noise_levels"]
    ]
    out.append(
        Variant(
            "forecast_quality",
            "perfect PV, load and grid",
            forecast_noise=0.0,
            perfect_grid_forecast=True,
            strategies=FORECAST_ONLY,
        )
    )
    return out


def all_variants(scenario):
    """Every variant of a scenario, the reference first."""
    return [REFERENCE, *world_variants(scenario), *mismatch_variants(), *forecast_variants()]


# ---------------------------------------------------------------------------
# Inputs, prices and plant of a variant
# ---------------------------------------------------------------------------
def variant_inputs(scenario, v):
    """Hourly inputs (all years) of the scenario with the variant's changes."""
    df = load_scenario(scenario)
    sc = config.SCENARIOS[scenario]
    if v.changes_grid():
        target = config.NERC_BAND_HOURS[v.grid_band] if v.grid_band else sc["target_hours"]
        df["grid_on"] = simulate_grid(
            df.index,
            target,
            sc["mean_outage_h"] * v.outage_multiplier,
            grid_seed(scenario),
            evening_factor=v.evening_factor,
        ).to_numpy()
    if v.fridge_use_factor is not None:
        site = sc["site"]
        load = generate_load(load_weather(site), load_seed(site), v.fridge_use_factor)
        for column in (*LOAD_COLUMNS, "load_kw"):
            df[column] = load[column].to_numpy()
    if v.pv_kwp is not None:
        scale = v.pv_kwp / config.PV["kwp"]
        df["pv_kw"] = df["pv_kw"] * scale
        df["pv_clearsky_kw"] = df["pv_clearsky_kw"] * scale
    return df


def variant_prices(scenario, v):
    """Scenario prices with the variant's petrol price and grid tariff."""
    prices = scenario_prices(scenario, v.petrol_ngn_per_l)
    if v.grid_band is not None:
        site = config.SCENARIOS[scenario]["site"]
        prices = replace(prices, grid_ngn_per_kwh=config.TARIFF_NGN_PER_KWH[site][v.grid_band])
    return prices


def variant_plant(v):
    return reference_plant(v.battery_kwh)


# ---------------------------------------------------------------------------
# Forecasters of a variant
# ---------------------------------------------------------------------------
@dataclass
class ScaledPVForecaster:
    """The saved forecaster with its PV forecast scaled linearly to another PV size.

    The PV model was fitted at config.PV["kwp"]; the inputs are scaled back before it
    sees them and its forecast is scaled up again (milestone-3 interface note)."""

    base: object
    factor: float

    def predict_matrix(self, df, issue_pos):
        reference = df.assign(
            pv_kw=df["pv_kw"] / self.factor, pv_clearsky_kw=df["pv_clearsky_kw"] / self.factor
        )
        out = self.base.predict_matrix(reference, issue_pos)
        out["pv_kw"] = out["pv_kw"] * self.factor
        return out


@dataclass
class NoisyActualForecaster:
    """Forecast = actual future value + Gaussian noise (brief 7: forecast quality).

    PV: sd = level x kWp, only in hours with sun (clear-sky PV > 0), clipped at 0.
    Load: sd = level x the 2021-2024 mean of each component, clipped at 0.
    P(grid on): the Markov forecast of `grid`, or the actual 0/1 if grid is None.
    Noise is the same at every lead (ASSUMPTION) and seeded, so runs are reproducible.
    """

    level: float
    pv_scale_kw: float
    load_scale_kw: dict  # load column -> scale (kW)
    grid: object  # GridMarkovModel, or None for a perfect grid forecast
    seed: int

    def predict_matrix(self, df, issue_pos):
        rng = np.random.default_rng(self.seed)
        targets = target_positions(issue_pos)
        sun = df["pv_clearsky_kw"].to_numpy()[targets] > 0
        pv = df["pv_kw"].to_numpy()[targets]
        pv = np.clip(pv + rng.normal(0.0, self.level * self.pv_scale_kw, len(pv)), 0.0, None)
        out = {"pv_kw": as_matrix(np.where(sun, pv, 0.0))}
        for column in LOAD_COLUMNS:
            actual = df[column].to_numpy()[targets]
            noise = rng.normal(0.0, self.level * self.load_scale_kw[column], len(actual))
            out[column] = as_matrix(np.clip(actual + noise, 0.0, None))
        if self.grid is None:
            out["p_grid_on"] = as_matrix(df["grid_on"].to_numpy(float)[targets])
        else:
            out["p_grid_on"] = self.grid.predict(df, issue_pos)
        return out


def refit_load(load_model, df):
    """Refit both load models on 2021-2024 of `df` with the settings tuned in milestone 3."""
    pos = issue_positions(df.index, config.FINAL_TRAIN_YEARS)
    models = {}
    for column, model in load_model.models.items():
        params = {k: model.get_params()[k] for k in HGB_SETTINGS}
        y = df[column].to_numpy()[target_positions(pos)]
        models[column] = fit_hgb(load_features(df, pos, column), y, params)
    return LoadModel(models)


def noisy_forecaster(scenario, v, df, grid_model):
    """The actual + noise forecaster of a forecast-quality variant."""
    past = df[np.isin(df.index.year, config.FINAL_TRAIN_YEARS)]
    level_number = SENS["forecast_noise_levels"].index(v.forecast_noise)
    seed = config.SEED + SENS["noise_seed_offset"] + level_number
    return NoisyActualForecaster(
        level=v.forecast_noise,
        pv_scale_kw=config.PV["kwp"],
        load_scale_kw={c: float(past[c].mean()) for c in LOAD_COLUMNS},
        grid=None if v.perfect_grid_forecast else grid_model,
        seed=seed,
    )


def variant_forecaster(scenario, v, df):
    """What MPC-F forecasts with in this variant (see the module docstring)."""
    fc = load_forecaster(scenario, "final")
    if v.changes_grid() and v.grid_forecaster == "refit":
        fc = replace(fc, grid=fit_grid_markov(df, config.FINAL_TRAIN_YEARS))
    if v.fridge_use_factor is not None:
        fc = replace(fc, load=refit_load(fc.load, df))
    if v.forecast_noise is not None:
        return noisy_forecaster(scenario, v, df, fc.grid)
    if v.pv_kwp is not None:
        return ScaledPVForecaster(fc, v.pv_kwp / config.PV["kwp"])
    return fc


# ---------------------------------------------------------------------------
# Forecast errors (to describe a forecast-quality level) and one run
# ---------------------------------------------------------------------------
def forecast_errors(forecaster, df):
    """PV nMAE (% of kWp, sunny target hours) and total-load nMAE (% of mean load) of the
    forecasts issued in the test year (same definitions as table T2)."""
    pos = issue_positions(df.index, [config.TEST_YEAR])
    m = forecaster.predict_matrix(df, pos)
    targets = target_positions(pos)
    sun = df["pv_clearsky_kw"].to_numpy()[targets] > 0
    pv_err = np.abs(m["pv_kw"].ravel() - df["pv_kw"].to_numpy()[targets])[sun]
    load_fc = (m["load_critical_kw"] + m["load_noncritical_kw"]).ravel()
    load = df["load_kw"].to_numpy()[targets]
    return {
        "forecast_pv_nmae_pct": 100 * pv_err.mean() / config.PV["kwp"],
        "forecast_load_nmae_pct": 100 * np.abs(load_fc - load).mean() / load.mean(),
    }


def describe_world(df):
    """Grid hours, outage length and load of the test year (what the variant changed)."""
    test = df[df.index.year == config.TEST_YEAR]
    stats = outage_stats(test["grid_on"])
    return {
        "test_grid_h_per_day": stats["grid_h_per_day"],
        "test_mean_outage_h": stats["mean_outage_h"],
        "test_load_kwh_day": test["load_kw"].sum() / (len(test) / 24),
        "test_pv_kwh_day": test["pv_kw"].sum() / (len(test) / 24),
    }


def run_variant(scenario, v, strategy):
    """Simulate one strategy in one variant for the test year. Returns a metrics dict."""
    df = variant_inputs(scenario, v)
    forecaster = variant_forecaster(scenario, v, df) if strategy == "MPC-F" else None
    _, _, metrics = simulate_with(
        scenario,
        strategy,
        config.TEST_YEAR,
        all_inputs=df,
        plant=variant_plant(v),
        prices=variant_prices(scenario, v),
        forecaster=forecaster,
    )
    metrics.update(describe_world(df))
    if strategy == "MPC-F" and (v.forecast_noise is not None or v == REFERENCE):
        metrics.update(forecast_errors(forecaster, df))
    return metrics
