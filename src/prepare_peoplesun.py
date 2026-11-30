"""Turn the PeopleSuN enterprise survey into the few facts this study uses.

Output: data/processed/peoplesun_summary.json
Run:    python -m src.prepare_peoplesun

Only the enterprise files are read. Survey costs (2021 prices) are deliberately not used.
"""
import json

import pandas as pd

from src import config

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def load_enterprises():
    """Read the enterprise file and the appliance roster."""
    ent = pd.read_csv(config.PEOPLESUN_DIR / "peoplesun_ent_anon.csv", low_memory=False)
    apps = pd.read_csv(config.PEOPLESUN_DIR / "peoplesun_entapps_anon.csv")
    return ent, apps


def clock_to_hours(series):
    """'07:30:00.000+01:00' -> 7.5"""
    t = pd.to_datetime(series.str[:8], format="%H:%M:%S", errors="coerce")
    return t.dt.hour + t.dt.minute / 60


def summarise(ent, apps):
    code = config.PEOPLESUN["grocery_code"]
    grocery = ent[ent[f"q201__{code}"] == 1]
    in_fct = ent["state"] == config.PEOPLESUN["fct_state"]
    grid_users = ent[ent["q301__1"] == 1]          # national grid among sources
    gen_users = ent[ent["q301__5"] == 1]           # electric generator among sources

    # Share of grid users naming each month as one of the worst (q307_2).
    worst = {MONTHS[m - 1]: round(float(grid_users[f"q307_2__{m}"].mean()), 3)
             for m in range(1, 13)}

    grocery_apps = apps.merge(grocery[["entid"]], on="entid")
    owners = grocery_apps[grocery_apps["q402_1"] > 0]
    appliance_table = {
        name: {
            "share_owning": round(float((g["q402_1"] > 0).mean()), 2),
            "median_count_if_owned": float(owners.loc[owners.q402 == name, "q402_1"].median()),
            "median_day_h_if_owned": float(owners.loc[owners.q402 == name, "q402_2"].median()),
            "median_night_h_if_owned": float(owners.loc[owners.q402 == name, "q402_3"].median()),
        }
        for name, g in grocery_apps.groupby("q402")
    }

    return {
        "source": "PeopleSuN enterprise survey 2021 (Pelz et al., 2023)",
        "n_enterprises": int(len(ent)),
        "n_grocery": int(len(grocery)),
        "lagos_businesses": int((ent["state"] == "Lagos").sum()),
        "grocery_open_hour_median": float(clock_to_hours(grocery["q204_1"]).median()),
        "grocery_close_hour_median": float(clock_to_hours(grocery["q204_2"]).median()),
        "grocery_trade_every_day_share": round(float((grocery["q202"] == "8").mean()), 2),
        "fridge_share_all": round(float(ent["q403__2"].mean()), 2),
        "fridge_share_grocery": round(float(grocery["q403__2"].mean()), 2),
        "fridge_share_grocery_fct": round(float(grocery.loc[in_fct, "q403__2"].mean()), 2),
        "grid_users": int(len(grid_users)),
        "grid_hours_per_day_median": float(grid_users["q307_3"].median()),
        "grid_hours_per_day_median_fct": float(grid_users.loc[in_fct, "q307_3"].median()),
        "outage_days_last_week_median": float(grid_users["q307_4"].median()),
        "worst_month_share": worst,
        "generator_users": int(len(gen_users)),
        "generator_kva_median": float(gen_users["q305_4"].median()),
        "generator_hours_per_day_median": float(gen_users["q305_1"].median()),
        "grocery_appliances": appliance_table,
    }


def main():
    ent, apps = load_enterprises()
    summary = summarise(ent, apps)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out = config.PROCESSED_DIR / "peoplesun_summary.json"
    out.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "grocery_appliances"}, indent=2))
    print(f"\nWritten {out}")


if __name__ == "__main__":
    main()
