"""Model predictive control (brief, sections 6.4 and 6.5): MPC-F and MPC-PF.

Every hour the controller
1. builds a horizon: hour 0 is the hour being decided (measured, see
   simulator.Observation); the later hours come from a forecast (MPC-F) or from the
   actual future data (MPC-PF, the perfect-foresight upper bound);
2. solves a small mixed-integer linear programme (MILP) for the whole horizon with
   HiGHS through Pyomo;
3. applies only the first hour of the plan, by turning it into simulator Setpoints.

The MILP (one step = 1 h, so kW and kWh are the same number), for every step k:

    PV - q + g + p + d = Lc + Ln - r - x + c_pv + c_g + c_u + w          (energy balance)
    e[k+1] = e[k] + eta_c * (c_pv + c_g + c_u) - d / eta_d                 (battery)
    Emin <= e <= Emax,   e[0] = energy measured now
    g <= Gmax * pi[k]                                     (grid under uncertainty)
    m * Ygen * u <= p <= Ygen * u,   s[k] >= u[k] - u[k-1]                 (generator)
    c_pv + c_g + c_u <= Cmax,   c_g + c_u <= Cac,   d <= Dmax               (power limits)
    q <= PV,  c_pv <= PV - q,  c_g <= g,  c_u + w <= p,  r <= Ln,  x <= Lc   (flow labels)
    e[k+1] >= Emin + R[k] - z[k],   z >= 0                    (soft outage reserve)

    minimise  sum_k [ c_grid g + c_fuel (F0 Ygen u + F1 p) + c_start s + c_wear d
                      + VOLL_c x + VOLL_n r + c_reserve z ]  -  v_terminal * e[H]

Names: q curtailed PV, g grid import, p generator output, u generator on (0/1), s start
(0/1), d battery discharge, c_pv / c_g / c_u battery charging from PV / grid / generator,
w generator output dumped (forced by the minimum load), r non-critical load shed,
x unmet critical load, e stored energy, z reserve shortfall, pi P(grid on).

The reserve R[k] is the critical energy needed to ride through the outage hours expected
in the next N hours (brief 6.4): R[k] = min(usable kWh, sum_{j=k+1}^{k+N} Lc[j](1-pi[j]) / eta_d).

The three charging flows are kept apart only so that the plan can be turned into the
simulator's setpoints (grid charging, generator charging). No binary is needed to stop
the battery charging and discharging in the same hour: doing both only loses energy
(efficiency) and costs wear, and spare energy can be curtailed or dumped for free.
"""

import math
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pyomo.environ as pyo
from pyomo.contrib.appsi.base import TerminationCondition
from pyomo.contrib.appsi.solvers import Highs

from src import config
from src.rule_based import LoadFollowing
from src.simulator import Observation, Setpoints

# The forecast arrays the MILP plans with (same names as forecasting.Forecast).
FORECAST_COLUMNS = ("pv_kw", "load_critical_kw", "load_noncritical_kw", "p_grid_on")


# ---------------------------------------------------------------------------
# Inputs of one solve
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MPCWeights:
    """The MPC settings chosen on 2024 (config.MPC_WEIGHTS)."""

    reserve_penalty_ngn_per_kwh: float  # per kWh below the reserve, per hour
    reserve_hours: int  # N: how far ahead the reserve looks
    terminal_factor: float  # value of a kWh left at the end, as a multiple of the tariff


@dataclass(frozen=True)
class HorizonData:
    """The values the MILP plans with. Index 0 is the hour being decided (measured)."""

    pv_kw: np.ndarray
    load_critical_kw: np.ndarray
    load_noncritical_kw: np.ndarray
    p_grid_on: np.ndarray

    @property
    def steps(self):
        return len(self.pv_kw)


def reserve_kwh(load_critical_kw, p_grid_on, hours, eta_discharge, usable_kwh):
    """R[k]: stored energy wanted at the end of step k to ride through expected outages.

    Sum of the critical load of steps k+1 .. k+N weighted by the chance the grid is off,
    divided by the discharge efficiency, capped at the usable capacity. Steps beyond the
    horizon are not counted.
    """
    expected_off = np.asarray(load_critical_kw) * (1.0 - np.asarray(p_grid_on))
    steps = len(expected_off)
    out = np.zeros(steps)
    for k in range(steps):
        out[k] = expected_off[k + 1 : k + 1 + hours].sum() / eta_discharge
    return np.minimum(out, usable_kwh)


# ---------------------------------------------------------------------------
# The MILP
# ---------------------------------------------------------------------------
def build_model(plant, prices, weights, steps):
    """Pyomo model for a horizon of `steps` hours. Forecast values are mutable parameters,
    so the same model is re-solved every hour after set_horizon()."""
    m = pyo.ConcreteModel()
    m.K = pyo.RangeSet(0, steps - 1)  # steps
    m.E = pyo.RangeSet(0, steps)  # energy points (start of each step, plus the end)
    mutable = {"mutable": True, "initialize": 0.0}
    m.pv = pyo.Param(m.K, **mutable)
    m.lc = pyo.Param(m.K, **mutable)
    m.ln = pyo.Param(m.K, **mutable)
    m.pi = pyo.Param(m.K, **mutable)
    m.res = pyo.Param(m.K, **mutable)
    m.e0 = pyo.Param(**mutable)
    m.u_prev = pyo.Param(**mutable)

    nonneg = pyo.NonNegativeReals
    for name in ("q", "g", "p", "d", "c_pv", "c_g", "c_u", "w", "r", "x", "z"):
        setattr(m, name, pyo.Var(m.K, within=nonneg))
    m.u = pyo.Var(m.K, within=pyo.Binary)
    m.s = pyo.Var(m.K, within=pyo.Binary)
    m.e = pyo.Var(m.E, bounds=(plant.e_min, plant.e_max))

    add_constraints(m, plant)
    m.cost = pyo.Objective(expr=objective(m, plant, prices, weights), sense=pyo.minimize)
    return m


def add_constraints(m, plant):
    """All constraints of the MILP (see the module docstring)."""
    eta_c, eta_d = plant.eta_charge, plant.eta_discharge

    def charge(m, k):
        return m.c_pv[k] + m.c_g[k] + m.c_u[k]

    m.balance = pyo.Constraint(
        m.K,
        rule=lambda m, k: (
            m.pv[k] - m.q[k] + m.g[k] + m.p[k] + m.d[k]
            == m.lc[k] + m.ln[k] - m.r[k] - m.x[k] + charge(m, k) + m.w[k]
        ),
    )
    m.start_energy = pyo.Constraint(expr=m.e[0] == m.e0)
    m.battery = pyo.Constraint(
        m.K, rule=lambda m, k: m.e[k + 1] == m.e[k] + eta_c * charge(m, k) - m.d[k] / eta_d
    )
    m.grid_limit = pyo.Constraint(m.K, rule=lambda m, k: m.g[k] <= plant.grid_limit_kw * m.pi[k])
    m.gen_min = pyo.Constraint(m.K, rule=lambda m, k: m.p[k] >= plant.gen_min_kw * m.u[k])
    m.gen_max = pyo.Constraint(m.K, rule=lambda m, k: m.p[k] <= plant.gen_rated_kw * m.u[k])
    m.starts = pyo.Constraint(
        m.K, rule=lambda m, k: m.s[k] >= m.u[k] - (m.u[k - 1] if k > 0 else m.u_prev)
    )
    m.charge_max = pyo.Constraint(m.K, rule=lambda m, k: charge(m, k) <= plant.max_charge_kw)
    m.ac_charge_max = pyo.Constraint(
        m.K, rule=lambda m, k: m.c_g[k] + m.c_u[k] <= plant.max_ac_charge_kw
    )
    m.discharge_max = pyo.Constraint(m.K, rule=lambda m, k: m.d[k] <= plant.max_discharge_kw)
    m.curtail_max = pyo.Constraint(m.K, rule=lambda m, k: m.q[k] <= m.pv[k])
    m.pv_charge_max = pyo.Constraint(m.K, rule=lambda m, k: m.c_pv[k] <= m.pv[k] - m.q[k])
    m.grid_charge_max = pyo.Constraint(m.K, rule=lambda m, k: m.c_g[k] <= m.g[k])
    m.gen_use_max = pyo.Constraint(m.K, rule=lambda m, k: m.c_u[k] + m.w[k] <= m.p[k])
    m.shed_max = pyo.Constraint(m.K, rule=lambda m, k: m.r[k] <= m.ln[k])
    m.unmet_max = pyo.Constraint(m.K, rule=lambda m, k: m.x[k] <= m.lc[k])
    m.reserve = pyo.Constraint(m.K, rule=lambda m, k: m.e[k + 1] >= plant.e_min + m.res[k] - m.z[k])


def objective(m, plant, prices, weights):
    """Operating cost + penalties over the horizon, minus the value of the energy left."""
    fuel_l = sum(
        plant.fuel_f0_l_per_h_per_kw * plant.gen_rated_kw * m.u[k]
        + plant.fuel_f1_l_per_kwh * m.p[k]
        for k in m.K
    )
    per_step = sum(
        prices.grid_ngn_per_kwh * m.g[k]
        + prices.gen_start_ngn * m.s[k]
        + prices.battery_wear_ngn_per_kwh * m.d[k]
        + prices.voll_critical_ngn_per_kwh * m.x[k]
        + prices.voll_noncritical_ngn_per_kwh * m.r[k]
        + weights.reserve_penalty_ngn_per_kwh * m.z[k]
        for k in m.K
    )
    terminal = weights.terminal_factor * prices.grid_ngn_per_kwh * m.e[len(m.K)]
    return prices.petrol_ngn_per_l * fuel_l + per_step - terminal


def set_horizon(m, data, energy_kwh, gen_was_on, reserve):
    """Write this hour's horizon values into the model's mutable parameters."""
    for k in m.K:
        m.pv[k] = float(data.pv_kw[k])
        m.lc[k] = float(data.load_critical_kw[k])
        m.ln[k] = float(data.load_noncritical_kw[k])
        m.pi[k] = float(data.p_grid_on[k])
        m.res[k] = float(reserve[k])
    # Clip to the bounds: float noise (e.g. 1e-16 below SOC min) must not make the
    # problem infeasible.
    m.e0 = min(max(float(energy_kwh), m.e[0].lb), m.e[0].ub)
    m.u_prev = float(gen_was_on)


def make_solver():
    """HiGHS through Pyomo's appsi interface with the settings of config.MPC['solver']."""
    opts = config.MPC["solver"]
    solver = Highs()
    solver.config.time_limit = opts["time_limit_s"]
    solver.config.mip_gap = opts["mip_rel_gap"]
    solver.config.load_solution = False  # load only if a feasible solution exists
    solver.highs_options = {"threads": opts["threads"]}
    return solver


def solve(m, solver):
    """Solve; load the best feasible solution if there is one. Returns a status dict."""
    start = time.perf_counter()
    try:
        res = solver.solve(m)
        ok = res.best_feasible_objective is not None
        if ok:
            res.solution_loader.load_vars()
        status = res.termination_condition.name
        objective, bound = res.best_feasible_objective, res.best_objective_bound
    except Exception as err:  # a solver crash must not stop the simulation
        ok, status, objective, bound = False, f"error: {type(err).__name__}", None, None
    return {
        "ok": ok,
        "status": status,
        "optimal": ok and status == TerminationCondition.optimal.name,
        "objective": objective,
        "gap": relative_gap(objective, bound),
        "solve_s": time.perf_counter() - start,
    }


def relative_gap(objective, bound):
    """MIP gap |objective - bound| / |objective| (HiGHS definition); NaN if unknown."""
    if objective is None or bound is None or not math.isfinite(bound) or objective == 0:
        return math.nan
    return abs(objective - bound) / abs(objective)


def plan_frame(m):
    """The solved plan as a table, one row per step (for tests and the DSS view)."""
    names = ["q", "g", "p", "d", "c_pv", "c_g", "c_u", "w", "r", "x", "z", "u", "s"]
    plan = pd.DataFrame({n: [pyo.value(getattr(m, n)[k]) for k in m.K] for n in names})
    plan["e_end"] = [pyo.value(m.e[k + 1]) for k in m.K]
    for n in ("pv", "lc", "ln", "pi", "res"):
        plan[n] = [pyo.value(getattr(m, n)[k]) for k in m.K]
    return plan


def first_hour_setpoints(m, grid_on):
    """Turn step 0 of the solved plan into simulator Setpoints (brief 6.4: apply hour 1).

    The grid import cap is the planned grid import g[0]; the battery then covers the
    load that the capped grid does not (simulator steps 2-4).
    """
    v = {n: max(0.0, pyo.value(getattr(m, n)[0])) for n in ("g", "c_g", "c_u", "r", "u")}
    return Setpoints(
        gen_on=v["u"] > 0.5,
        grid_charge_kw=v["c_g"],
        gen_charge_kw=v["c_u"],
        charge_soc_target=config.BATTERY["soc_max"],
        shed_noncritical_kw=v["r"],
        grid_import_max_kw=v["g"] if grid_on else math.inf,
    )


# ---------------------------------------------------------------------------
# The controller
# ---------------------------------------------------------------------------
class MPCController:
    """Rolling-horizon MPC. `horizon_source(obs)` returns the HorizonData to plan with.

    If a solve gives no feasible solution, the hour falls back to RB-LF; every solve
    (and every fallback) is recorded in self.log.
    """

    def __init__(self, name, plant, prices, weights, horizon_source):
        self.name = name
        self.plant = plant
        self.prices = prices
        self.weights = weights
        self.horizon_source = horizon_source
        self.fallback = LoadFollowing()
        self.models = {}  # horizon length -> (model, solver); shorter at the end of a year
        self.log = []

    def model_for(self, steps):
        if steps not in self.models:
            model = build_model(self.plant, self.prices, self.weights, steps)
            self.models[steps] = (model, make_solver())
        return self.models[steps]

    def plan(self, obs: Observation):
        """Solve for this hour. Returns (model, solve status)."""
        data = self.horizon_source(obs)
        model, solver = self.model_for(data.steps)
        reserve = reserve_kwh(
            data.load_critical_kw,
            data.p_grid_on,
            self.weights.reserve_hours,
            self.plant.eta_discharge,
            self.plant.e_max - self.plant.e_min,
        )
        energy = obs.soc * self.plant.battery_kwh
        set_horizon(model, data, energy, obs.gen_was_on, reserve)
        return model, solve(model, solver)

    def decide(self, obs: Observation) -> Setpoints:
        model, status = self.plan(obs)
        fallback = not status["ok"]
        self.log.append({"time": obs.time, **status, "fallback": int(fallback)})
        if fallback:
            return self.fallback.decide(obs)
        return first_hour_setpoints(model, obs.grid_on)

    def log_frame(self):
        return pd.DataFrame(self.log).set_index("time")


# ---------------------------------------------------------------------------
# Where the horizon values come from
# ---------------------------------------------------------------------------
def observed_hour(obs):
    """Hour 0 of every horizon: the values measured now (grid state as 0/1)."""
    return obs.pv_kw, obs.load_critical_kw, obs.load_noncritical_kw, float(obs.grid_on)


def horizon_from(obs, future):
    """HorizonData from the observed hour 0 and a dict of future arrays (hours 1 ..)."""
    pv0, lc0, ln0, pi0 = observed_hour(obs)
    return HorizonData(
        pv_kw=np.concatenate([[pv0], future["pv_kw"]]),
        load_critical_kw=np.concatenate([[lc0], future["load_critical_kw"]]),
        load_noncritical_kw=np.concatenate([[ln0], future["load_noncritical_kw"]]),
        p_grid_on=np.concatenate([[pi0], future["p_grid_on"]]),
    )


class PerfectForesight:
    """MPC-PF horizon: the actual future PV, load and grid (pi = actual 0/1), 48 h.

    The horizon stops at the end of the simulated period (no data from the next year).
    """

    def __init__(self, inputs, hours=None):
        self.hours = config.MPC["pf_horizon_h"] if hours is None else hours
        self.values = {
            "pv_kw": inputs["pv_kw"].to_numpy(float),
            "load_critical_kw": inputs["load_critical_kw"].to_numpy(float),
            "load_noncritical_kw": inputs["load_noncritical_kw"].to_numpy(float),
            "p_grid_on": inputs["grid_on"].to_numpy(float),
        }

    def __call__(self, obs):
        k = obs.step
        end = min(k + self.hours, len(self.values["pv_kw"]))
        return horizon_from(obs, {n: v[k + 1 : end] for n, v in self.values.items()})


def issue_plan(all_inputs, period_index, horizon):
    """For every hour of the period: the row of `all_inputs` where its forecast is issued,
    and how many hours old that forecast is.

    The age is 0 except for the last hours of the data set, where no new forecast can be
    issued (it needs the 24 h after the issue hour to exist); there the last forecast that
    could be issued is reused for its remaining hours.
    """
    positions = all_inputs.index.get_indexer(period_index)
    last_ok = len(all_inputs) - 1 - horizon  # last issue with 24 targets in the data
    issue_pos = np.minimum(positions, last_ok)
    return issue_pos, positions - issue_pos


def cut_forecast(full, age, hours_left, horizon):
    """The part of a 24-lead forecast that covers hours 1, 2, ... of the current horizon.

    full: name -> array of the 24 leads. age: hours since the forecast was issued.
    hours_left: hours of the simulated period after the current one.
    """
    n = min(horizon - age, hours_left)
    return {name: values[age : age + n] for name, values in full.items()}


class ForecastHorizon:
    """MPC-F horizon: hour 0 measured, hours 1 .. 24 from the milestone-3 forecaster.

    The forecasts for every hour of the period are made up front with the batch method
    `predict_matrix` (the milestone-3 test checks it gives the same numbers as the hourly
    `forecast()` call, which only sees data up to the issue hour). Near the end of the
    period the horizon stops at the period end; at the very end of the data the last
    forecast that could be issued is reused (see issue_plan).
    """

    def __init__(self, forecaster, all_inputs, period_index):
        self.horizon = config.FORECAST["horizon_h"]
        self.issue_pos, self.offset = issue_plan(all_inputs, period_index, self.horizon)
        unique = np.unique(self.issue_pos)
        matrices = forecaster.predict_matrix(all_inputs, unique)
        row = {p: i for i, p in enumerate(unique)}
        self.rows = np.array([row[p] for p in self.issue_pos])
        # name -> (unique issues x 24 leads)
        self.matrices = {name: matrices[name] for name in FORECAST_COLUMNS}
        self.period_len = len(period_index)

    def __call__(self, obs):
        k = obs.step
        full = {name: m[self.rows[k]] for name, m in self.matrices.items()}
        hours_left = self.period_len - 1 - k
        return horizon_from(obs, cut_forecast(full, self.offset[k], hours_left, self.horizon))


class LiveForecastHorizon:
    """MPC-F horizon made the way an edge device would make it (milestone 6).

    Every hour one call of the hourly forecaster API, `forecaster.forecast(inputs, t)`,
    which only sees data up to the issue hour t. It gives the same forecasts as
    ForecastHorizon (milestone-3 test), so the same decisions; it exists so that the edge
    benchmark can time forecast inference hour by hour. forecast_s holds one wall time
    (seconds) per call.
    """

    def __init__(self, forecaster, all_inputs, period_index):
        self.forecaster = forecaster
        self.all_inputs = all_inputs
        self.horizon = config.FORECAST["horizon_h"]
        self.issue_pos, self.offset = issue_plan(all_inputs, period_index, self.horizon)
        self.period_len = len(period_index)
        self.forecast_s = []

    def __call__(self, obs):
        k = obs.step
        issue_time = self.all_inputs.index[self.issue_pos[k]]
        start = time.perf_counter()
        f = self.forecaster.forecast(self.all_inputs, issue_time)
        self.forecast_s.append(time.perf_counter() - start)
        full = {name: getattr(f, name) for name in FORECAST_COLUMNS}
        hours_left = self.period_len - 1 - k
        return horizon_from(obs, cut_forecast(full, self.offset[k], hours_left, self.horizon))
