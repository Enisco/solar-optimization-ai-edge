"""Report figures (brief, section 10): PNG, 300 dpi, 6.3 in wide, Arial (or Liberation
Sans; DejaVu Sans if neither is installed), greyscale-readable, no titles in the image.

F1: system and DSS architecture (milestone 8). F2: example 3-day dispatch, RB-LF vs MPC-F.
F3: annual cost by scenario and strategy.
F4: sensitivity of the MPC-F saving (milestone 5).
F5: trade-offs of cost, load not served and decision time (milestone 6).
The 24 h schedule chart of the decision-support page (milestone 7, inside F6).
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from src import config  # noqa: E402

FIGURE = config.REPORT_FIGURE  # width, dpi, font size and fonts (brief, section 10)
FONTS = FIGURE["fonts"]

# The greys, hatches, line styles and panel heights below are presentation choices only
# (they change no result), so they stay here next to the plotting code.

# Greyscale look of each strategy: fill grey level, hatch, line colour and style.
STYLE = {
    "RB-LF": {"fill": "0.85", "hatch": "", "line": "0.55", "dash": "--"},
    "RB-CC": {"fill": "0.65", "hatch": "///", "line": "0.4", "dash": ":"},
    "RB-SBU": {"fill": "1.0", "hatch": "...", "line": "0.5", "dash": (0, (4, 1, 1, 1))},
    "MPC-F": {"fill": "0.35", "hatch": "", "line": "0.0", "dash": "-"},
    "MPC-PF": {"fill": "0.05", "hatch": "", "line": "0.0", "dash": "-."},
}
SCENARIO_LABELS = {
    "lagos_bandA": "Lagos\nBand A",
    "lagos_bandB": "Lagos\nBand B",
    "abuja_bandB": "Abuja\nBand B",
    "abuja_survey": "Abuja\nsurvey (6 h/day)",
}


def available_font():
    """First font of FONTS that matplotlib can find on this machine."""
    for name in FONTS:
        try:
            font_manager.findfont(name, fallback_to_default=False)
            return name
        except ValueError:
            continue
    return "DejaVu Sans"


def set_style():
    """Apply the report style; returns the font actually used (logged by the caller)."""
    font = available_font()
    plt.rcParams.update(
        {
            "font.family": font,
            "font.size": FIGURE["font_size"],
            "axes.linewidth": 0.6,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "axes.axisbelow": True,  # gridlines behind the bars
            "grid.color": "0.9",
            "grid.linewidth": 0.5,
            "legend.frameon": False,
            "hatch.linewidth": 0.5,
        }
    )
    return font


def new_figure(height_in, nrows=1, ncols=1, **kwargs):
    """A figure exactly FIGURE['width_in'] wide. Constrained layout fits labels and legends
    inside the canvas, so the saved PNG keeps the full width (no tight cropping)."""
    return plt.subplots(
        nrows, ncols, figsize=(FIGURE["width_in"], height_in), layout="constrained", **kwargs
    )


def save(fig, name):
    """Save at FIGURE['dpi'] without cropping: the PNG is width_in x dpi pixels wide."""
    path = config.REPORT_DIR / "figures" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=FIGURE["dpi"])
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# F3: annual cost
# ---------------------------------------------------------------------------
def clip_height(values, factor=4.0):
    """Top of the F3 axis (NGN thousand). A bar more than `factor` x the median bar would
    flatten all the others, so such bars are cut at the top and labelled with their value."""
    values = np.sort(np.asarray(values, float))
    ordinary = values[values <= factor * np.median(values)]
    return ordinary.max() * 1.08


def annual_cost_figure(table, strategies):
    """Grouped bars: operating cost (NGN thousand/yr) per scenario and strategy, with the
    cost change vs RB-LF (%) written above the MPC bars. table: (scenario, strategy) index."""
    scenarios = list(config.SCENARIOS)
    fig, ax = new_figure(2.6)
    width = 0.8 / len(strategies)
    top = clip_height(table["cost_total_ngn"].to_numpy() / 1000)
    x = np.arange(len(scenarios))
    for i, strategy in enumerate(strategies):
        style = STYLE[strategy]
        rows = table.xs(strategy, level="strategy").reindex(scenarios)
        cost = rows["cost_total_ngn"].to_numpy() / 1000
        pos = x + (i - (len(strategies) - 1) / 2) * width
        ax.bar(
            pos,
            np.minimum(cost, top),
            width * 0.92,
            color=style["fill"],
            hatch=style["hatch"],
            edgecolor="0.0",
            linewidth=0.4,
            label=strategy,
        )
        for p, c in zip(pos, cost, strict=True):
            if c > top:  # clipped bar: write its value on it
                label = {"ha": "center", "va": "top", "rotation": 90, "fontsize": 5.5}
                box = {"facecolor": "1.0", "edgecolor": "none", "pad": 0.5}
                ax.text(p, top * 0.98, f"{c:,.0f}", bbox=box, **label)
        if strategy.startswith("MPC"):
            for p, c, s in zip(pos, cost, rows["saving_vs_rb_lf_pct"], strict=True):
                change = -s  # cost change vs RB-LF, % (negative = cheaper)
                ax.text(
                    p,
                    c,
                    f"{change:+.0f}%".replace("-", "\u2212"),
                    ha="center",
                    va="bottom",
                    fontsize=5.5,
                )
    ax.set_xticks(x, [SCENARIO_LABELS[s] for s in scenarios])
    ax.set_ylabel("operating cost, 2025 (NGN thousand/yr)")
    ax.set_ylim(0, top * 1.12)
    ax.legend(ncols=len(strategies), loc="upper left", fontsize=6)
    ax.text(
        0.99,
        0.97,
        "labels: cost change vs RB-LF",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=5.5,
        color="0.3",
    )
    ax.tick_params(axis="x", length=0)
    return save(fig, "F3_annual_cost.png")


# ---------------------------------------------------------------------------
# F2: 3-day dispatch
# ---------------------------------------------------------------------------
def shade_grid_off(ax, hourly):
    """Grey bands where the grid was actually off."""
    off = hourly["grid_on"].to_numpy() == 0
    t = hourly.index
    start = None
    for i, is_off in enumerate(np.append(off, False)):
        if is_off and start is None:
            start = i
        if not is_off and start is not None:
            end = t[i] if i < len(t) else t[-1] + (t[1] - t[0])
            ax.axvspan(t[start], end, color="0.88", linewidth=0, zorder=0)
            start = None


def dispatch_figure(runs, window, scenario):
    """Four stacked panels for the hours in `window`: SOC, grid import, generator output
    and unmet critical load, one line per strategy. runs: strategy -> hourly frame."""
    panels = [
        ("battery SOC (%)", lambda h: 100 * h["soc"]),  # start of each hour
        ("grid import (kW)", lambda h: h["grid_to_load_kw"] + h["grid_to_batt_kw"]),
        ("generator (kW)", lambda h: h["gen_kw"]),
        ("unmet critical (kW)", lambda h: h["unmet_critical_kw"]),
    ]
    fig, axes = new_figure(4.6, nrows=len(panels), sharex=True)
    for ax, (label, value) in zip(axes, panels, strict=True):
        for strategy, hourly in runs.items():
            h = hourly.loc[window]
            style = STYLE[strategy]
            ax.step(
                h.index,
                value(h),
                where="post",
                color=style["line"],
                linestyle=style["dash"],
                linewidth=1.0,
                label=strategy,
            )
        shade_grid_off(ax, runs[next(iter(runs))].loc[window])
        ax.set_ylabel(label)
        ax.grid(axis="x", color="0.9", linewidth=0.5)
    axes[0].set_ylim(0, 105)
    axes[-1].set_ylim(-0.02, max(0.1, axes[-1].get_ylim()[1]))
    off_patch = plt.Rectangle((0, 0), 1, 1, facecolor="0.88", edgecolor="0.6", linewidth=0.4)
    handles, labels = axes[0].get_legend_handles_labels()
    axes[0].legend(
        handles + [off_patch],
        labels + ["grid off"],
        ncols=len(runs) + 1,
        loc="lower left",
        bbox_to_anchor=(0, 1.0),
        fontsize=6,
    )
    axes[-1].set_xlabel(f"{SCENARIO_LABELS[scenario].replace(chr(10), ' ')}, local time")
    axes[-1].tick_params(axis="x", labelrotation=30)
    for tick in axes[-1].get_xticklabels():
        tick.set_horizontalalignment("right")
    fig.align_ylabels(axes)
    return save(fig, "F2_dispatch_3day.png")


# ---------------------------------------------------------------------------
# F4: sensitivity
# ---------------------------------------------------------------------------
FACTOR_LABELS = {
    "fuel_price": "Petrol price",
    "grid_band": "Grid band (hours and tariff)",
    "outage_length": "Mean outage length",
    "evening_factor": "Evening outage factor",
    "fridge_use_factor": "Fridge use factor",
    "battery": "Battery capacity",
    "pv": "PV size",
    "forecast_quality": "Forecasts of PV and load",
    "outage_model_mismatch": "Outage-model mismatch",
}


def sensitivity_rows(t4):
    """Figure rows, top to bottom: a header per factor, then its non-reference levels
    (the union over scenarios, in table order; a level that is one scenario's reference,
    e.g. Band B in lagos_bandB, is drawn from its reference row). Returns a list of
    (factor, level or None)."""
    rows = []
    for factor in FACTOR_LABELS:
        rows.append((factor, None))
        levels = t4.loc[(t4["factor"] == factor) & ~t4["is_reference"], "level"]
        # The "(refitted)" twin of a mismatch case is drawn as the bar of that case.
        levels = [lv for lv in dict.fromkeys(levels) if not lv.endswith("(refitted)")]
        if factor == "grid_band":
            levels = sorted(levels)  # Band A, B, C
        rows += [(factor, level) for level in levels]
    return rows


# Markers of F4 (presentation only).
PENALTY_DOT = {"marker": "o", "markersize": 2, "color": "0.0", "linestyle": ""}
MISMATCH_DIAMOND = {
    "marker": "D",
    "markersize": 3,
    "markerfacecolor": "white",
    "markeredgecolor": "0.0",
    "markeredgewidth": 0.6,
    "linestyle": "",
}
BAR = {"facecolor": STYLE["MPC-F"]["fill"], "edgecolor": "0.0", "linewidth": 0.3}
REFERENCE_LINE = {"color": "0.3", "linestyle": "--", "linewidth": 0.6}


def sensitivity_panel(ax, part, rows):
    """Bars and markers of one scenario (see sensitivity_figure)."""
    ref = part[part["is_reference"]].iloc[0]["mpc_f_saving_vs_rb_lf_pct"]
    ax.axvline(ref, **REFERENCE_LINE)
    for i, (factor, level) in enumerate(rows):
        if level is None:  # factor header row
            continue
        match = part[(part["factor"] == factor) & (part["level"] == level)]
        if match.empty:
            continue
        r = match.iloc[0]
        refitted = r.get("mpc_f_refitted_saving_vs_rb_lf_pct", np.nan)
        if np.isnan(refitted):
            ax.barh(i, r["mpc_f_saving_vs_rb_lf_pct"], 0.7, **BAR)
            ax.plot(r["mpc_f_saving_vs_rb_lf_with_penalties_pct"], i, **PENALTY_DOT)
        else:  # mismatch row: bar = refitted forecaster, diamond = not refitted
            ax.barh(i, refitted, 0.7, **BAR)
            ax.plot(r["mpc_f_saving_vs_rb_lf_pct"], i, **MISMATCH_DIAMOND)
    ax.axvline(0, color="0.0", linewidth=0.5)
    ax.grid(axis="x", color="0.9", linewidth=0.5)
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)


def sensitivity_figure(t4, scenarios):
    """One panel per scenario: MPC-F saving vs RB-LF (%) for every factor level (bars),
    the saving once penalties are counted (dots) and, for the mismatch test, the saving
    with the grid forecaster fitted on the reference outage series (hollow diamonds; the
    bar then shows the refitted forecaster). Dashed line: the reference set-up."""
    rows = sensitivity_rows(t4)
    fig, axes = new_figure(4.9, ncols=len(scenarios), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, scenario in zip(axes, scenarios, strict=True):
        sensitivity_panel(ax, t4[t4["scenario"] == scenario], rows)
        name = SCENARIO_LABELS[scenario].replace(chr(10), " ")
        ax.set_xlabel(f"{name}: MPC-F saving vs RB-LF (%)")
    labels = [FACTOR_LABELS[f] if lv is None else "   " + lv.replace("_", " ") for f, lv in rows]
    axes[0].set_yticks(np.arange(len(rows)), labels)
    for tick, (_, level) in zip(axes[0].get_yticklabels(), rows, strict=True):
        if level is None:
            tick.set_fontweight("bold")
    axes[0].set_ylim(len(rows) - 0.4, -0.6)
    handles = [
        plt.Rectangle((0, 0), 1, 1, **BAR),
        plt.Line2D([], [], **PENALTY_DOT),
        plt.Line2D([], [], **MISMATCH_DIAMOND),
        plt.Line2D([], [], **REFERENCE_LINE),
    ]
    labels = [
        "saving on operating cost",
        "saving on cost + penalties",
        "mismatch: grid forecaster not refitted",
        "reference set-up",
    ]
    fig.legend(handles, labels, loc="outside upper center", ncols=4, fontsize=6)
    return save(fig, "F4_sensitivity.png")


# ---------------------------------------------------------------------------
# F5: trade-offs (milestone 6)
# ---------------------------------------------------------------------------
# Marker of each strategy (presentation only); fill grey from STYLE.
MARKERS = {"RB-LF": "o", "RB-CC": "s", "RB-SBU": "v", "MPC-F": "^", "MPC-PF": "D"}
# RB-LF and RB-CC often coincide: RB-LF is drawn smaller and on top, so both stay visible.
MARKER_SIZE = {"RB-LF": 2.5, "RB-CC": 4.5, "RB-SBU": 4, "MPC-F": 4, "MPC-PF": 4}
DRAW_ORDER = ["RB-SBU", "RB-CC", "RB-LF", "MPC-F", "MPC-PF"]
SCENARIO_LINK = {"color": "0.75", "linewidth": 0.5, "zorder": 1}


def tradeoff_points(ax, runs, strategies, x_column, link=True):
    """One marker per scenario x strategy (y = operating cost); if `link`, a thin grey
    line joins the strategies of one scenario."""
    for scenario in config.SCENARIOS if link else []:
        part = runs[runs["scenario"] == scenario].set_index("strategy").reindex(strategies)
        ax.plot(part[x_column], part["cost_total_ngn"] / 1000, **SCENARIO_LINK)
    for strategy in [s for s in DRAW_ORDER if s in strategies]:
        part = runs[runs["strategy"] == strategy]
        ax.plot(
            part[x_column],
            part["cost_total_ngn"] / 1000,
            marker=MARKERS[strategy],
            markersize=MARKER_SIZE[strategy],
            markerfacecolor=STYLE[strategy]["fill"],
            markeredgecolor="0.0",
            markeredgewidth=0.5,
            linestyle="",
            label=strategy,
            zorder=3,
        )


def tradeoff_figure(runs, strategies):
    """Two panels sharing the y axis (2025 operating cost, NGN thousand/yr), one marker
    per scenario x strategy from the single-thread edge benchmark (T5, laptop rows), cost
    on a log scale: left, the median time per hourly decision (log scale; whisker to the
    95th percentile);
    right, load not served (unmet critical + shed non-critical, kWh/yr)."""
    runs = runs.copy()
    runs["not_served_kwh"] = runs["unmet_critical_kwh"] + runs["shed_noncritical_kwh"]
    fig, (left, right) = new_figure(2.8, ncols=2, sharey=True)
    for _, r in runs.iterrows():
        cost = r["cost_total_ngn"] / 1000
        left.plot([r["decide_ms_p50"], r["decide_ms_p95"]], [cost, cost], color="0.0", lw=0.5)
    tradeoff_points(left, runs, strategies, "decide_ms_p50")
    tradeoff_points(right, runs, strategies, "not_served_kwh", link=False)
    mpc_f = runs[runs["strategy"] == "MPC-F"]
    for _, r in mpc_f.iterrows():  # scenario names next to the MPC-F markers
        name = SCENARIO_LABELS[r["scenario"]].replace(chr(10), " ")
        cost = r["cost_total_ngn"] / 1000
        for ax, x in ((left, r["decide_ms_p95"]), (right, r["not_served_kwh"])):
            ax.annotate(
                name, (x, cost), xytext=(4, 0), textcoords="offset points", va="center",
                fontsize=5.5,
            )  # fmt: skip
    left.set_xscale("log")
    left.set_xlabel("time per hourly decision, median (whisker: p95), ms, 1 thread")
    left.set_ylabel("operating cost, 2025 (NGN thousand/yr, log scale)")
    left.set_xlim(right=left.get_xlim()[1] * 8)  # room for the scenario names
    right.set_xlabel("load not served, 2025 (kWh/yr)")
    right.set_xlim(right=right.get_xlim()[1] * 1.25)  # room for the scenario names
    critical = runs["unmet_critical_kwh"].sum()
    right.text(
        0.98,
        0.03,
        f"of which unmet critical (freezers): {critical:.0f} kWh, all runs together",
        transform=right.transAxes,
        ha="right",
        va="bottom",
        fontsize=5.5,
        color="0.3",
    )
    for ax in (left, right):
        ax.grid(axis="x", color="0.9", linewidth=0.5)
    # Log cost axis: RB-SBU in abuja_survey costs about 10x the others, which on a linear
    # axis would squeeze every other point into the bottom fifth.
    left.set_yscale("log")
    top = runs["cost_total_ngn"].max() / 1000
    ticks = [t for t in (50, 100, 200, 500, 1000, 2000) if t <= top * 1.2]
    left.set_yticks(ticks, [f"{t:,}" for t in ticks])
    left.minorticks_off()
    handles, labels = left.get_legend_handles_labels()
    order = [labels.index(s) for s in strategies]
    handles, labels = [handles[i] for i in order], [labels[i] for i in order]
    fig.legend(handles, labels, loc="outside upper center", ncols=len(strategies), fontsize=6)
    return save(fig, "F5_tradeoffs.png")


# ---------------------------------------------------------------------------
# Decision-support view chart (milestone 7; shown inside the F6 screenshot)
# ---------------------------------------------------------------------------
# Greyscale look of each energy source in the 24 h schedule (presentation only).
SOURCE_STYLE = {
    "pv_kw": {"label": "solar", "fill": "0.92", "hatch": ""},
    "grid_kw": {"label": "grid (expected)", "fill": "0.65", "hatch": ""},
    "battery_discharge_kw": {"label": "battery", "fill": "0.4", "hatch": "///"},
    "generator_kw": {"label": "generator", "fill": "0.1", "hatch": ""},
}


def dss_schedule_figure(schedule, soc_min):
    """Two panels for the DSS view: top, where the energy comes from each hour (stacked
    bars) with the load and any planned shedding; bottom, battery SOC at the end of each
    hour with the SOC floor. Returns the figure (the app shows it; nothing is saved)."""
    set_style()
    fig, (top, bottom) = new_figure(3.0, nrows=2, sharex=True, height_ratios=[2, 1])
    x = np.arange(len(schedule))
    base = np.zeros(len(schedule))
    for col, st in SOURCE_STYLE.items():
        vals = schedule[col].to_numpy()
        top.bar(x, vals, 0.85, bottom=base, color=st["fill"], hatch=st["hatch"],
                edgecolor="0.0", linewidth=0.3, label=st["label"])  # fmt: skip
        base = base + vals
    load = (schedule["load_critical_kw"] + schedule["load_noncritical_kw"]).to_numpy()
    top.step(x, load, where="mid", color="0.0", linewidth=0.9, label="load")
    shed = schedule["shed_noncritical_kw"].to_numpy()
    if shed.max() > 0:
        top.bar(x, -shed, 0.85, color="white", hatch="xxx", edgecolor="0.0",
                linewidth=0.3, label="shed (non-critical)")  # fmt: skip
    top.axhline(0, color="0.0", linewidth=0.4)
    top.set_ylabel("kW (planned)")
    top.legend(ncols=6, loc="upper left", fontsize=6, bbox_to_anchor=(0, 1.18))

    bottom.plot(x, 100 * schedule["soc_end"].to_numpy(), color="0.0", marker="o",
                markersize=2, linewidth=0.9)  # fmt: skip
    bottom.axhline(100 * soc_min, color="0.4", linestyle="--", linewidth=0.6)
    bottom.text(x[-1], 100 * soc_min, "SOC floor", ha="right", va="bottom", fontsize=6,
                color="0.3")  # fmt: skip
    bottom.set_ylim(0, 105)
    bottom.set_ylabel("battery SOC (%)")
    labels = [t.strftime("%H") for t in schedule.index]
    bottom.set_xticks(x, labels)
    bottom.set_xlabel("hour of day (plan starts at the left)")
    return fig


# ---------------------------------------------------------------------------
# F1: system and DSS architecture (milestone 8)
# ---------------------------------------------------------------------------
# Boxes of F1: (x, y, width, height) in axes fractions, fill grey, text. Layout and wording
# are presentation choices; the labels Data / Models / Dialogue are Sprague's DSS parts.
ARCHITECTURE_BOXES = {
    "inputs": ((0.00, 0.80, 1.00, 0.18), "0.93",
               "Data (step 1 and config.py)\n"
               "hourly 2021-2025: weather (NASA POWER) -> PV output;  shop load (PeopleSuN + "
               "datasheets) -> critical (freezers) and other;\nsynthetic grid outages "
               "(Markov, NERC bands + PeopleSuN);  prices and plant data (tariffs, petrol, "
               "battery, generator)"),
    "forecast": ((0.02, 0.40, 0.25, 0.28), "1.0",
                 "Models: forecasters\nnext 24 h, every hour\nPV, load: gradient boosting\n"
                 "P(grid on): Markov chain"),
    "mpc": ((0.35, 0.40, 0.25, 0.28), "1.0",
            "Models: MPC-F\nrolling 24 h MILP\n(Pyomo + HiGHS, 1 thread)\n"
            "outage reserve, least cost"),
    "plant": ((0.72, 0.40, 0.28, 0.28), "0.85",
              "Plant simulator\n(same for every strategy)\nPV, LiFePO4 battery,\n"
              "grid, petrol generator"),
    "dialogue": ((0.02, 0.09, 0.58, 0.20), "1.0",
                 "Dialogue: owner view (Streamlit, F6)\nnext-24 h schedule, expected cost, "
                 "battery SOC, warnings;\nthe owner marks loads critical or not"),
    "metrics": ((0.72, 0.09, 0.28, 0.20), "0.85",
                "Metrics (T3-T5)\ncost, unmet load, fuel,\nbattery cycles, compute\n"
                "also: RB-LF, RB-CC, RB-SBU,\nMPC-PF"),
}  # fmt: skip
# Arrows of F1: (from box, side, shift along that side, to box, side, shift, label,
# label offset x, label offset y).
ARCHITECTURE_ARROWS = [
    ("inputs", "bottom", -0.355, "forecast", "top", 0.0, "history up to now", 0.0, 0.0),
    ("inputs", "bottom", -0.025, "mpc", "top", 0.0, "prices, limits", 0.0, 0.0),
    ("inputs", "bottom", 0.36, "plant", "top", 0.0, "actual hours", 0.0, 0.0),
    ("forecast", "right", 0.0, "mpc", "left", 0.0, "forecasts", 0.0, 0.03),
    ("mpc", "right", 0.04, "plant", "left", 0.04, "setpoints", 0.0, 0.03),
    ("plant", "left", -0.04, "mpc", "right", -0.04, "measured\nstate", 0.0, -0.06),
    ("mpc", "bottom", -0.05, "dialogue", "top", 0.115, "plan", -0.035, 0.0),
    ("dialogue", "top", 0.215, "mpc", "bottom", 0.05, "critical\nloads", 0.05, 0.0),
    ("plant", "bottom", 0.0, "metrics", "top", 0.0, "hourly flows", 0.07, 0.0),
]


def box_anchor(box, side, shift=0.0):
    """Point on one side of a box, (x, y), shifted along that side by `shift`."""
    (x, y, w, h), _, _ = box
    return {
        "top": (x + w / 2 + shift, y + h),
        "bottom": (x + w / 2 + shift, y),
        "left": (x, y + h / 2 + shift),
        "right": (x + w, y + h / 2 + shift),
    }[side]


def architecture_figure():
    """F1: data, models and dialogue of the decision-support system, with the plant
    simulator that stands in for the real shop. The dashed frame is what would run on
    the edge device. Saves figures/F1_architecture.png and returns its path."""
    from matplotlib.patches import FancyBboxPatch, Rectangle

    set_style()
    fig, ax = new_figure(3.4)
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    for (x, y, w, h), fill, text in ARCHITECTURE_BOXES.values():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.015",
                                    facecolor=fill, edgecolor="0.0", linewidth=0.6))  # fmt: skip
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", linespacing=1.3)
    for start, s_side, s_shift, end, e_side, e_shift, label, dx, dy in ARCHITECTURE_ARROWS:
        a = box_anchor(ARCHITECTURE_BOXES[start], s_side, s_shift)
        b = box_anchor(ARCHITECTURE_BOXES[end], e_side, e_shift)
        ax.annotate("", xy=b, xytext=a,
                    arrowprops={"arrowstyle": "-|>", "color": "0.0", "linewidth": 0.7,
                                "shrinkA": 1, "shrinkB": 1})  # fmt: skip
        if label:
            mid = ((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy)
            ax.text(*mid, label, ha="center", va="center", fontsize=6, color="0.2",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.5})  # fmt: skip
    ax.add_patch(Rectangle((0.005, 0.065), 0.61, 0.65, fill=False, linestyle="--",
                           linewidth=0.7, edgecolor="0.3"))  # fmt: skip
    note = "dashed frame: edge device (tested single-thread on a laptop, not on a Raspberry Pi)"
    ax.text(0.31, 0.025, note, ha="center", va="center", fontsize=6, style="italic")
    return save(fig, "F1_architecture.png")
