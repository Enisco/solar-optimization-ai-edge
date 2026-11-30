"""Rule-based baselines (brief, section 6.2): typical hybrid-inverter installer settings.

Both rules react only to what the inverter sees now (grid state, SOC, PV and load this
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

Thresholds are in config.RULES.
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


STRATEGIES = {"RB-LF": LoadFollowing, "RB-CC": CycleCharging}
