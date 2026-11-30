"""Report figures (brief, section 10): PNG, 300 dpi, 6.3 in wide, Arial (or Liberation
Sans; DejaVu Sans if neither is installed), greyscale-readable, no titles in the image.

F2: example 3-day dispatch, RB-LF vs MPC-F.  F3: annual cost by scenario and strategy.
F4: sensitivity of the MPC-F saving (milestone 5).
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
def annual_cost_figure(table, strategies):
    """Grouped bars: operating cost (NGN thousand/yr) per scenario and strategy, with the
    cost change vs RB-LF (%) written above the MPC bars. table: (scenario, strategy) index."""
    scenarios = list(config.SCENARIOS)
    fig, ax = new_figure(2.6)
    width = 0.8 / len(strategies)
    x = np.arange(len(scenarios))
    for i, strategy in enumerate(strategies):
        style = STYLE[strategy]
        rows = table.xs(strategy, level="strategy").reindex(scenarios)
        cost = rows["cost_total_ngn"].to_numpy() / 1000
        pos = x + (i - (len(strategies) - 1) / 2) * width
        ax.bar(
            pos,
            cost,
            width * 0.92,
            color=style["fill"],
            hatch=style["hatch"],
            edgecolor="0.0",
            linewidth=0.4,
            label=strategy,
        )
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
    ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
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
