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
        "Environment of the simulation runs (written by python -m src.report_pack)",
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
    table = tables[table_id]
    rows = table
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
    return "\n".join(out) + "\n", pd.DataFrame(sources)


def main():
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    t1_table().to_csv(T1, index=False)
    t2c_table(pd.read_csv(BY_LEAD)).to_csv(T2C, index=False, float_format="%.4f")
    font = figures.set_style()
    f1 = figures.architecture_figure()
    ENVIRONMENT.write_text(environment_text())
    markdown, sources = render(TEMPLATE.read_text(), pack_tables())
    RESULTS.write_text(markdown)
    sources.index += 1  # number 1 is the first number in RESULTS.md
    sources.to_csv(SOURCES, index_label="n")
    print(f"Figure font: {font}")
    print(f"Written: {T1}, {T2C}, {f1}, {ENVIRONMENT}, {RESULTS} ({len(sources)} numbers, "
          f"sources in {SOURCES.name})")  # fmt: skip


if __name__ == "__main__":
    main()
