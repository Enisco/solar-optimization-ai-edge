"""Every parameter of the study, in one place, with its source.

Rule: no other module contains magic numbers. Each value has a source (URL or
document) or is labelled ASSUMPTION. Values still being checked are labelled VERIFY.
"""
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths and general settings
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PEOPLESUN_DIR = RAW_DIR / "peoplesun"
WEATHER_CACHE_DIR = RAW_DIR / "nasa_power"
PROCESSED_DIR = ROOT / "data" / "processed"
RESULTS_DIR = ROOT / "results"
FIGURES_DIR = RESULTS_DIR / "figures"

SEED = 42                      # fixed seed for every random draw (brief, section 9)
TIMEZONE = "Africa/Lagos"      # UTC+1, no daylight saving
YEARS = list(range(2021, 2026))
TRAIN_YEARS = [2021, 2022, 2023]   # model fitting while tuning
VALIDATION_YEAR = 2024             # the only year used to choose settings
TEST_YEAR = 2025                   # never used to choose anything
FINAL_TRAIN_YEARS = [2021, 2022, 2023, 2024]  # refit on these before testing on 2025

# ---------------------------------------------------------------------------
# Sites (coordinates of the city centres)
# ---------------------------------------------------------------------------
SITES = {
    "lagos": {"name": "Lagos (Ikeja)", "lat": 6.60, "lon": 3.35},   # Ikeja, Lagos State
    "abuja": {"name": "Abuja (FCT)", "lat": 9.06, "lon": 7.49},     # Abuja city, FCT
}

# ---------------------------------------------------------------------------
# Weather: NASA POWER hourly API
# Source: https://power.larc.nasa.gov/docs/services/api/temporal/hourly/
# Values are hour averages; the time stamp marks the start of the hour (UTC).
# ---------------------------------------------------------------------------
NASA_POWER = {
    "url": "https://power.larc.nasa.gov/api/temporal/hourly/point",
    "community": "RE",
    "parameters": ["ALLSKY_SFC_SW_DWN", "ALLSKY_SFC_SW_DNI", "ALLSKY_SFC_SW_DIFF",
                   "T2M", "WS10M"],
    "fill_value": -999.0,
}

# ---------------------------------------------------------------------------
# PV system (PVWatts-style model in pvlib)
# ---------------------------------------------------------------------------
PV = {
    # Reference size: 4 x 550 W. Brief section 5: typical small-shop kit.
    "kwp": 2.2,
    "kwp_sensitivity": [1.1, 2.2, 3.3],
    "tilt_deg": 10.0,           # brief section 5; low tilt is usual near the equator
    "azimuth_deg": 180.0,       # facing south
    # Temperature coefficient of Pmax, 550 W mono PERC module. VERIFY datasheet.
    "gamma_pdc_per_c": -0.0035,
    # PVWatts default total system losses (soiling, wiring, mismatch, ...), 14.08 %.
    # Source: Dobos (2014), PVWatts Version 5 Manual, NREL/TP-6A20-62641.
    "system_losses_pct": 14.08,
    # PVWatts nominal inverter efficiency. Source: Dobos (2014), as above.
    "inverter_eta_nom": 0.96,
    # Cell temperature: Faiman model with pvlib default coefficients
    # (u0 = 25.0, u1 = 6.84). Source: pvlib.temperature.faiman documentation.
    "faiman_u0": 25.0,
    "faiman_u1": 6.84,
    "albedo": 0.20,             # ASSUMPTION: typical ground reflectance
}

# ---------------------------------------------------------------------------
# PeopleSuN survey (Pelz et al., 2023, Scientific Data 10:273)
# https://doi.org/10.1038/s41597-023-02185-0
# Facts used here are recomputed by src/prepare_peoplesun.py from the raw files.
# ---------------------------------------------------------------------------
PEOPLESUN = {
    "grocery_code": 1,          # q201 option 1 = "Food: Groceries"
    "fct_state": "Federal Capital Territory",
}

# ---------------------------------------------------------------------------
# Shop load model (bottom-up, stochastic, RAMP-style)
# RAMP: Lombardi et al. (2019), Energy 177, 433-444,
# https://doi.org/10.1016/j.energy.2019.04.097
# ---------------------------------------------------------------------------
SHOP = {
    # Opening hours: PeopleSuN grocery shops, medians of q204_1 / q204_2
    # (07:30 and 21:00, recomputed in prepare_peoplesun.py).
    "open_hour": 7.5,
    "close_hour": 21.0,
    # 74 % of grocery shops report trading every day (q202); so the shop opens daily.
    # ASSUMPTION: on Sundays it opens at 12:00 (after church/market hours).
    "sunday_open_hour": 12.0,
    # Day-to-day jitter of opening and closing times, hours (standard deviation).
    "hours_jitter_sd": 0.5,     # ASSUMPTION
}

# Refrigeration (critical load). PeopleSuN records fridge ownership (q403) but no
# usage hours or sizes, so energy comes from datasheets.
REFRIGERATION = {
    # Rated daily energy at the datasheet test ambient (kWh/24 h). VERIFY datasheets.
    "appliances": {
        "chest_freezer": {"count": 2, "rated_kwh_day": 1.15, "setpoint_c": -18.0},
        "display_cooler": {"count": 1, "rated_kwh_day": 1.30, "setpoint_c": 4.0},
    },
    "rated_ambient_c": 25.0,    # VERIFY: test ambient of the datasheet figure
    # Real use (door openings, warm stock, poor ventilation) raises energy above the
    # rated figure. ASSUMPTION; sensitivity 1.2 / 1.5 / 1.8 (brief, section 7).
    "use_factor": 1.5,
    "use_factor_sensitivity": [1.2, 1.5, 1.8],
    # Heat gain is proportional to (ambient - setpoint): energy scales with that gap
    # relative to the rated condition. ASSUMPTION (simple steady-state heat-leak model).
    # Extra load during opening hours from door openings, relative to closed hours.
    "open_hours_factor": 1.25,  # ASSUMPTION
    # Hour-to-hour random variation of compressor energy (std of a multiplicative
    # normal factor). ASSUMPTION.
    "hourly_noise_sd": 0.15,
}

# Non-critical loads of the archetype store.
# Counts and usage hours: PeopleSuN grocery shops that own the appliance (entapps file:
# q402_1 count, q402_2 hours used 05:00-17:00, q402_3 hours used 17:00-05:00; medians,
# recomputed in prepare_peoplesun.py). Radio, TV and laptop are owned by <= 10 % of
# grocery shops and are left out. Wattages are not in the survey: ASSUMPTION.
# Usage is placed inside opening hours, except "closed" hours for the security light.
NONCRITICAL = {
    # 99 % of grocery shops own bulbs; median 2 bulbs, 2 h day / 4 h night. LED 15 W: ASSUMPTION.
    "light_bulb": {"count": 2, "watts": 15.0, "day_h": 2.0, "night_h": 4.0},
    # 41 % own a fan; median 1, 3 h day / 3 h night. The urban archetype is assumed to own
    # one (ASSUMPTION). Standing fan 60 W: ASSUMPTION.
    "fan": {"count": 1, "watts": 60.0, "day_h": 3.0, "night_h": 3.0},
    # 70 % own a phone charger; median 1, 2 h day / 2 h night. 10 W: ASSUMPTION.
    "phone_charger": {"count": 1, "watts": 10.0, "day_h": 2.0, "night_h": 2.0},
    # POS terminal + Wi-Fi router while open. Not in the survey: ASSUMPTION.
    "pos_router": {"count": 1, "watts": 15.0, "day_h": 9.5, "night_h": 4.0},
    # Security light outside while closed. Not in the survey: ASSUMPTION.
    "security_light": {"count": 1, "watts": 20.0, "day_h": 0.0, "night_h": 10.0,
                       "when_closed": True},
}
# Random day-to-day variation of usage hours (std as a fraction of the mean). ASSUMPTION.
NONCRITICAL_HOURS_SD = 0.3
# Fans are used more on hot days: daily fan hours scale by 1 + k*(T_day - T_ref). ASSUMPTION.
FAN_TEMP = {"t_ref_c": 27.0, "k_per_c": 0.10}

# ---------------------------------------------------------------------------
# Grid availability: two-state Markov chain by hour of day x month
# ---------------------------------------------------------------------------
# NERC service-based bands, minimum average daily supply (hours). VERIFY with NERC order.
NERC_BAND_HOURS = {"A": 20, "B": 16, "C": 12, "D": 8, "E": 4}

OUTAGE = {
    # Evening outage factor: hazard of the grid going off between 18:00 and 23:00
    # relative to other hours. ASSUMPTION; sensitivity 1.0 / 1.5 / 2.0.
    "evening_hours": [18, 19, 20, 21, 22, 23],
    "evening_factor": 1.5,
    "evening_factor_sensitivity": [1.0, 1.5, 2.0],
    # Seasonal amplitude: monthly hazard multiplier = 1 + amp * (share_m / mean - 1),
    # where share_m is the PeopleSuN share of grid users naming month m as a worst month
    # (q307_2). Worst: Jul, Aug, Jun; best: Nov, Dec. Amplitude is an ASSUMPTION.
    "seasonal_amplitude": 0.5,
    # Mean outage length multiplier for sensitivity (brief, section 7).
    "duration_multiplier_sensitivity": [0.5, 1.0, 2.0],
}

# ---------------------------------------------------------------------------
# Scenarios (brief, section 3 and 4)
# target_hours: mean grid hours per day over the year.
# mean_outage_h: mean length of one outage.
# ---------------------------------------------------------------------------
SCENARIOS = {
    # Band A: NERC minimum 20 h/day; mean outage 2 h is an ASSUMPTION.
    "lagos_bandA": {"site": "lagos", "band": "A", "target_hours": 20.0, "mean_outage_h": 2.0},
    # Band B: NERC minimum 16 h/day; mean outage 3 h is an ASSUMPTION.
    "lagos_bandB": {"site": "lagos", "band": "B", "target_hours": 16.0, "mean_outage_h": 3.0},
    "abuja_bandB": {"site": "abuja", "band": "B", "target_hours": 16.0, "mean_outage_h": 3.0},
    # Survey reality: PeopleSuN FCT grid users report a median 6 h/day of supply and
    # outages on all 7 days (q307_3, q307_4). Mean outage 8 h is an ASSUMPTION
    # (about 2.25 outages a day for 18 h off).
    "abuja_survey": {"site": "abuja", "band": "B", "target_hours": 6.0, "mean_outage_h": 8.0},
}
