"""Annual metrics of one simulated run (brief, section 8). Used by every milestone.

Input: the hourly DataFrame from simulator.run(), the Plant and the scenario Prices.
"Cost" means operating cost = grid + fuel + battery wear. Penalties (unmet load, shed
load, generator starts) are reported separately and are not part of the cost.
"""

import numpy as np
import pandas as pd

from src import config


def cost_terms(hourly, prices):
    """Annual operating cost and penalty terms, NGN."""
    grid_kwh = hourly["grid_to_load_kw"].sum() + hourly["grid_to_batt_kw"].sum()
    return {
        "cost_grid_ngn": grid_kwh * prices.grid_ngn_per_kwh,
        "cost_fuel_ngn": hourly["fuel_l"].sum() * prices.petrol_ngn_per_l,
        "cost_wear_ngn": hourly["batt_discharge_kw"].sum() * prices.battery_wear_ngn_per_kwh,
        "penalty_start_ngn": hourly["gen_start"].sum() * prices.gen_start_ngn,
        "penalty_unmet_critical_ngn": hourly["unmet_critical_kw"].sum()
        * prices.voll_critical_ngn_per_kwh,
        "penalty_shed_ngn": hourly["shed_noncritical_kw"].sum()
        * prices.voll_noncritical_ngn_per_kwh,
    }


def generator_terms(hourly, plant, prices):
    """Generator run hours, starts, fuel, loading and CO2."""
    on = hourly["gen_on"] == 1
    loading = hourly.loc[on, "gen_kw"] / plant.gen_rated_kw
    litres = hourly["fuel_l"].sum()
    low_load = loading < config.METRICS["gen_low_load_fraction"]
    return {
        "gen_hours": int(on.sum()),
        "gen_starts": int(hourly["gen_start"].sum()),
        "gen_fallback_hours": int(hourly["gen_fallback"].sum()),
        "fuel_l": litres,
        "gen_kwh": hourly["gen_kw"].sum(),
        "gen_dump_kwh": hourly["gen_dump_kw"].sum(),
        "gen_avg_loading_pct": 100 * loading.mean() if on.any() else np.nan,
        "gen_low_load_hours_pct": 100 * float(low_load.mean()) if on.any() else np.nan,
        "co2_kg": litres * prices.co2_kg_per_l,
    }


def energy_terms(hourly, plant):
    """Load served and unmet, grid energy, battery use and renewable fraction."""
    load = hourly["load_critical_kw"] + hourly["load_noncritical_kw"]
    throughput = hourly["batt_discharge_kw"].sum()
    usable_kwh = plant.e_max - plant.e_min
    pv_used = hourly["pv_kw"].sum() - hourly["pv_curtailed_kw"].sum()
    return {
        "load_kwh": load.sum(),
        "unmet_critical_kwh": hourly["unmet_critical_kw"].sum(),
        "unmet_critical_hours": int((hourly["unmet_critical_kw"] > 0).sum()),
        "shed_noncritical_kwh": hourly["shed_noncritical_kw"].sum(),
        "grid_kwh": hourly["grid_to_load_kw"].sum() + hourly["grid_to_batt_kw"].sum(),
        "battery_throughput_kwh": throughput,
        "battery_efc": throughput / usable_kwh,
        "pv_kwh": hourly["pv_kw"].sum(),
        "pv_curtailed_kwh": hourly["pv_curtailed_kw"].sum(),
        "renewable_fraction": pv_used / load.sum(),
    }


def check_terms(hourly, plant):
    """Numbers that show the run was physically valid."""
    soc = hourly["energy_end_kwh"] / plant.battery_kwh
    return {
        "max_abs_balance_residual_kwh": float(np.abs(hourly["balance_residual_kw"]).max()),
        "soc_min_seen": float(soc.min()),
        "soc_max_seen": float(soc.max()),
    }


def annual_metrics(hourly, plant, prices):
    """All section-8 metrics of one run except savings (see add_savings)."""
    costs = cost_terms(hourly, prices)
    total = costs["cost_grid_ngn"] + costs["cost_fuel_ngn"] + costs["cost_wear_ngn"]
    return {
        "cost_total_ngn": total,
        **costs,
        **generator_terms(hourly, plant, prices),
        **energy_terms(hourly, plant),
        **check_terms(hourly, plant),
    }


def saving_pct(cost, reference_cost):
    """Saving relative to a reference, % (positive = cheaper than the reference)."""
    return 100 * (reference_cost - cost) / reference_cost


def add_savings(table, references=("RB-LF", "RB-CC", "RB-SBU"), bound="MPC-PF"):
    """Add saving columns to a (scenario, strategy) table of annual metrics.

    saving_vs_<ref>_pct: % saving of each strategy against each rule-based reference.
    pf_saving_captured_pct: share of the perfect-foresight saving against RB-LF that each
    strategy captures; empty until MPC-PF exists, and empty where MPC-PF is not cheaper
    than RB-LF (then there is no saving to capture).
    """
    table = table.copy()
    cost = table["cost_total_ngn"]
    scenarios = table.index.get_level_values("scenario")
    for ref in references:
        ref_cost = cost.xs(ref, level="strategy").reindex(scenarios).to_numpy()
        col = f"saving_vs_{ref.replace('-', '_').lower()}_pct"
        table[col] = saving_pct(cost.to_numpy(), ref_cost)
    table["pf_saving_captured_pct"] = np.nan
    strategies = table.index.get_level_values("strategy")
    if bound in strategies:
        base = cost.xs("RB-LF", level="strategy").reindex(scenarios).to_numpy()
        pf = cost.xs(bound, level="strategy").reindex(scenarios).to_numpy()
        possible = base - pf
        possible = np.where(possible > 0, possible, np.nan)
        table["pf_saving_captured_pct"] = 100 * (base - cost.to_numpy()) / possible
    return table


def metrics_table(rows):
    """Turn a list of metric dicts (with 'scenario' and 'strategy' keys) into a table."""
    return pd.DataFrame(rows).set_index(["scenario", "strategy"])
