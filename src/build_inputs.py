"""Step 1: build the hourly input files for every scenario.

Run: python -m src.build_inputs   (needs internet the first time, for NASA POWER)

Writes
- data/processed/<scenario>.csv  hourly 2021-2025, Africa/Lagos time, columns:
  pv_kw, pv_clearsky_kw, load_critical_kw, load_noncritical_kw, load_kw, grid_on,
  temp_air, ghi
- results/inputs_summary.csv     key numbers per scenario for the test year
- results/figures/check_inputs.png  visual check (not for the report)

Seeds: the load depends only on the site (same shop, same weather), so lagos_bandA and
lagos_bandB share one load series. Each scenario gets its own outage series.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src import config, prepare_peoplesun
from src.load_profile import generate_load
from src.outages import outage_stats, simulate_grid
from src.weather import clearsky_pv_kw, load_weather, pv_output_kw

COLUMNS = [
    "pv_kw",
    "pv_clearsky_kw",
    "load_critical_kw",
    "load_noncritical_kw",
    "load_kw",
    "grid_on",
    "temp_air",
    "ghi",
]


def load_seed(site_key):
    return config.SEED + list(config.SITES).index(site_key)


def grid_seed(scenario):
    return config.SEED + 100 + list(config.SCENARIOS).index(scenario)


def build_site(site_key):
    """Weather, PV and load for one site (shared by its scenarios)."""
    w = load_weather(site_key)
    df = pd.DataFrame(index=w.index)
    df["pv_kw"] = pv_output_kw(w, site_key)
    df["pv_clearsky_kw"] = clearsky_pv_kw(w.index, site_key, w["temp_air"], w["wind_speed"])
    df = df.join(generate_load(w, load_seed(site_key)))
    df["temp_air"] = w["temp_air"]
    df["ghi"] = w["ghi"]
    return df


def summarise(name, df):
    """Key numbers for the test year."""
    t = df[df.index.year == config.TEST_YEAR]
    days = len(t) / 24
    return {
        "scenario": name,
        "pv_kwh_per_kwp_yr": t["pv_kw"].sum() / config.PV["kwp"],
        "pv_kwh_day": t["pv_kw"].sum() / days,
        "load_kwh_day": t["load_kw"].sum() / days,
        "critical_share": t["load_critical_kw"].sum() / t["load_kw"].sum(),
        **outage_stats(t["grid_on"]),
    }


def check_figure(frames):
    """Four small panels to eyeball the inputs."""
    fig, ax = plt.subplots(2, 2, figsize=(11, 7))
    for name, df in frames.items():
        t = df[df.index.year == config.TEST_YEAR]
        by_hour = t.groupby(t.index.hour)
        ax[0, 1].plot(by_hour["grid_on"].mean(), label=name)
        ax[1, 1].plot(t["grid_on"].groupby(t.index.month).mean() * 24, marker="o", label=name)
    for site in config.SITES:
        df = next(f for n, f in frames.items() if config.SCENARIOS[n]["site"] == site)
        t = df[df.index.year == config.TEST_YEAR]
        ax[0, 0].plot(t["pv_kw"].resample("MS").mean() * 24, marker="o", label=f"PV {site}")
        ax[0, 0].plot(t["load_kw"].resample("MS").mean() * 24, ls="--", label=f"load {site}")
        week = t.loc[f"{config.TEST_YEAR}-07-07" : f"{config.TEST_YEAR}-07-13"]
        ax[1, 0].plot(week.index, week["load_critical_kw"], label=f"critical {site}")
        ax[1, 0].plot(week.index, week["load_kw"], lw=0.8, label=f"total {site}")
    ax[0, 0].set_ylabel("kWh/day (monthly mean)")
    ax[0, 1].set_ylabel("P(grid on) by hour of day")
    ax[1, 0].set_ylabel("kW, one week in July")
    ax[1, 1].set_ylabel("grid hours/day by month")
    for a in ax.flat:
        a.legend(fontsize=7)
        a.grid(alpha=0.3)
    ax[1, 0].tick_params(axis="x", labelrotation=30, labelsize=7)
    fig.suptitle(f"Input check, {config.TEST_YEAR}")
    fig.tight_layout()
    config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES_DIR / "check_inputs.png", dpi=120)
    plt.close(fig)


def main():
    prepare_peoplesun.main()
    sites = {s: build_site(s) for s in config.SITES}
    frames, rows = {}, []
    for name, sc in config.SCENARIOS.items():
        df = sites[sc["site"]].copy()
        df["grid_on"] = simulate_grid(
            df.index, sc["target_hours"], sc["mean_outage_h"], grid_seed(name)
        )
        df = df[COLUMNS]
        df.to_csv(config.PROCESSED_DIR / f"{name}.csv", index_label="time")
        frames[name] = df
        rows.append(summarise(name, df))
    summary = pd.DataFrame(rows).set_index("scenario").round(2)
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary.to_csv(config.RESULTS_DIR / "inputs_summary.csv")
    check_figure(frames)
    print(f"\nInputs for {config.TEST_YEAR} (PV for {config.PV['kwp']} kWp):")
    print(summary.to_string())


if __name__ == "__main__":
    main()
