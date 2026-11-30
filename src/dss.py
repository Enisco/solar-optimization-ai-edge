"""Decision-support view (brief, section 6.8): the "dialogue" part of the DSS.

For one chosen hour this module asks the real MPC-F what to do over the next 24 hours:
1. it reads the shop's state at that hour (battery SOC, generator on/off) from the saved
   MPC-F simulation of the test year, if there is one;
2. it makes the 24-hour forecast with the milestone-3 forecaster's hourly API (the same
   call an edge device would make, so only data up to that hour is used);
3. it relabels the load groups as the owner marked them (critical or not);
4. it solves the milestone-4 MILP once and turns the plan into a schedule table, the
   expected operating cost for the day, the SOC trajectory and plain-English warnings.

Nothing here is mock data, and nothing here changes the controller: with the reference
labels (refrigeration critical, the rest not) the first hour of the plan is exactly the
decision MPC-F made at that hour in the simulation (tested).

The web page itself is src/dss_app.py (Streamlit); this module has no Streamlit code so
that it can be tested and explained on its own.
"""

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from src import config
from src.experiments import chosen_weights, forecast_stage
from src.forecasting import load_forecaster
from src.inputs import Prices, load_scenario, scenario_prices
from src.mpc import LiveForecastHorizon, MPCController, first_hour_setpoints, plan_frame
from src.simulator import Observation, Setpoints, reference_plant

DSS = config.DSS
HOURLY_DIR = config.RESULTS_DIR / "hourly"
HOURS_SHOWN = config.FORECAST["horizon_h"]  # the view shows 24 hours: now + 23 more

# The two load groups the forecaster predicts (column of the inputs and of the forecast).
LOAD_GROUPS = {
    "refrigeration": "load_critical_kw",
    "other": "load_noncritical_kw",
}


# ---------------------------------------------------------------------------
# The shop's state at the chosen hour
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ShopState:
    """What the inverter would report at the start of the chosen hour."""

    soc: float  # battery state of charge (0-1)
    gen_was_on: bool  # was the generator running in the previous hour?
    source: str  # where the numbers come from (shown in the view)


def shop_state(scenario, time):
    """SOC and generator state at `time` from the saved MPC-F test-year run.

    If that file is missing (results/hourly/ is not in git) or does not cover `time`,
    the battery starts at config.BATTERY['initial_soc'] with the generator off.
    """
    path = HOURLY_DIR / f"{scenario}_{DSS['state_strategy']}.csv"
    if path.exists():
        hourly = pd.read_csv(path, index_col="time", usecols=["time", "soc", "gen_on"])
        hourly.index = pd.to_datetime(hourly.index, utc=True).tz_convert(config.TIMEZONE)
        if time in hourly.index:
            pos = hourly.index.get_loc(time)
            gen_was_on = bool(hourly["gen_on"].iloc[pos - 1]) if pos > 0 else False
            soc = float(hourly["soc"].iloc[pos])
            return ShopState(soc, gen_was_on, f"simulated {DSS['state_strategy']} run")
    return ShopState(config.BATTERY["initial_soc"], False, "default start SOC")


def observation(inputs, time, state):
    """The Observation of hour `time`: actual PV, load and grid state now (as measured)."""
    row = inputs.loc[time]
    return Observation(
        step=0,
        time=time,
        grid_on=bool(row["grid_on"]),
        soc=state.soc,
        pv_kw=float(row["pv_kw"]),
        load_critical_kw=float(row["load_critical_kw"]),
        load_noncritical_kw=float(row["load_noncritical_kw"]),
        gen_was_on=state.gen_was_on,
    )


# ---------------------------------------------------------------------------
# Marking loads critical or non-critical
# ---------------------------------------------------------------------------
def relabel(data, critical_groups):
    """HorizonData with the load groups moved to the class the owner chose.

    critical_groups: the names in LOAD_GROUPS marked critical. Critical load may only go
    unserved at the critical penalty (VOLL); the rest may be shed at the lower one.
    """
    groups = {g: np.asarray(getattr(data, col), float) for g, col in LOAD_GROUPS.items()}
    zero = np.zeros(data.steps)
    critical = sum((groups[g] for g in groups if g in critical_groups), zero)
    noncritical = sum((groups[g] for g in groups if g not in critical_groups), zero)
    return replace(data, load_critical_kw=critical, load_noncritical_kw=noncritical)


class RelabelledHorizon:
    """Wraps a horizon source (here LiveForecastHorizon) and applies relabel()."""

    def __init__(self, source, critical_groups):
        self.source = source
        self.critical_groups = critical_groups

    def __call__(self, obs):
        return relabel(self.source(obs), self.critical_groups)


# ---------------------------------------------------------------------------
# One recommendation
# ---------------------------------------------------------------------------
@dataclass
class Recommendation:
    """Everything the view shows for one hour."""

    scenario: str
    time: pd.Timestamp
    state: ShopState
    critical_groups: tuple
    schedule: pd.DataFrame  # one row per hour shown
    cost: dict  # expected operating cost over the hours shown, NGN
    warnings: list  # plain-English strings; empty if nothing is at risk
    solver: dict  # solve status from mpc.solve()
    setpoints: Setpoints | None  # what the inverter would be told for the first hour


def horizon_period(inputs, time):
    """The index of the chosen hour and the 24 hours after it (shorter at the data end)."""
    pos = inputs.index.get_loc(time)
    return inputs.index[pos : pos + config.FORECAST["horizon_h"] + 1]


def make_controller(scenario, inputs, time, critical_groups, forecaster, plant, prices):
    """The MPC-F controller of the scenario, with the owner's load labels applied."""
    source = LiveForecastHorizon(forecaster, inputs, horizon_period(inputs, time))
    weights = chosen_weights(scenario, "MPC-F")
    return MPCController(
        "MPC-F", plant, prices, weights, RelabelledHorizon(source, critical_groups)
    )


def schedule_table(plan, time, plant):
    """The solved plan as the owner-facing hourly schedule (first HOURS_SHOWN steps)."""
    p = plan.head(HOURS_SHOWN)
    table = pd.DataFrame(
        {
            "pv_kw": p["pv"] - p["q"],  # PV used (forecast minus curtailment)
            "load_critical_kw": p["lc"],
            "load_noncritical_kw": p["ln"],
            "p_grid_on": p["pi"],
            "grid_kw": p["g"],
            "battery_charge_kw": p["c_pv"] + p["c_g"] + p["c_u"],
            "battery_discharge_kw": p["d"],
            "generator_on": p["u"].round().astype(int),
            "generator_kw": p["p"],
            "shed_noncritical_kw": p["r"],
            "unmet_critical_kw": p["x"],
            "reserve_short_kwh": p["z"],
            "soc_end": p["e_end"] / plant.battery_kwh,
        }
    )
    table.index = pd.date_range(time, periods=len(table), freq="h", name="time")
    return table.clip(lower=0.0)  # removes solver round-off such as -1e-17


def expected_cost(schedule, plant, prices: Prices):
    """Planned operating cost (grid + fuel + battery wear) over the schedule, NGN.

    Same definition as metrics.cost_terms, applied to the plan; it is "expected" because
    it rests on forecasts. Generator starts are a penalty and are counted separately.
    """
    gen_on = schedule["generator_on"].to_numpy()
    fuel_l = (
        plant.fuel_f0_l_per_h_per_kw * plant.gen_rated_kw * gen_on
        + plant.fuel_f1_l_per_kwh * schedule["generator_kw"].to_numpy()
    ).sum()
    cost = {
        "grid_ngn": float(schedule["grid_kw"].sum() * prices.grid_ngn_per_kwh),
        "fuel_ngn": float(fuel_l * prices.petrol_ngn_per_l),
        "wear_ngn": float(schedule["battery_discharge_kw"].sum() * prices.battery_wear_ngn_per_kwh),
    }
    cost["total_ngn"] = cost["grid_ngn"] + cost["fuel_ngn"] + cost["wear_ngn"]
    cost["fuel_l"] = float(fuel_l)
    return cost


def hour_list(times):
    """'19:00, 20:00 and 21:00' style list of clock hours."""
    return hour_list_words([t.strftime("%H:%M") for t in times])


def first_hour_text(schedule):
    """What to do now, in one plain sentence, from the first row of the schedule."""
    now = schedule.iloc[0]
    tol = DSS["warning_tolerance_kwh"]
    parts = []
    if now["generator_on"]:
        parts.append(f"run the generator ({now['generator_kw']:.2f} kW)")
    if now["grid_kw"] > tol:
        parts.append(f"take {now['grid_kw']:.2f} kW from the grid")
    if now["battery_discharge_kw"] > tol:
        parts.append(f"use {now['battery_discharge_kw']:.2f} kW from the battery")
    if now["battery_charge_kw"] > tol:
        parts.append(f"charge the battery at {now['battery_charge_kw']:.2f} kW")
    if now["shed_noncritical_kw"] > tol:
        parts.append(f"switch off {now['shed_noncritical_kw']:.2f} kW of non-critical load")
    if not parts:
        parts.append("run the shop on solar only")
    return f"Now ({schedule.index[0]:%H:%M}): " + hour_list_words(parts) + "."


def hour_list_words(parts):
    """'a, b and c' from a list of phrases."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def risk_warnings(schedule, solver):
    """Plain-English warnings when critical load is at risk in the plan.

    - the plan leaves critical load unserved in some hour;
    - the battery is planned below the outage reserve (freezers would then depend on the
      generator starting if the grid fails);
    - the solver found no plan (the controller falls back to the load-following rule).
    """
    tol = DSS["warning_tolerance_kwh"]
    out = []
    if not solver["ok"]:
        out.append("No plan found this hour: the controller falls back to the simple rule.")
        return out
    unmet = schedule["unmet_critical_kw"]
    if (unmet > tol).any():
        hours = unmet.index[unmet > tol]
        out.append(
            f"Critical load at risk: the plan cannot cover {unmet.sum():.2f} kWh of "
            f"critical load at {hour_list(hours)}."
        )
    short = schedule["reserve_short_kwh"]
    if (short > tol).any():
        hours = short.index[short > tol]
        out.append(
            f"Battery below the outage reserve at {hour_list(hours)} "
            f"(up to {short.max():.2f} kWh short). If the grid fails then, the critical "
            "load depends on the generator."
        )
    return out


def recommend(
    scenario,
    time,
    critical_groups=None,
    soc=None,
    inputs=None,
    forecaster=None,
):
    """Ask MPC-F for the next-24 h plan at `time` (a timestamp in config.TIMEZONE).

    critical_groups: load groups marked critical (default config.DSS). soc: override the
    battery state of charge (0-1); default from the saved simulation (shop_state).
    inputs / forecaster: pass them in to avoid reloading (the app caches them).
    """
    time = pd.Timestamp(time)
    if time.tzinfo is None:
        time = time.tz_localize(config.TIMEZONE)
    critical_groups = tuple(DSS["critical_groups"] if critical_groups is None else critical_groups)
    inputs = load_scenario(scenario) if inputs is None else inputs
    if forecaster is None:
        forecaster = load_forecaster(scenario, forecast_stage(time.year))
    plant, prices = reference_plant(), scenario_prices(scenario)

    state = shop_state(scenario, time)
    if soc is not None:
        state = ShopState(float(soc), state.gen_was_on, "set by the user")
    controller = make_controller(scenario, inputs, time, critical_groups, forecaster, plant, prices)
    obs = observation(inputs, time, state)
    model, solver = controller.plan(obs)
    if solver["ok"]:
        schedule = schedule_table(plan_frame(model), time, plant)
        cost = expected_cost(schedule, plant, prices)
        setpoints = first_hour_setpoints(model, obs.grid_on)
    else:  # no feasible plan (never happened in the test year): only the warning is shown
        schedule, cost, setpoints = pd.DataFrame(), {"total_ngn": float("nan")}, None
    return Recommendation(
        scenario=scenario,
        time=time,
        state=state,
        critical_groups=critical_groups,
        schedule=schedule,
        cost=cost,
        warnings=risk_warnings(schedule, solver),
        solver=solver,
        setpoints=setpoints,
    )
