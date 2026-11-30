"""The decision-support page (brief, section 6.8; figure F6), a local Streamlit app.

Run from the project root:
    python -m streamlit run src/dss_app.py

The owner picks a scenario, a day and an hour of the 2025 test year, can change the
battery state of charge and can mark each load group critical or not. The page then
calls the real forecaster and MPC (src/dss.py) and shows the next-24 h plan.
Everything shown is simulated: the shop, its data and the outages are synthetic.
"""

import datetime as dt

import pandas as pd
import streamlit as st

from src import config, dss
from src.experiments import forecast_stage
from src.figures import dss_schedule_figure
from src.forecasting import load_forecaster
from src.inputs import load_scenario
from src.simulator import reference_plant

DSS = config.DSS
GROUP_LABELS = {
    "refrigeration": "Freezers and display cooler",
    "other": "Lights, fan, phone charging, POS/router, security light",
}
SCHEDULE_LABELS = {
    "pv_kw": "solar used (kW)",
    "grid_kw": "grid (kW)",
    "battery_discharge_kw": "battery out (kW)",
    "battery_charge_kw": "battery in (kW)",
    "generator_kw": "generator (kW)",
    "shed_noncritical_kw": "switched off (kW)",
    "p_grid_on": "P(grid on)",
    "soc_end": "SOC at end",
}


@st.cache_resource
def cached_inputs(scenario):
    """All years of the scenario's hourly inputs (read once per scenario)."""
    return load_scenario(scenario)


@st.cache_resource
def cached_forecaster(scenario, year):
    """The saved forecaster allowed for that year (2025: fitted on 2021-2024)."""
    return load_forecaster(scenario, forecast_stage(year))


def choose_hour():
    """Scenario, day and hour controls. Returns (scenario, timestamp)."""
    default = pd.Timestamp(DSS["default_time"])
    scenarios = list(config.SCENARIOS)
    year = config.TEST_YEAR
    c1, c2, c3 = st.columns([2, 2, 1])
    scenario = c1.selectbox("Scenario", scenarios, index=scenarios.index(DSS["default_scenario"]))
    day = c2.date_input(
        "Day",
        value=default.date(),
        min_value=dt.date(year, 1, 1),
        max_value=dt.date(year, 12, 31),
    )
    hour = c3.selectbox("Hour", list(range(24)), index=default.hour, format_func="{:02d}:00".format)
    return scenario, pd.Timestamp(day).replace(hour=hour).tz_localize(config.TIMEZONE)


def choose_state(scenario, time):
    """Battery SOC slider (starts at the simulated SOC) and the load-class checkboxes."""
    state = dss.shop_state(scenario, time)
    c1, c2 = st.columns([1, 2])
    soc_pct = c1.slider(
        "Battery now (%)",
        min_value=int(100 * config.BATTERY["soc_min"]),
        max_value=int(100 * config.BATTERY["soc_max"]),
        value=int(round(100 * state.soc)),
        help=f"Starts at the value from the {state.source}.",
    )
    c2.markdown("**Critical loads** (must not be switched off)")
    critical = [
        group
        for group, label in GROUP_LABELS.items()
        if c2.checkbox(label, value=group in DSS["critical_groups"], key=group)
    ]
    soc = None if soc_pct == int(round(100 * state.soc)) else soc_pct / 100
    return soc, critical


def show_summary(rec):
    """Expected cost, what to do now and the warnings."""
    s, cost = rec.schedule, rec.cost
    c = st.columns(3)
    c[0].metric("Expected cost, next 24 h", f"NGN {cost['total_ngn']:,.0f}")
    c[1].metric("Generator", f"{int(s['generator_on'].sum())} h, {cost['fuel_l']:.2f} L")
    c[2].metric("Switched off", f"{s['shed_noncritical_kw'].sum():.2f} kWh")
    st.caption(
        f"Of the expected cost: grid NGN {cost['grid_ngn']:,.0f}, petrol "
        f"NGN {cost['fuel_ngn']:,.0f}, battery wear NGN {cost['wear_ngn']:,.0f}."
    )
    st.info(dss.first_hour_text(s))
    for text in rec.warnings:
        st.warning(text)
    if not rec.warnings:
        st.success("Critical load is covered in every hour of the plan.")


def show_schedule(rec):
    """The 24 h chart and, folded away, the hour-by-hour table."""
    plant = reference_plant()
    st.pyplot(dss_schedule_figure(rec.schedule, plant.soc_min))
    with st.expander("Hour-by-hour plan"):
        table = rec.schedule[list(SCHEDULE_LABELS)].rename(columns=SCHEDULE_LABELS)
        table.index = table.index.strftime("%a %H:%M")
        st.dataframe(table.style.format("{:.2f}"))


def main():
    st.set_page_config(page_title="Shop energy plan", layout="wide")
    # Less empty space above and below the content (it ends up in the F6 screenshot).
    st.html("<style>.block-container {padding-top: 3.5rem; padding-bottom: 1rem;}</style>")
    st.markdown("### Shop energy plan: the next 24 hours")
    st.caption(
        "Simulated provision store (PV, battery, grid, petrol generator). The plan comes "
        "from the forecast-driven MPC (MPC-F) of this study. All values are simulated."
    )
    scenario, time = choose_hour()
    soc, critical = choose_state(scenario, time)
    rec = dss.recommend(
        scenario,
        time,
        critical_groups=critical,
        soc=soc,
        inputs=cached_inputs(scenario),
        forecaster=cached_forecaster(scenario, time.year),
    )
    if not rec.solver["ok"]:
        for text in rec.warnings:
            st.error(text)
        return
    show_summary(rec)
    show_schedule(rec)
    st.caption(
        f"Plan solved by HiGHS in {1000 * rec.solver['solve_s']:.0f} ms "
        f"({rec.solver['status']}). Battery state from the {rec.state.source}. "
        "Grid values after the current hour are expected values (forecast chance of "
        "supply). Cost = grid + petrol + battery wear."
    )


if __name__ == "__main__":  # Streamlit runs the file as __main__
    main()
