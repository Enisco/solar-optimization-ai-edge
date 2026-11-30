"""Milestone 3: fit the forecasters and evaluate them for RQ1 (table T2).

Run: python -m src.run_forecasts   (needs data/processed/; takes a few minutes)

Steps (brief, sections 6.3 and 9):
1. Tune: fit each gradient-boosting model on 2021-2023 with every setting in
   config.FORECAST["hgb_grid"]; keep the setting with the lowest MAE on 2024.
   2025 is never looked at here.
2. Save the 2021-2023 fit ("validation" stage, for tuning the MPC on 2024 later), refit
   on 2021-2024 and save it ("final" stage, for the 2025 test runs).
3. Evaluate the final models and the baselines on every 24 h forecast issued in 2025.
4. Outage model-mismatch test: the grid forecaster fitted on the reference outage
   parameters is tested on grid data generated with other parameters.

Writes
- results/report_pack/tables/T2_forecast_accuracy.csv       main RQ1 table
- results/report_pack/tables/T2b_outage_model_mismatch.csv  robustness of the grid forecast
- results/forecasts/tuning_2024.csv       validation scores of every setting tried
- results/forecasts/by_lead_2025.csv      errors by lead time (1..24 h)
- results/forecasts/reliability_2025.csv  reliability curve of P(grid on)
- results/forecasts/model_files.csv       size of every saved model file
- results/figures/forecast_reliability.png, forecast_skill_by_lead.png  (checking)
- results/models/{validation,final}/*.joblib   fitted models (not in git; rebuilt here)

Outage data are SYNTHETIC and there is NO numerical weather prediction input.
"""

import itertools
import time
from functools import partial

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import config
from src.forecast_features import HORIZON, issue_positions, target_positions
from src.forecasting import (
    LOAD_COLUMNS,
    STAGES,
    LoadModel,
    fit_climatology,
    fit_grid_climatology,
    fit_grid_markov,
    fit_load_column,
    fit_solar,
    load_seasonal_naive,
    model_path,
    predict_load_column,
    pv_persistence,
    save_model,
)
from src.inputs import load_scenario
from src.outages import simulate_grid

FORECAST_DIR = config.RESULTS_DIR / "forecasts"
T2_PATH = config.TABLES_DIR / "T2_forecast_accuracy.csv"
T2B_PATH = config.TABLES_DIR / "T2b_outage_model_mismatch.csv"
SOLAR_NOTE = "daylight target hours; no NWP input (clear-sky PV and recent PV only)"
LOAD_NOTE = "temperature forecast = actual + N(0, 1 C) (ASSUMPTION)"
GRID_NOTE = "SYNTHETIC outage data from a Markov chain of the same family (near-ideal)"


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
def errors(forecast, actual, mask=None):
    """MAE and RMSE over all entries (or those where mask is True)."""
    e = (forecast - actual) if mask is None else (forecast - actual)[mask]
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e**2).mean()))}


def brier(prob, outcome):
    return float(((prob - outcome) ** 2).mean())


def skill_pct(score, reference_score):
    """Skill score in %: 100 x (1 - score / reference). > 0 means better than the reference."""
    return 100.0 * (1.0 - score / reference_score)


def actual_matrix(df, column, issue_pos):
    return df[column].to_numpy(float)[target_positions(issue_pos)].reshape(-1, HORIZON)


def first_scenario(site):
    """PV and load depend only on the site; any of its scenarios has the same series."""
    return next(n for n, sc in config.SCENARIOS.items() if sc["site"] == site)


def settings_grid():
    grid = config.FORECAST["hgb_grid"]
    return [dict(zip(grid, values, strict=True)) for values in itertools.product(*grid.values())]


# ---------------------------------------------------------------------------
# 1-2. Tuning on 2024 and final refit
# ---------------------------------------------------------------------------
def validation_mae(fit, predict, df, column, mask_fn=None):
    """Fit on 2021-2023 with each setting, return [(setting, model, 2024 MAE, fit s)]."""
    pos = issue_positions(df.index, [config.VALIDATION_YEAR])
    actual = actual_matrix(df, column, pos)
    mask = None if mask_fn is None else mask_fn(df, pos)
    results = []
    for params in settings_grid():
        start = time.perf_counter()
        model = fit(df, config.TRAIN_YEARS, params)
        seconds = time.perf_counter() - start
        mae = errors(predict(model, df, pos), actual, mask)["mae"]
        results.append((params, model, mae, seconds))
    return results


def daylight(df, pos):
    return actual_matrix(df, "pv_clearsky_kw", pos) > 0


def predict_solar(model, df, issue_pos):
    return model.predict(df, issue_pos)


def tuning_jobs():
    """For each target column: (fit function, predict function, mask of scored entries)."""
    jobs = {"pv_kw": (fit_solar, predict_solar, daylight)}
    for c in LOAD_COLUMNS:
        jobs[c] = (partial(fit_load_column, column=c), partial(predict_load_column, column=c), None)
    return jobs


def tune_site(site, df):
    """Tune, save and refit the PV and load models of one site. Returns tuning rows."""
    rows, chosen = [], {}
    for column, (fit, predict, mask_fn) in tuning_jobs().items():
        results = validation_mae(fit, predict, df, column, mask_fn)
        best = min(results, key=lambda r: r[2])
        for params, _, mae, seconds in results:
            rows.append(
                {"site": site, "target": column, **params, "mae_2024_kw": mae,
                 "fit_seconds": seconds, "chosen": params == best[0]}
            )  # fmt: skip
        chosen[column] = best
        print(f"  {site} {column}: best {best[0]} (2024 MAE {best[2]:.4f} kW)")

    # Validation stage: the 2021-2023 fits of the chosen settings.
    save_model(chosen["pv_kw"][1], "solar", site, "validation")
    save_model(LoadModel({c: chosen[c][1] for c in LOAD_COLUMNS}), "load", site, "validation")
    # Final stage: refit the chosen settings on 2021-2024.
    years = config.FINAL_TRAIN_YEARS
    save_model(fit_solar(df, years, chosen["pv_kw"][0]), "solar", site, "final")
    final_load = {c: fit_load_column(df, years, chosen[c][0], c) for c in LOAD_COLUMNS}
    save_model(LoadModel(final_load), "load", site, "final")
    return rows


def fit_grid_models(scenario, df):
    for stage, years in STAGES.items():
        save_model(fit_grid_markov(df, years), "grid", scenario, stage)


# ---------------------------------------------------------------------------
# 3. Evaluation on 2025
# ---------------------------------------------------------------------------
def regression_rows(target, scope, forecasts, actual, mask, reference, nmae_base, note):
    """T2 rows and by-lead rows for one regression target (PV or load)."""
    scores = {name: errors(f, actual, mask) for name, f in forecasts.items()}
    ref_rmse = scores[reference]["rmse"]
    rows = [
        {"target": target, "scope": scope, "model": name, "reference": reference,
         "n_pairs": int(mask.sum()) if mask is not None else actual.size,
         "mae_kw": s["mae"], "rmse_kw": s["rmse"], "nmae_pct": 100 * s["mae"] / nmae_base,
         "skill_rmse_pct": skill_pct(s["rmse"], ref_rmse), "note": note}
        for name, s in scores.items()
    ]  # fmt: skip
    by_lead = []
    for k in range(HORIZON):
        m = None if mask is None else mask[:, k]
        ref = errors(forecasts[reference][:, k], actual[:, k], m)["rmse"]
        for name, f in forecasts.items():
            e = errors(f[:, k], actual[:, k], m)
            by_lead.append({"target": target, "scope": scope, "model": name, "lead_h": k + 1,
                            "mae_kw": e["mae"], "rmse_kw": e["rmse"],
                            "skill_pct": skill_pct(e["rmse"], ref)})  # fmt: skip
    return rows, by_lead


def evaluate_site(site, df):
    """2025 scores of the PV and load forecasts of one site."""
    pos = issue_positions(df.index, [config.TEST_YEAR])
    years = config.FINAL_TRAIN_YEARS
    solar = joblib_load("solar", site)
    load = joblib_load("load", site).predict(df, pos)
    rows, by_lead = [], []

    pv = {
        "HGB": solar.predict(df, pos),
        "persistence": pv_persistence(df, pos),
        "climatology": fit_climatology(df, years, "pv_kw").predict(df, pos),
    }
    r, b = regression_rows("pv", site, pv, actual_matrix(df, "pv_kw", pos), daylight(df, pos),
                           "persistence", config.PV["kwp"], SOLAR_NOTE)  # fmt: skip
    rows += r
    by_lead += b

    actual = {c: actual_matrix(df, c, pos) for c in LOAD_COLUMNS}
    naive = {c: load_seasonal_naive(df, pos, c) for c in LOAD_COLUMNS}
    targets = {
        "load_total": (sum(load.values()), sum(naive.values()), sum(actual.values())),
        "load_critical": (load["load_critical_kw"], naive["load_critical_kw"],
                          actual["load_critical_kw"]),
        "load_noncritical": (load["load_noncritical_kw"], naive["load_noncritical_kw"],
                             actual["load_noncritical_kw"]),
    }  # fmt: skip
    for target, (hgb, sn, act) in targets.items():
        forecasts = {"HGB": hgb, "seasonal_naive": sn}
        r, b = regression_rows(target, site, forecasts, act, None, "seasonal_naive",
                               act.mean(), LOAD_NOTE)  # fmt: skip
        rows += r
        by_lead += b
    return rows, by_lead


def reliability(prob, outcome, model, scope):
    """Mean forecast probability and observed frequency in equal-width bins."""
    edges = np.linspace(0, 1, config.FORECAST["reliability_bins"] + 1)
    which = np.clip(np.digitize(prob.ravel(), edges) - 1, 0, len(edges) - 2)
    rows = []
    for b in range(len(edges) - 1):
        sel = which == b
        if sel.any():
            rows.append({"scope": scope, "model": model, "bin_low": edges[b],
                         "bin_high": edges[b + 1], "n": int(sel.sum()),
                         "mean_forecast": prob.ravel()[sel].mean(),
                         "observed_freq": outcome.ravel()[sel].mean()})  # fmt: skip
    return rows


def grid_scores(markov, climatology, df_test, pos):
    """Brier scores of the Markov and climatology forecasts on the issues `pos`."""
    actual = actual_matrix(df_test, "grid_on", pos)
    p_markov = markov.predict(df_test, pos)
    p_clim = climatology.predict(df_test, pos)
    return actual, p_markov, p_clim


def evaluate_grid(scenario, df):
    pos = issue_positions(df.index, [config.TEST_YEAR])
    markov = joblib_load("grid", scenario)
    clim = fit_grid_climatology(df, config.FINAL_TRAIN_YEARS)
    actual, p_markov, p_clim = grid_scores(markov, clim, df, pos)
    bs_clim = brier(p_clim, actual)
    rows = [
        {"target": "grid_on_probability", "scope": scenario, "model": name,
         "reference": "climatology", "n_pairs": actual.size, "brier": brier(p, actual),
         "brier_skill_pct": skill_pct(brier(p, actual), bs_clim), "note": GRID_NOTE}
        for name, p in {"Markov": p_markov, "climatology": p_clim}.items()
    ]  # fmt: skip
    by_lead = []
    for k in range(HORIZON):
        ref = brier(p_clim[:, k], actual[:, k])
        for name, p in {"Markov": p_markov, "climatology": p_clim}.items():
            bs = brier(p[:, k], actual[:, k])
            by_lead.append(
                {"target": "grid_on_probability", "scope": scenario, "model": name,
                 "lead_h": k + 1, "brier": bs, "skill_pct": skill_pct(bs, ref)}
            )  # fmt: skip
    rel = reliability(p_markov, actual, "Markov", scenario)
    rel += reliability(p_clim, actual, "climatology", scenario)
    return rows, by_lead, rel


def joblib_load(kind, key):
    """A saved final-stage (2021-2024) model."""
    return joblib.load(model_path(kind, key, "final"))


# ---------------------------------------------------------------------------
# 4. Model mismatch (grid)
# ---------------------------------------------------------------------------
def mismatch_rows(scenario, df):
    """Brier scores when the 2025 grid data come from other outage parameters."""
    sc = config.SCENARIOS[scenario]
    seed = config.SEED + config.OUTAGE_MISMATCH["seed_offset"]
    seed += list(config.SCENARIOS).index(scenario)
    years = config.FINAL_TRAIN_YEARS
    pos = issue_positions(df.index, [config.TEST_YEAR])
    fitted = fit_grid_markov(df, years)  # reference parameters (the scenario file)
    fitted_clim = fit_grid_climatology(df, years)
    cases = {"none (reference parameters)": None, **config.OUTAGE_MISMATCH["cases"]}
    rows = []
    for case, params in cases.items():
        test = df
        if params is not None:
            grid = simulate_grid(df.index, sc["target_hours"],
                                 sc["mean_outage_h"] * params["duration_multiplier"], seed,
                                 evening_factor=params["evening_factor"])  # fmt: skip
            test = df.assign(grid_on=grid)
        actual, p_mis, p_clim = grid_scores(fitted, fitted_clim, test, pos)
        p_matched = fit_grid_markov(test, years).predict(test, pos)
        bs_mis, bs_clim, bs_matched = (brier(p, actual) for p in (p_mis, p_clim, p_matched))
        rows.append({
            "scenario": scenario, "mismatch_case": case,
            "test_mean_outage_h": sc["mean_outage_h"] * (params or {"duration_multiplier": 1})[
                "duration_multiplier"],
            "test_evening_factor": (params or {"evening_factor": config.OUTAGE["evening_factor"]})[
                "evening_factor"],
            "test_grid_h_per_day": actual_matrix(test, "grid_on", pos)[:, 0].mean() * 24,
            "brier_markov_mismatched": bs_mis, "brier_markov_refitted": bs_matched,
            "brier_climatology_mismatched": bs_clim,
            "bss_mismatched_vs_climatology_pct": skill_pct(bs_mis, bs_clim),
            "bss_refitted_vs_climatology_pct": skill_pct(bs_matched, bs_clim),
            "brier_increase_from_mismatch_pct": 100 * (bs_mis / bs_matched - 1),
        })  # fmt: skip
    return rows


# ---------------------------------------------------------------------------
# Figures (for checking; not in the report's figure budget)
# ---------------------------------------------------------------------------
def reliability_figure(rel):
    scopes = list(dict.fromkeys(rel["scope"]))
    fig, axes = plt.subplots(1, len(scopes), figsize=(6.3, 2.0), sharey=True)
    for ax, scope in zip(axes, scopes, strict=True):
        ax.plot([0, 1], [0, 1], color="0.7", lw=0.8)
        for model, style in {"Markov": "o-", "climatology": "s--"}.items():
            r = rel[(rel["scope"] == scope) & (rel["model"] == model)]
            ax.plot(r["mean_forecast"], r["observed_freq"], style, color="k", ms=2.5, lw=0.8,
                    label=model)  # fmt: skip
        ax.set_xlabel(f"forecast P(on)\n{scope}", fontsize=6)
        ax.tick_params(labelsize=6)
    axes[0].set_ylabel("observed frequency", fontsize=6)
    axes[0].legend(fontsize=5)
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "forecast_reliability.png", dpi=300)
    plt.close(fig)


def skill_figure(by_lead):
    panels = {
        "pv (HGB vs persistence)": (by_lead["target"] == "pv") & (by_lead["model"] == "HGB"),
        "total load (HGB vs seasonal naive)": (by_lead["target"] == "load_total")
        & (by_lead["model"] == "HGB"),
        "P(grid on) (Markov vs climatology)": (by_lead["target"] == "grid_on_probability")
        & (by_lead["model"] == "Markov"),
    }
    fig, axes = plt.subplots(1, 3, figsize=(6.3, 2.0))
    for ax, (title, sel) in zip(axes, panels.items(), strict=True):
        for i, (scope, r) in enumerate(by_lead[sel].groupby("scope", sort=False)):
            ax.plot(r["lead_h"], r["skill_pct"], color=str(0.15 * i), lw=0.9, label=scope)
        ax.axhline(0, color="0.6", lw=0.6)
        ax.set_xlabel(f"lead (h)\n{title}", fontsize=6)
        ax.tick_params(labelsize=6)
        ax.legend(fontsize=5)
    axes[0].set_ylabel("skill (%)", fontsize=6)
    fig.tight_layout()
    fig.savefig(config.FIGURES_DIR / "forecast_skill_by_lead.png", dpi=300)
    plt.close(fig)


# ---------------------------------------------------------------------------
def model_files():
    rows = []
    for path in sorted(config.MODELS_DIR.glob("*/*.joblib")):
        rows.append(
            {"stage": path.parent.name, "file": path.name, "kb": path.stat().st_size / 1024}
        )
    return pd.DataFrame(rows)


def main():
    for d in (FORECAST_DIR, config.TABLES_DIR, config.FIGURES_DIR):
        d.mkdir(parents=True, exist_ok=True)
    print("Tuning on 2024 (fit 2021-2023), then refit on 2021-2024:")
    tuning, rows, by_lead, rel, mismatch = [], [], [], [], []
    for site in config.SITES:
        df = load_scenario(first_scenario(site))
        tuning += tune_site(site, df)
        r, b = evaluate_site(site, df)
        rows += r
        by_lead += b
    print("Grid availability forecasts and the model-mismatch test:")
    for scenario in config.SCENARIOS:
        df = load_scenario(scenario)
        fit_grid_models(scenario, df)
        r, b, rl = evaluate_grid(scenario, df)
        rows += r
        by_lead += b
        rel += rl
        mismatch += mismatch_rows(scenario, df)
        print(f"  {scenario}: done")

    t2 = pd.DataFrame(rows)
    t2.to_csv(T2_PATH, index=False)
    pd.DataFrame(mismatch).to_csv(T2B_PATH, index=False)
    pd.DataFrame(tuning).to_csv(FORECAST_DIR / "tuning_2024.csv", index=False)
    by_lead = pd.DataFrame(by_lead)
    by_lead.to_csv(FORECAST_DIR / "by_lead_2025.csv", index=False)
    rel = pd.DataFrame(rel)
    rel.to_csv(FORECAST_DIR / "reliability_2025.csv", index=False)
    files = model_files()
    files.to_csv(FORECAST_DIR / "model_files.csv", index=False)
    reliability_figure(rel)
    skill_figure(by_lead)

    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(f"\nT2 forecast accuracy, test year {config.TEST_YEAR} (24 h ahead, all leads):")
        print(t2.drop(columns=["note", "reference"]).round(4).to_string(index=False))
        print("\nT2b outage model mismatch (synthetic outage data):")
        print(pd.DataFrame(mismatch).round(4).to_string(index=False))
        print("\nModel files (kB):")
        print(files.round(1).to_string(index=False))
    print(f"\nWritten: {T2_PATH}\n         {T2B_PATH}")


if __name__ == "__main__":
    main()
