"""Plant simulator: the "truth" that every control strategy is run through (brief, 6.1).

Each hour a controller looks at an `Observation` (what the inverter can measure now) and
returns `Setpoints` (what it wants this hour). The simulator then applies those setpoints
to the *actual* PV, load and grid state with a fixed priority order:

1. PV serves the load. Spare PV charges the battery; anything left is curtailed
   (no export: Nigerian SMEs have no net metering).
2. The grid, if it is actually on, serves the remaining load and any planned charging,
   up to the controller's grid import cap (default: no cap, only the physical limit).
3. A generator that the controller switched on serves the remaining load and any
   planned charging. It never runs below its minimum load; energy forced out by the
   minimum load that nobody asked for is recorded as "dumped".
4. The battery discharges for any remaining deficit, down to SOC min.
5. Grid backup: if a deficit is still left and the grid is on, the grid covers it up to
   its physical limit, even above the controller's cap (a cap never causes lost load).
6. Fallback rule (any strategy): if a deficit is still left and the generator is off,
   the generator is started this hour.
7. If load still cannot be met: non-critical load is shed first, then the rest is
   recorded as unmet critical load.

Note on steps 3 and 4: the brief lists the battery before the generator. When the
controller has *commanded* the generator on, the generator serves the load first and the
battery only covers what the generator cannot. Otherwise the battery would empty itself
while the generator idles at minimum load, which no inverter in generator mode does. When
the generator is off, the battery comes first, as in the brief.

Note on steps 2 and 5: with the default (no cap) the grid always comes before the
battery, exactly as in the brief, and step 5 never does anything. A controller that
wants to use the battery while the grid is on (the MPC of milestone 4, whose plan has a
free grid import g and discharge d) sets `grid_import_max_kw` to its planned import.

Time step is one hour, so kW and kWh are numerically equal within an hour. The simulator
is written for this hourly step only.
"""

import math
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from src import config


# ---------------------------------------------------------------------------
# Data passed between controller and simulator
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Plant:
    """Fixed technical limits of the shop's system (built from config)."""

    battery_kwh: float
    soc_min: float
    soc_max: float
    max_charge_kw: float
    max_discharge_kw: float
    eta_charge: float
    eta_discharge: float
    max_ac_charge_kw: float
    grid_limit_kw: float
    gen_rated_kw: float
    gen_min_load_fraction: float
    fuel_f0_l_per_h_per_kw: float
    fuel_f1_l_per_kwh: float
    initial_soc: float

    @property
    def e_min(self):
        return self.soc_min * self.battery_kwh

    @property
    def e_max(self):
        return self.soc_max * self.battery_kwh

    @property
    def gen_min_kw(self):
        return self.gen_min_load_fraction * self.gen_rated_kw

    def fuel_l(self, gen_kw):
        """Litres burnt in one hour at output gen_kw (HOMER form; 0 when off)."""
        if gen_kw <= 0:
            return 0.0
        return self.fuel_f0_l_per_h_per_kw * self.gen_rated_kw + self.fuel_f1_l_per_kwh * gen_kw


def reference_plant(battery_kwh=None):
    """The reference system of config (brief, section 5). battery_kwh for sensitivity runs."""
    b, g = config.BATTERY, config.GENERATOR
    f0, f1 = config.fuel_curve()
    return Plant(
        battery_kwh=b["capacity_kwh"] if battery_kwh is None else battery_kwh,
        soc_min=b["soc_min"],
        soc_max=b["soc_max"],
        max_charge_kw=b["max_charge_kw"],
        max_discharge_kw=b["max_discharge_kw"],
        eta_charge=b["eta_charge"],
        eta_discharge=b["eta_discharge"],
        max_ac_charge_kw=config.INVERTER["max_ac_charge_kw"],
        grid_limit_kw=config.GRID["import_limit_kw"],
        gen_rated_kw=g["rated_kw"],
        gen_min_load_fraction=g["min_load_fraction"],
        fuel_f0_l_per_h_per_kw=f0,
        fuel_f1_l_per_kwh=f1,
        initial_soc=b["initial_soc"],
    )


@dataclass(frozen=True)
class Observation:
    """What the controller can see at the start of hour `step`.

    PV and load are the *actual* values of this hour, and grid_on is the actual grid
    state. This is a perfect "nowcast" of the hour being decided, as an inverter measures
    it. A forecasting controller (MPC-F, milestone 4) therefore knows hour 0 exactly and
    forecasts only hours 1-24. This is a stated modelling choice, not forecast leakage.
    """

    step: int  # 0, 1, 2, ... within the simulated period
    time: pd.Timestamp  # start of the hour, local time
    grid_on: bool  # grid state now
    soc: float  # battery state of charge now (0-1)
    pv_kw: float  # PV output now (measured by the inverter)
    load_critical_kw: float
    load_noncritical_kw: float
    gen_was_on: bool  # was the generator running in the previous hour?

    @property
    def load_kw(self):
        return self.load_critical_kw + self.load_noncritical_kw


@dataclass(frozen=True)
class Setpoints:
    """What a controller asks for in one hour. Defaults mean "do nothing special".

    The simulator caps every request at what is physically possible this hour.
    """

    gen_on: bool = False  # switch the generator on this hour
    grid_charge_kw: float = 0.0  # battery charging from the grid, if the grid is on
    gen_charge_kw: float = 0.0  # battery charging from the generator, if it is on
    charge_soc_target: float = 1.0  # grid/generator charging stops at this SOC
    shed_noncritical_kw: float = 0.0  # non-critical load dropped on purpose
    # Most the controller wants to import from the grid this hour (load + charging).
    # Default: no cap. Lets a controller use the battery while the grid is on.
    grid_import_max_kw: float = math.inf


class Controller(Protocol):
    """Anything with a name and a decide(observation) -> Setpoints method."""

    name: str

    def decide(self, obs: Observation) -> Setpoints: ...


# ---------------------------------------------------------------------------
# One hour
# ---------------------------------------------------------------------------
def _charge_room_kw(plant, energy_kwh, soc_target):
    """Charging input (kW at the AC/DC bus) the battery can take before reaching soc_target."""
    target_kwh = min(soc_target, plant.soc_max) * plant.battery_kwh
    return max(0.0, target_kwh - energy_kwh) / plant.eta_charge


def _discharge_room_kw(plant, energy_kwh):
    """Power the battery can deliver this hour without going below SOC min."""
    return min(plant.max_discharge_kw, max(0.0, energy_kwh - plant.e_min) * plant.eta_discharge)


def simulate_hour(plant, sp, energy_kwh, pv_kw, load_c_kw, load_n_kw, grid_on):
    """Apply setpoints `sp` to one hour of actual conditions. Returns a dict of flows (kWh).

    energy_kwh is the energy stored in the battery at the start of the hour.
    """
    tol = config.SIMULATION["deficit_tolerance_kw"]
    planned_shed = min(max(sp.shed_noncritical_kw, 0.0), load_n_kw)
    deficit = load_c_kw + load_n_kw - planned_shed

    # 1. PV serves the load; spare PV charges the battery (up to SOC max); rest curtailed.
    pv_to_load = min(pv_kw, deficit)
    deficit -= pv_to_load
    charge_left = min(plant.max_charge_kw, _charge_room_kw(plant, energy_kwh, plant.soc_max))
    pv_to_batt = min(pv_kw - pv_to_load, charge_left)
    charge_left -= pv_to_batt
    curtailed = pv_kw - pv_to_load - pv_to_batt
    # Room for AC (grid/generator) charging: inverter limit and the controller's SOC target.
    stored_after_pv = energy_kwh + plant.eta_charge * pv_to_batt
    ac_left = min(
        charge_left,
        plant.max_ac_charge_kw,
        _charge_room_kw(plant, stored_after_pv, sp.charge_soc_target),
    )

    # 2. Grid, if actually on: load first, then planned charging, within the cap.
    grid_to_load = grid_to_batt = 0.0
    if grid_on:
        grid_cap = min(plant.grid_limit_kw, max(sp.grid_import_max_kw, 0.0))
        grid_to_load = min(deficit, grid_cap)
        deficit -= grid_to_load
        room = grid_cap - grid_to_load
        grid_to_batt = min(max(sp.grid_charge_kw, 0.0), room, ac_left)
        ac_left -= grid_to_batt

    # 3. Generator commanded on: load first, then planned charging; never below min load.
    gen_to_load = gen_to_batt = gen_out = 0.0
    if sp.gen_on:
        gen_to_load = min(deficit, plant.gen_rated_kw)
        deficit -= gen_to_load
        room = plant.gen_rated_kw - gen_to_load
        gen_to_batt = min(max(sp.gen_charge_kw, 0.0), room, ac_left)
        gen_out = max(gen_to_load + gen_to_batt, plant.gen_min_kw)

    # 4. Battery covers what is left, down to SOC min.
    batt_out = min(deficit, _discharge_room_kw(plant, energy_kwh))
    deficit -= batt_out

    # 5. Grid backup: the cap is only a wish; the grid covers what the battery could not.
    grid_backup = 0.0
    if grid_on and deficit > tol:
        grid_backup = min(deficit, plant.grid_limit_kw - grid_to_load - grid_to_batt)
        grid_to_load += grid_backup
        deficit -= grid_backup

    # 6. Fallback: a deficit is left and the generator is off, so start it.
    fallback = (not sp.gen_on) and deficit > tol
    if fallback:
        gen_to_load = min(deficit, plant.gen_rated_kw)
        deficit -= gen_to_load
        gen_out = max(gen_to_load, plant.gen_min_kw)

    # 7. Still short: shed non-critical first, then record unmet critical load.
    forced_shed = min(max(deficit, 0.0), load_n_kw - planned_shed)
    deficit -= forced_shed
    # A leftover below the tolerance is floating-point noise (e.g. a battery planned down
    # to exactly SOC min), not lost load; it stays in the balance residual (< 1e-6).
    unmet_critical = deficit if deficit > tol else 0.0

    charge = pv_to_batt + grid_to_batt + gen_to_batt
    energy_end = energy_kwh + plant.eta_charge * charge - batt_out / plant.eta_discharge
    gen_dump = gen_out - gen_to_load - gen_to_batt
    shed = planned_shed + forced_shed
    supply = pv_kw + grid_to_load + grid_to_batt + gen_out + batt_out
    use = (load_c_kw + load_n_kw - shed - unmet_critical) + charge + curtailed + gen_dump
    return {
        "pv_kw": pv_kw,
        "load_critical_kw": load_c_kw,
        "load_noncritical_kw": load_n_kw,
        "grid_on": int(grid_on),
        "pv_to_load_kw": pv_to_load,
        "pv_to_batt_kw": pv_to_batt,
        "pv_curtailed_kw": curtailed,
        "grid_to_load_kw": grid_to_load,
        "grid_to_batt_kw": grid_to_batt,
        "grid_backup_kw": grid_backup,
        "gen_on": int(gen_out > 0),
        "gen_fallback": int(fallback),
        "gen_kw": gen_out,
        "gen_to_load_kw": gen_to_load,
        "gen_to_batt_kw": gen_to_batt,
        "gen_dump_kw": gen_dump,
        "fuel_l": plant.fuel_l(gen_out),
        "batt_charge_kw": charge,
        "batt_discharge_kw": batt_out,
        "shed_noncritical_kw": shed,
        "shed_planned_kw": planned_shed,
        "unmet_critical_kw": unmet_critical,
        "energy_start_kwh": energy_kwh,
        "energy_end_kwh": energy_end,
        "balance_residual_kw": supply - use,
    }


# ---------------------------------------------------------------------------
# A whole period
# ---------------------------------------------------------------------------
def run(plant, controller, inputs):
    """Run `controller` through the plant for every hour of `inputs`. Returns hourly flows.

    inputs: DataFrame with pv_kw, load_critical_kw, load_noncritical_kw, grid_on.
    The output also has soc (start of hour), gen_start (1 when the generator was
    switched on this hour) and the setpoints the controller asked for.
    """
    pv = inputs["pv_kw"].to_numpy(float)
    lc = inputs["load_critical_kw"].to_numpy(float)
    ln = inputs["load_noncritical_kw"].to_numpy(float)
    grid = inputs["grid_on"].to_numpy(int).astype(bool)
    energy = plant.initial_soc * plant.battery_kwh
    gen_was_on = False
    rows = []
    for k, t in enumerate(inputs.index):
        soc = energy / plant.battery_kwh
        obs = Observation(k, t, bool(grid[k]), soc, pv[k], lc[k], ln[k], gen_was_on)
        sp = controller.decide(obs)
        row = simulate_hour(plant, sp, energy, pv[k], lc[k], ln[k], grid[k])
        row["soc"] = soc
        row["gen_start"] = int(row["gen_on"] and not gen_was_on)
        row["sp_gen_on"] = int(sp.gen_on)
        row["sp_grid_charge_kw"] = sp.grid_charge_kw
        row["sp_gen_charge_kw"] = sp.gen_charge_kw
        row["sp_grid_import_max_kw"] = sp.grid_import_max_kw
        rows.append(row)
        energy = row["energy_end_kwh"]
        gen_was_on = bool(row["gen_on"])
    return pd.DataFrame(rows, index=inputs.index)


def check_run(plant, hourly):
    """Raise if the energy balance or the SOC bounds are broken in any hour."""
    tol = config.SIMULATION["balance_tolerance_kwh"]
    worst = float(np.abs(hourly["balance_residual_kw"]).max())
    if worst >= tol:
        raise AssertionError(f"energy balance broken: worst residual {worst:.2e} kWh")
    e = hourly["energy_end_kwh"]
    if (e < plant.e_min - tol).any() or (e > plant.e_max + tol).any():
        raise AssertionError("battery energy left its bounds")
