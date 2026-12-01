"""Milestone 8: complete the report pack (brief, section 10).

Run: python -m src.report_pack   (a few seconds; needs the tables T2-T5 of the earlier
milestones and results/forecasts/by_lead_2025.csv from python -m src.run_forecasts)

Writes, in results/report_pack/
- tables/T1_key_parameters.csv          key parameters, read from src/config.py
- tables/T2c_forecast_skill_by_lead.csv forecast skill at a few lead times (RQ1)
- figures/F1_architecture.png           system and DSS architecture
- environment.txt                       pip freeze, Python version, OS and CPU
- RESULTS.md                            the results, one section per research question
- RESULTS_number_sources.csv            the table cell behind every number in RESULTS.md

RESULTS.md is rendered from src/templates/RESULTS_template.md. Every number in it is a
placeholder that names a table of the pack, the row(s) and the column, for example
{{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}}. So every number
in RESULTS.md comes from a table in the pack and is never typed by hand; the renderer
refuses a template that contains a typed decimal number.
"""

import platform
import re
import subprocess
import sys

import pandas as pd

from src import config, figures
from src.edge_benchmark import cpu_name

TEMPLATE = config.ROOT / "src" / "templates" / "RESULTS_template.md"
RESULTS = config.REPORT_DIR / "RESULTS.md"
SOURCES = config.REPORT_DIR / "RESULTS_number_sources.csv"
ENVIRONMENT = config.REPORT_DIR / "environment.txt"
T1 = config.TABLES_DIR / "T1_key_parameters.csv"
T2C = config.TABLES_DIR / "T2c_forecast_skill_by_lead.csv"
BY_LEAD = config.RESULTS_DIR / "forecasts" / "by_lead_2025.csv"

# Lead times shown in T2c. Presentation choice (the full 1-24 h curve is in BY_LEAD).
T2C_LEADS = [1, 6, 12, 24]


# ---------------------------------------------------------------------------
# T1: key parameters, read from config.py
# ---------------------------------------------------------------------------
def show(value):
    """A config value as short text: lists joined with ' / ', floats without noise."""
    if isinstance(value, list | tuple):
        return " / ".join(show(v) for v in value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:.6g}"
    return str(value)


SCENARIO_SOURCE = {
    "abuja_survey": "PeopleSuN FCT median grid hours (brief s.4); billed at Band B "
    "(student decision)",
}


def t1_rows():
    """(group, parameter, value, unit, source) for every key parameter of the study.

    Values are read from config; the source text repeats the source named in config.py
    (or ASSUMPTION where config says so).
    """
    pv, b, inv, g = config.PV, config.BATTERY, config.INVERTER, config.GENERATOR
    f0, f1 = config.fuel_curve()
    fridge = config.REFRIGERATION
    rows = [
        ("Study", "Random seed", config.SEED, "", "Brief s.9 (fixed seed)"),
        ("Study", "Years fitted (tuning)", config.TRAIN_YEARS, "", "Brief s.3"),
        (
            "Study",
            "Validation year (all settings chosen here)",
            config.VALIDATION_YEAR,
            "",
            "Brief s.3, s.7",
        ),
        ("Study", "Final fit years", config.FINAL_TRAIN_YEARS, "", "Brief s.3"),
        ("Study", "Test year (never used to choose anything)", config.TEST_YEAR, "", "Brief s.3"),
        ("PV", "Array size", pv["kwp"], "kWp", "Brief s.5 (4 x 550 W, typical shop kit)"),
        ("PV", "Array size, sensitivity", pv["kwp_sensitivity"], "kWp", "Brief s.5, s.7"),
        ("PV", "Tilt / azimuth", [pv["tilt_deg"], pv["azimuth_deg"]], "deg", "Brief s.5"),
        (
            "PV",
            "Temperature coefficient",
            100 * pv["gamma_pdc_per_c"],
            "%/C",
            "JA Solar JAM72S30-550/MR datasheet",
        ),
        ("PV", "System losses", pv["system_losses_pct"], "%", "PVWatts v5 (Dobos 2014)"),
        (
            "PV",
            "Inverter efficiency (PV model)",
            pv["inverter_eta_nom"],
            "",
            "PVWatts v5 (Dobos 2014)",
        ),
        ("PV", "Ground albedo", pv["albedo"], "", "ASSUMPTION"),
        (
            "Load",
            "Shop open / close",
            [config.SHOP["open_hour"], config.SHOP["close_hour"]],
            "h",
            "PeopleSuN grocery shops (medians)",
        ),
        ("Load", "Sunday opening", config.SHOP["sunday_open_hour"], "h", "ASSUMPTION"),
    ]
    for name, a in fridge["appliances"].items():
        source = ("Haier Thermocool HTF-379IS product page" if name == "chest_freezer"
                  else "ASSUMPTION (no datasheet found)")  # fmt: skip
        rows.append(("Load", f"{name} (critical): count / rated kWh per day",
                     [a["count"], a["rated_kwh_day"]], "- / kWh", source))  # fmt: skip
    rows += [
        ("Load", "Refrigeration use factor", fridge["use_factor"], "x rated", "ASSUMPTION"),
        (
            "Load",
            "Use factor, sensitivity",
            fridge["use_factor_sensitivity"],
            "x rated",
            "Brief s.7",
        ),
        (
            "Load",
            "Non-critical appliance watts",
            [f"{k} {v['count']} x {show(v['watts'])} W" for k, v in config.NONCRITICAL.items()],
            "W",
            "Counts and hours: PeopleSuN; watts: ASSUMPTION",
        ),
        (
            "Grid",
            "NERC band minimum supply A / B / C / D / E",
            list(config.NERC_BAND_HOURS.values()),
            "h/day",
            "NERC MYTO orders, Appendix 1",
        ),
        (
            "Grid",
            "Evening outage factor (18:00-23:00)",
            config.OUTAGE["evening_factor"],
            "x",
            "ASSUMPTION",
        ),
        (
            "Grid",
            "Seasonal amplitude of outage hazard",
            config.OUTAGE["seasonal_amplitude"],
            "",
            "ASSUMPTION (month shape from PeopleSuN)",
        ),
    ]
    for name, s in config.SCENARIOS.items():
        hours = "PeopleSuN FCT median" if "survey" in name else "NERC band minimum"
        source = f"{hours}; outage length ASSUMPTION"
        rows.append(("Scenario", f"{name}: grid h/day / mean outage h",
                     [s["target_hours"], s["mean_outage_h"]], "h", source))  # fmt: skip
    rows += [
        ("Battery", "Model", b["model"], "", "Deye brochure 2026-09"),
        ("Battery", "Capacity", b["capacity_kwh"], "kWh", "Deye datasheet (51.2 V x 100 Ah)"),
        ("Battery", "Capacity, sensitivity", b["capacity_sensitivity_kwh"], "kWh", "Brief s.7"),
        (
            "Battery",
            "SOC min / max",
            [b["soc_min"], b["soc_max"]],
            "",
            "Deye datasheet (recommended DoD 90 %)",
        ),
        (
            "Battery",
            "Max charge / discharge power",
            [b["max_charge_kw"], b["max_discharge_kw"]],
            "kW",
            "Deye datasheet (recommended 50 A)",
        ),
        (
            "Battery",
            "Charge / discharge efficiency",
            [b["eta_charge"], b["eta_discharge"]],
            "",
            "ASSUMPTION",
        ),
        ("Battery", "Cycle life (90 % DoD)", b["cycle_life"], "cycles", "Deye datasheet"),
        ("Battery", "Price", b["price_ngn"], "NGN", "Jumia Nigeria, retrieved 2026-11-30"),
        (
            "Battery",
            "Wear cost per kWh discharged",
            config.battery_wear_cost_ngn_per_kwh(),
            "NGN/kWh",
            "Derived: price / (cycle life x usable kWh)",
        ),
        ("Battery", "Initial SOC of every run", b["initial_soc"], "", "ASSUMPTION"),
        (
            "Inverter",
            "Model / rated power",
            [inv["model"], inv["rated_kw"]],
            "kW",
            "Growatt SPF 3500 ES datasheet",
        ),
        (
            "Inverter",
            "Max AC charging (grid + generator)",
            inv["max_ac_charge_kw"],
            "kW",
            "Growatt datasheet, capped by battery power",
        ),
        ("Grid", "Import limit", config.GRID["import_limit_kw"], "kW", "ASSUMPTION"),
    ]
    for site, bands in config.TARIFF_NGN_PER_KWH.items():
        source = ("NERC order 2026/093 (Ikeja Electric); use in Lagos ASSUMPTION"
                  if site == "lagos" else "NERC order 2026/088 (AEDC)")  # fmt: skip
        rows.append(("Tariff", f"{site}: Band A / B / C / D / E (Non-MD)",
                     list(bands.values()), "NGN/kWh", source))  # fmt: skip
    rows += [
        ("Generator", "Model", g["model"], "", "Sumec Plaza review"),
        ("Generator", "Rated power", g["rated_kw"], "kW", "Brief s.5 (student decision)"),
        ("Generator", "Minimum load", g["min_load_fraction"], "x rated", "ASSUMPTION"),
        (
            "Generator",
            "Fuel at 50 % load",
            g["fuel_points"][0][1],
            "L/h",
            "Sumec Plaza review (15 L / 14 h)",
        ),
        (
            "Generator",
            "Fuel at 100 % load",
            g["fuel_points"][1][1],
            "L/h",
            "ASSUMPTION (unverified retail catalogue)",
        ),
        (
            "Generator",
            "Fuel curve F0 (per rated kW) / F1",
            [f0, f1],
            "L/h/kW / L/kWh",
            "Derived (HOMER linear form)",
        ),
        ("Generator", "Start cost (penalty)", g["start_cost_ngn"], "NGN", "ASSUMPTION"),
        (
            "Prices",
            "Petrol",
            config.PETROL["price_ngn_per_l"],
            "NGN/L",
            "NBS May 2026, via Premium Times",
        ),
        ("Prices", "Petrol, sensitivity", config.PETROL["price_sensitivity"], "NGN/L", "Brief s.7"),
        (
            "Prices",
            "CO2 of petrol",
            config.PETROL["co2_kg_per_l"],
            "kg/L",
            "US EPA Emission Factors Hub 2025",
        ),
        (
            "Prices",
            "Value of lost load, critical",
            config.PENALTY["voll_critical_ngn_per_kwh"],
            "NGN/kWh",
            "ASSUMPTION",
        ),
        (
            "Prices",
            "Value of lost load, non-critical",
            config.PENALTY["voll_noncritical_ngn_per_kwh"],
            "NGN/kWh",
            "ASSUMPTION",
        ),
        ("Forecast", "Horizon", config.FORECAST["horizon_h"], "h", "Brief s.6.3"),
        (
            "Forecast",
            "Temperature forecast noise (sd)",
            config.FORECAST["temp_noise_sd_c"],
            "C",
            "ASSUMPTION (brief s.6.3)",
        ),
        (
            "Forecast",
            "Laplace smoothing (Markov grid model)",
            config.FORECAST["laplace_alpha"],
            "",
            "Brief s.6.3 (add-one)",
        ),
        (
            "MPC",
            "Horizon MPC-F / MPC-PF",
            [config.FORECAST["horizon_h"] + 1, config.MPC["pf_horizon_h"]],
            "steps of 1 h",
            "Brief s.6.4, s.6.5 (MPC-F: hour 0 + 24 forecast hours)",
        ),
        (
            "MPC",
            "HiGHS threads / MIP gap / time limit (s)",
            list(config.MPC["solver"].values()),
            "",
            "Brief s.6.4",
        ),
    ]
    for scenario, by_strategy in config.MPC_WEIGHTS.items():
        w = by_strategy["MPC-F"]
        rows.append(("MPC", f"{scenario}: MPC-F reserve penalty / N / terminal factor",
                     [w["reserve_penalty_ngn_per_kwh"], w["reserve_hours"],
                      w["terminal_factor"]], "NGN/kWh/h / h / x tariff",
                     "Chosen on 2024 (src/tune_mpc.py)"))  # fmt: skip
        rows.append(("MPC", f"{scenario}: MPC-PF terminal factor",
                     by_strategy["MPC-PF"]["terminal_factor"], "x tariff",
                     "Chosen on 2024 (src/tune_mpc.py)"))  # fmt: skip
    for scenario, sc in config.SCENARIOS.items():
        source = SCENARIO_SOURCE.get(scenario, "NERC band minimum hours (brief s.4)")
        rows.append(("Scenarios", f"{scenario}: grid hours per day / mean outage / tariff band",
                     [sc["target_hours"], sc["mean_outage_h"], sc["band"]], "h / h / -",
                     source))  # fmt: skip
    r, s = config.RULES, config.SBU
    rows += [
        ("Rules", "RB-LF/RB-CC: grid charges battery to", r["grid_charge_target_soc"], "SOC",
         "ASSUMPTION (brief s.6.2, installer grid-first setting)"),
        ("Rules", "Generator start (all rules, grid off)", r["gen_start_soc"], "SOC",
         "ASSUMPTION (brief s.6.2)"),
        ("Rules", "RB-CC: generator stops at", r["cc_stop_soc"], "SOC",
         "ASSUMPTION (brief s.6.2)"),
        ("Rules", "RB-SBU: back to grid / back to battery",
         [s["back_to_grid_soc"], s["back_to_battery_soc"]], "SOC",
         "Growatt SPF 3500/5000 ES manual, programs 12/13 (Li defaults)"),
        ("Rules", "RB-SBU: grid charges battery", "no", "",
         "ASSUMPTION (program 14 = Only Solar)"),
    ]  # fmt: skip
    rows.append(("Simulator", "Energy balance tolerance per hour",
                 config.SIMULATION["balance_tolerance_kwh"], "kWh", "Brief s.6.1"))  # fmt: skip
    return rows


def t1_table():
    cols = ["group", "parameter", "value", "unit", "source"]
    table = pd.DataFrame(t1_rows(), columns=cols)
    table["value"] = table["value"].map(show)
    return table


# ---------------------------------------------------------------------------
# T2c: forecast skill at a few lead times
# ---------------------------------------------------------------------------
def t2c_table(by_lead):
    """Rows of by_lead_2025.csv at T2C_LEADS, plus PV skill against climatology.

    skill_pct is against the T2 reference (persistence for PV, seasonal naive for load;
    Brier skill against climatology for the grid). skill_vs_climatology_pct (PV only) =
    100 x (1 - RMSE / RMSE of climatology at the same lead).
    """
    part = by_lead[by_lead["lead_h"].isin(T2C_LEADS)].copy()
    pv_clim = part[(part["target"] == "pv") & (part["model"] == "climatology")]
    clim_rmse = pv_clim.set_index(["scope", "lead_h"])["rmse_kw"]
    keys = list(zip(part["scope"], part["lead_h"], strict=True))
    clim = pd.Series([clim_rmse.get(k) for k in keys], index=part.index, dtype=float)
    is_pv = part["target"] == "pv"
    part.loc[is_pv, "skill_vs_climatology_pct"] = 100 * (1 - part["rmse_kw"] / clim)[is_pv]
    return part.reset_index(drop=True)


# ---------------------------------------------------------------------------
# environment.txt
# ---------------------------------------------------------------------------
def environment_text():
    """Python version, OS, CPU and the exact package versions (pip freeze)."""
    import psutil

    freeze = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True,
                            text=True, check=True).stdout  # fmt: skip
    memory_gb = psutil.virtual_memory().total / 1024**3
    lines = [
        "Environment of the project's virtual environment, recorded by python -m"
        " src.report_pack (the simulations ran on this machine and venv)",
        f"Python: {platform.python_version()} ({platform.python_implementation()})",
        f"OS: {platform.platform()}",
        f"CPU: {cpu_name()}, {platform.machine()}, {psutil.cpu_count()} logical cores",
        f"Memory: {memory_gb:.0f} GB",
        "",
        "pip freeze:",
        freeze.strip(),
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# RESULTS.md: placeholders that point at table cells
# ---------------------------------------------------------------------------
PLACEHOLDER = re.compile(r"\{\{(.+?)\}\}")
# Decimal or thousands-separated numbers typed into the template by hand. Section
# references such as "METHODS section 7.7" are allowed.
TYPED_NUMBER = re.compile(r"(?<!section )(?<![\w.])(\d+\.\d+|\d{1,3}(,\d{3})+)(?![\w])")
AGGREGATES = {"min": min, "max": max, "sum": sum, "count": len}


def pack_tables():
    """Every CSV table of the pack, by its id (the file name before the first '_')."""
    return {p.name.split("_")[0]: pd.read_csv(p, dtype=str, keep_default_na=False)
            for p in sorted(config.TABLES_DIR.glob("T*.csv"))}  # fmt: skip


def parse_placeholder(spec):
    """'T3 | scenario=x; strategy=y | column | .2f' -> (table, filters, column, fmt)."""
    parts = [p.strip() for p in spec.split("|")]
    if len(parts) not in (3, 4):
        raise ValueError(f"placeholder needs 3 or 4 parts: {{{{{spec}}}}}")
    table, filters, column = parts[:3]
    fmt = parts[3] if len(parts) == 4 else ""
    pairs = [f.split("=", 1) for f in filters.split(";") if f.strip()]
    return table, {k.strip(): v.strip() for k, v in pairs}, column, fmt


def resolve(tables, spec):
    """Value of one placeholder and where it came from.

    The column may be wrapped in an aggregate, e.g. max(decide_ms_p50), over all rows that
    match the filters; without one, exactly one row must match.
    """
    table_id, filters, column, fmt = parse_placeholder(spec)
    if table_id not in tables:
        raise ValueError(f"no table {table_id} in {config.TABLES_DIR}: {{{{{spec}}}}}")
    rows = tables[table_id]
    wanted = [k for k in filters] + [re.sub(r"^\w+\((\w+)\)$", r"\1", column)]
    missing = [c for c in wanted if c not in rows.columns]
    if missing:
        raise ValueError(f"table {table_id} has no column {missing}: {{{{{spec}}}}}")
    for key, value in filters.items():
        rows = rows[rows[key] == value]
    match = re.fullmatch(r"(\w+)\((\w+)\)", column)
    if match:
        func, col = match.groups()
        values = [float(v) for v in rows[col] if v != ""]
        if not values:
            raise ValueError(f"no values for {{{{{spec}}}}}")
        value = AGGREGATES[func](values)
    else:
        if len(rows) != 1:
            raise ValueError(f"{len(rows)} rows match {{{{{spec}}}}}, expected 1")
        value, col = rows[column].iloc[0], column
        if fmt:
            if value == "":
                raise ValueError(f"empty cell for {{{{{spec}}}}}")
            value = float(value)
    text = format(value, fmt) if fmt else str(value)
    source = {"table": table_id, "rows": "; ".join(f"{k}={v}" for k, v in filters.items()),
              "column": column, "n_rows": len(rows)}  # fmt: skip
    return text, source


def typed_numbers(template):
    """Decimal or thousands-separated numbers outside the placeholders (should be none)."""
    return [m.group(0) for m in TYPED_NUMBER.finditer(PLACEHOLDER.sub("", template))]


def render(template, tables):
    """Fill every placeholder; return (markdown, sources table)."""
    typed = typed_numbers(template)
    if typed:
        raise ValueError(f"numbers typed by hand in the template: {typed}")
    sources, section = [], ""
    out = []
    for line in template.splitlines():
        if line.startswith("#"):
            section = line.lstrip("# ").strip()

        def fill(m, section=section):
            text, src = resolve(tables, m.group(1))
            sources.append({"section": section, "value": text, **src})
            return text

        out.append(PLACEHOLDER.sub(fill, line))
    markdown = "\n".join(out) + "\n"
    if "{{" in markdown or "}}" in markdown:
        raise ValueError("a placeholder was not filled (split over two lines?)")
    return markdown, pd.DataFrame(sources)


# ---------------------------------------------------------------------------
# The worded claims of RESULTS.md, checked against the tables
# ---------------------------------------------------------------------------
def numeric(table):
    """A pack table (read as text) with every column that holds numbers made numeric."""
    out = table.copy()
    for col in out.columns:
        converted = pd.to_numeric(out[col].replace("", None), errors="coerce")
        if converted.notna().sum() == (out[col] != "").sum():
            out[col] = converted
    return out


def claims(tables):
    """(claim, holds?) for every statement in RESULTS_template.md that is words, not a
    filled-in number. If a rerun changes the results, a claim may stop holding: then
    report_pack stops and the template text must be revised."""
    t3, t3b, t4, t5 = (numeric(tables[k]) for k in ("T3", "T3b", "T4", "T5"))
    rules = t3["strategy"].str.startswith("RB-")
    grid_first = t3["strategy"].isin(["RB-LF", "RB-CC"])
    mpc_f = t3[t3["strategy"] == "MPC-F"].set_index("scenario")
    sbu = t3[t3["strategy"] == "RB-SBU"].set_index("scenario")
    others = [s for s in config.SCENARIOS if s != "lagos_bandA"]
    by_cost = t3.pivot(index="scenario", columns="strategy", values="cost_total_ngn")
    t4_ref = t4[t4["is_reference"] == "True"].drop_duplicates("scenario").set_index("scenario")

    def t4_level(scenario, factor, level, column="mpc_f_saving_vs_rb_lf_pct"):
        rows = t4[(t4["scenario"] == scenario) & (t4["factor"] == factor)]
        return rows[rows["level"] == level][column].iloc[0]

    def ref(scenario, column="mpc_f_saving_vs_rb_lf_pct"):
        return t4_ref.loc[scenario, column]

    with_pen = t4["mpc_f_saving_vs_rb_lf_with_penalties_pct"]
    quality = t4[t4["factor"] == "forecast_quality"]
    survey_quality = quality[quality["scenario"] == "abuja_survey"]
    laptop = t5[t5["label"] == "laptop"].groupby("strategy")["decide_ms_p50"].max()
    return [
        ("RQ2: MPC-F cheaper than all three rules in every scenario",
         (mpc_f[["saving_vs_rb_lf_pct", "saving_vs_rb_cc_pct", "saving_vs_rb_sbu_pct"]] > 0)
         .all().all()),
        ("RQ2/RQ4: unmet critical load exactly 0 in every T3 run",
         (t3["unmet_critical_kwh"] == 0).all()),
        ("RQ3: unmet critical load exactly 0 in every MPC-F run of T4",
         (t4["mpc_f_unmet_critical_kwh"] == 0).all()),
        ("RQ2/RQ4: no rule sheds any load", (t3.loc[rules, "shed_noncritical_kwh"] == 0).all()),
        ("RQ2: smallest MPC-F saving vs RB-LF in lagos_bandB",
         mpc_f["saving_vs_rb_lf_pct"].idxmin() == "lagos_bandB"),
        ("RQ2: grid-first rules never start the generator outside abuja_survey",
         (t3.loc[grid_first & (t3["scenario"] != "abuja_survey"), "gen_hours"] == 0).all()),
        ("RQ2: RB-SBU cheaper than RB-LF in lagos_bandA",
         sbu.loc["lagos_bandA", "saving_vs_rb_lf_pct"] > 0),
        ("RQ2: RB-SBU the most expensive strategy outside lagos_bandA",
         all(by_cost.loc[s].idxmax() == "RB-SBU" for s in others)),
        ("RQ2: RB-SBU never cheaper than RB-LF on 2024 in the Band B scenarios (T3b)",
         (t3b[t3b["scenario"].isin(others)]["rb_sbu_saving_vs_rb_lf_pct"] < 0).all()),
        ("RQ3: MPC-F dearer than RB-LF at exactly one level",
         (t4["mpc_f_saving_vs_rb_lf_pct"] < 0).sum() == 1),
        ("RQ3: exactly two more levels turn negative with penalties",
         ((with_pen < 0) & (t4["mpc_f_saving_vs_rb_lf_pct"] >= 0)).sum() == 2),
        ("RQ3: Band A, a bigger battery and more PV raise the lagos_bandB saving",
         min(t4_level("lagos_bandB", "grid_band", "Band A"),
             t4_level("lagos_bandB", "battery", "10.24 kWh"),
             t4_level("lagos_bandB", "pv", "3.3 kWp")) > ref("lagos_bandB")),
        ("RQ3: dearer petrol raises the saving in abuja_survey, lowers it in lagos_bandB",
         t4_level("abuja_survey", "fuel_price", "NGN 2,500.00/L") > ref("abuja_survey")
         and t4_level("lagos_bandB", "fuel_price", "NGN 2,500.00/L") < ref("lagos_bandB")),
        ("RQ3: perfect forecast helps in lagos_bandB",
         t4_level("lagos_bandB", "forecast_quality", "perfect PV, load and grid")
         > ref("lagos_bandB")),
        ("RQ3: perfect forecast gives the smallest forecast-quality saving in abuja_survey",
         survey_quality.set_index("level")["mpc_f_saving_vs_rb_lf_pct"].idxmin()
         == "perfect PV, load and grid"),
        ("RQ3: outages x2 mismatch no worse than refitted in abuja_survey",
         t4_level("abuja_survey", "outage_model_mismatch", "outage_length_x2")
         >= t4_level("abuja_survey", "outage_model_mismatch", "outage_length_x2",
                     "mpc_f_refitted_saving_vs_rb_lf_pct")),
        ("RQ3: MPC-F cheaper than RB-SBU in every row of T4",
         (t4["mpc_f_saving_vs_rb_sbu_pct"] > 0).all()),
        ("RQ3: RB-SBU beats RB-LF only on the Band A tariff or with the 10.24 kWh battery",
         set(map(tuple, t4[t4["rb_sbu_cost_ngn"] < t4["rb_lf_cost_ngn"]][["factor", "level"]]
                 .drop_duplicates().to_numpy()))
         <= {("grid_band", "Band A"), ("battery", "10.24 kWh")}),
        ("RQ3: smallest MPC-F margin over RB-SBU with the 10.24 kWh battery in lagos_bandB",
         t4.loc[t4["mpc_f_saving_vs_rb_sbu_pct"].idxmin(), ["scenario", "level"]].tolist()
         == ["lagos_bandB", "10.24 kWh"]),
        ("RQ4: MPC-PF needs no more time per decision than MPC-F",
         laptop["MPC-PF"] <= laptop["MPC-F"]),
    ]  # fmt: skip


def check_claims(tables):
    """Raise if any worded claim of RESULTS.md no longer holds."""
    broken = [claim for claim, holds in claims(tables) if not holds]
    if broken:
        raise ValueError("RESULTS template claims no longer hold:\n- " + "\n- ".join(broken))


def main():
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    t1_table().to_csv(T1, index=False)
    t2c_table(pd.read_csv(BY_LEAD)).to_csv(T2C, index=False, float_format="%.4f")
    font = figures.set_style()
    f1 = figures.architecture_figure()
    ENVIRONMENT.write_text(environment_text())
    tables = pack_tables()
    check_claims(tables)
    markdown, sources = render(TEMPLATE.read_text(), tables)
    RESULTS.write_text(markdown)
    sources.index += 1  # number 1 is the first number in RESULTS.md
    sources.to_csv(SOURCES, index_label="n")
    print(f"Figure font: {font}")
    print(f"Written: {T1}, {T2C}, {f1}, {ENVIRONMENT}, {RESULTS} ({len(sources)} numbers, "
          f"sources in {SOURCES.name})")  # fmt: skip


if __name__ == "__main__":
    main()
