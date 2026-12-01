"""Rule-based baselines (brief, section 6.2): typical hybrid-inverter installer settings.

The rules react only to what the inverter sees now (grid state, SOC, PV and load this
hour, and whether the generator was running). They use no forecasts.

RB-LF (load following)
- Grid on: the grid charges the battery towards 100 %. Generator off.
- Grid off, generator off: start the generator when SOC <= 30 %.
- Grid off, generator running: keep it running until PV covers the load.
- When running, the generator serves the load only (no battery charging).

RB-CC (cycle charging)
- Grid on: same as RB-LF.
- Grid off: same start trigger (SOC <= 30 %).
- When running, the generator runs at rated output; what the load does not use charges
  the battery. It stops once SOC >= 80 % (or when the grid returns).

RB-SBU (solar/battery first; the inverter's own "SBU priority" mode, milestone 9)
- Grid on: PV and the battery serve the load; the grid takes over when SOC falls to 50 %
  and hands back once PV has recharged the battery to 95 %. The grid never charges it.
- Grid off: same as RB-LF.

Thresholds are in config.RULES and config.SBU.
"""

from src import config
from src.simulator import Observation, Setpoints


def grid_charging_setpoints():
    """Grid on: charge the battery from the grid as fast as allowed, towards the target."""
    return Setpoints(
        grid_charge_kw=config.INVERTER["max_ac_charge_kw"],
        charge_soc_target=config.RULES["grid_charge_target_soc"],
    )


class LoadFollowing:
    """RB-LF: the generator follows the load and never charges the battery."""

    name = "RB-LF"

    def decide(self, obs: Observation) -> Setpoints:
        if obs.grid_on:
            return grid_charging_setpoints()
        if obs.gen_was_on:
            keep_running = obs.pv_kw < obs.load_kw  # stop once PV covers the load
            return Setpoints(gen_on=keep_running)
        start = obs.soc <= config.RULES["gen_start_soc"]
        return Setpoints(gen_on=start)


class CycleCharging:
    """RB-CC: once started, the generator runs at rated output and charges to 80 %."""

    name = "RB-CC"

    def decide(self, obs: Observation) -> Setpoints:
        if obs.grid_on:
            return grid_charging_setpoints()
        stop_soc = config.RULES["cc_stop_soc"]
        if obs.gen_was_on:
            run = obs.soc < stop_soc - config.SIMULATION["soc_tolerance"]
        else:
            run = obs.soc <= config.RULES["gen_start_soc"]
        if not run:
            return Setpoints()
        return Setpoints(
            gen_on=True,
            gen_charge_kw=config.GENERATOR["rated_kw"],  # all spare output to the battery
            charge_soc_target=stop_soc,
        )


class SolarBatteryFirst:
    """RB-SBU: the inverter's "SBU priority" mode (config.SBU, Growatt manual).

    Battery mode: PV, then the battery, serve the load; the grid only covers what the
    battery cannot (its power limit). When SOC falls to the back-to-grid point the
    inverter switches to the grid, and it returns to battery mode only once PV has
    recharged the battery to the back-to-battery point. The grid never charges the
    battery. Grid off: the battery, then RB-LF's generator rule.

    The inverter switches the moment SOC crosses the point; with hourly steps this is
    copied by letting the battery cover the load only down to that point within the
    hour (grid import cap), so it does not overshoot by up to an hour of load.
    """

    name = "RB-SBU"

    def __init__(self, plant, back_to_grid_soc=None, grid_charging=None):
        """back_to_grid_soc (program 12) and grid_charging (program 14: False = "Only
        Solar", True = "Solar first"); defaults from config.SBU. Only the 2024 check in
        run_baselines changes them."""
        self.plant = plant
        sbu = config.SBU
        self.back_to_grid_soc = (
            sbu["back_to_grid_soc"] if back_to_grid_soc is None else back_to_grid_soc
        )
        self.grid_charging = sbu["grid_charging"] if grid_charging is None else grid_charging
        self.on_battery = True  # starts in battery mode; first decide() checks the SOC
        self.generator_rule = LoadFollowing()

    def decide(self, obs: Observation) -> Setpoints:
        sbu = config.SBU
        tol = config.SIMULATION["soc_tolerance"]
        if self.on_battery and obs.soc <= self.back_to_grid_soc + tol:
            self.on_battery = False
        elif not self.on_battery and obs.soc >= sbu["back_to_battery_soc"] - tol:
            self.on_battery = True
        if not obs.grid_on:
            return self.generator_rule.decide(obs)
        if not self.on_battery:
            if self.grid_charging and obs.pv_kw <= 0:  # "Solar first": grid charges at night
                return Setpoints(grid_charge_kw=config.INVERTER["max_ac_charge_kw"])
            return Setpoints()  # grid serves the load; only PV charges the battery
        p = self.plant
        usable_kwh = max(0.0, (obs.soc - self.back_to_grid_soc) * p.battery_kwh)
        battery_kw = min(p.max_discharge_kw, usable_kwh * p.eta_discharge)
        net_load = max(0.0, obs.load_kw - obs.pv_kw)
        return Setpoints(grid_import_max_kw=max(0.0, net_load - battery_kw))


STRATEGIES = {"RB-LF": LoadFollowing, "RB-CC": CycleCharging, "RB-SBU": SolarBatteryFirst}


def make_rule(strategy, plant):
    """A fresh rule controller. RB-SBU needs the plant (battery size and efficiency)."""
    cls = STRATEGIES[strategy]
    return cls(plant) if cls is SolarBatteryFirst else cls()
