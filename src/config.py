"""Every parameter of the study, in one place, with its source.

Rule: no other module contains magic numbers. Each value has a source (URL or
document) or is labelled ASSUMPTION. Values still being checked are labelled VERIFY.
"""

import math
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
REPORT_DIR = RESULTS_DIR / "report_pack"
TABLES_DIR = REPORT_DIR / "tables"
MODELS_DIR = RESULTS_DIR / "models"  # fitted forecasters (joblib), rebuilt by run_forecasts

SEED = 42  # fixed seed for every random draw (brief, section 9)
TIMEZONE = "Africa/Lagos"  # UTC+1, no daylight saving
YEARS = list(range(2021, 2026))
TRAIN_YEARS = [2021, 2022, 2023]  # model fitting while tuning
VALIDATION_YEAR = 2024  # the only year used to choose settings
TEST_YEAR = 2025  # never used to choose anything
FINAL_TRAIN_YEARS = [2021, 2022, 2023, 2024]  # refit on these before testing on 2025

# ---------------------------------------------------------------------------
# Sites (coordinates of the city centres)
# ---------------------------------------------------------------------------
SITES = {
    "lagos": {"name": "Lagos (Ikeja)", "lat": 6.60, "lon": 3.35},  # Ikeja, Lagos State
    "abuja": {"name": "Abuja (FCT)", "lat": 9.06, "lon": 7.49},  # Abuja city, FCT
}

# ---------------------------------------------------------------------------
# Weather: NASA POWER hourly API
# Source: https://power.larc.nasa.gov/docs/services/api/temporal/hourly/
# Values are hour averages; the time stamp marks the start of the hour (UTC).
# ---------------------------------------------------------------------------
NASA_POWER = {
    "url": "https://power.larc.nasa.gov/api/temporal/hourly/point",
    "community": "RE",
    "parameters": ["ALLSKY_SFC_SW_DWN", "ALLSKY_SFC_SW_DNI", "ALLSKY_SFC_SW_DIFF", "T2M", "WS10M"],
    "fill_value": -999.0,
}

# ---------------------------------------------------------------------------
# PV system (PVWatts-style model in pvlib)
# ---------------------------------------------------------------------------
PV = {
    # Reference size: 4 x 550 W. Brief section 5: typical small-shop kit.
    "kwp": 2.2,
    "kwp_sensitivity": [1.1, 2.2, 3.3],
    "tilt_deg": 10.0,  # brief section 5; low tilt is usual near the equator
    "azimuth_deg": 180.0,  # facing south
    # Temperature coefficient of Pmax: -0.350 %/C, JA Solar JAM72S30-550/MR datasheet
    # (Global_EN_20220118A), https://solarics.de/cdn/shop/files/01-000841_JAM72S30_530-555_MR_MC4-400Global_EN_20220118A_2278-1134-35-33-17.pdf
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
    "albedo": 0.20,  # ASSUMPTION: typical ground reflectance
}

# ---------------------------------------------------------------------------
# PeopleSuN survey (Pelz et al., 2023, Scientific Data 10:273)
# https://doi.org/10.1038/s41597-023-02185-0
# Facts used here are recomputed by src/prepare_peoplesun.py from the raw files.
# ---------------------------------------------------------------------------
PEOPLESUN = {
    "grocery_code": 1,  # q201 option 1 = "Food: Groceries"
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
    "hours_jitter_sd": 0.5,  # ASSUMPTION
}

# Refrigeration (critical load). PeopleSuN records fridge ownership (q403) but no
# usage hours or sizes, so energy comes from datasheets.
REFRIGERATION = {
    # Rated daily energy (kWh/24 h).
    # Chest freezer: Haier Thermocool HTF-379IS (379 L, inverter), "1.04 - 1.09" kWh/24h,
    # climate range 18-43 C; upper value used. https://www.thermocool.com.ng/product/
    # freezers/chest-freezer-large/large-inverter-chest-freezer-htf-379-silver/
    # Display cooler: no Nigerian-market datasheet with an energy figure was found.
    # 1.5 kWh/24 h for a ~350 L glass-door cooler is an ASSUMPTION (glass doors and a
    # fan lose more heat than a chest freezer, but it runs warmer, at +4 C).
    "appliances": {
        "chest_freezer": {"count": 2, "rated_kwh_day": 1.09, "setpoint_c": -18.0},
        "display_cooler": {"count": 1, "rated_kwh_day": 1.5, "setpoint_c": 4.0},
    },
    # Ambient at which the rated figure holds. ASSUMPTION (the product pages do not state
    # the test ambient; 25 C is the usual rating-test reference).
    "rated_ambient_c": 25.0,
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
    "security_light": {
        "count": 1,
        "watts": 20.0,
        "day_h": 0.0,
        "night_h": 10.0,
        "when_closed": True,
    },
}
# Random day-to-day variation of usage hours (std as a fraction of the mean). ASSUMPTION.
NONCRITICAL_HOURS_SD = 0.3
# Fans are used more on hot days: daily fan hours scale by 1 + k*(T_day - T_ref). ASSUMPTION.
FAN_TEMP = {"t_ref_c": 27.0, "k_per_c": 0.10}

# ---------------------------------------------------------------------------
# Grid availability: two-state Markov chain by hour of day x month
# ---------------------------------------------------------------------------
# NERC service-based bands, minimum average daily supply (hours).
# Source: NERC MYTO orders, Appendix 1 "Customer Classifications", e.g.
# https://nerc.gov.ng/wp-content/uploads/2026/05/IE_MYTO_MAY_2026.pdf (p. 9)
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

# ===========================================================================
# Reference system for step 2 onwards (brief, section 5). Sources checked 2026-11-30.
# ===========================================================================

# ---------------------------------------------------------------------------
# Battery: Deye SE-G5.1 Pro-B, LiFePO4 51.2 V 100 Ah.
# Datasheet: https://deye.com/wp-content/uploads/2026/09/deye-se-g5.1-pro-b-series_brochure_20260907v1.0.pdf
# ---------------------------------------------------------------------------
BATTERY = {
    "model": "Deye SE-G5.1 Pro-B",
    "capacity_kwh": 5.12,  # datasheet: 51.2 V x 100 Ah = 5.12 kWh
    "capacity_sensitivity_kwh": [2.56, 5.12, 10.24],  # brief, section 7
    # Usable SOC 10-100 %: datasheet "Recommended DoD 90%".
    "soc_min": 0.10,
    "soc_max": 1.00,
    # Datasheet recommended current 50 A x 51.2 V = 2.56 kW; rounded down to 2.5 kW
    # (brief, section 5). Max current is 100 A, but the recommended value is used.
    "max_charge_kw": 2.5,
    "max_discharge_kw": 2.5,
    # One-way efficiencies. Not on the datasheet: ASSUMPTION (typical LiFePO4 + DC side).
    "eta_charge": 0.95,
    "eta_discharge": 0.95,
    # Datasheet: ">=6000 cycles (25 C, 0.5C/0.5C, 90 % DoD, 70 % EOL)".
    "cycle_life": 6000,
    "cycle_life_dod": 0.90,
    # Datasheet warranty throughput "16 MWh @ 70 % EOL" (used as a sensitivity).
    "warranty_throughput_kwh": 16000,
    # Retail price on Jumia Nigeria, "Deye SE-G5.1 5kWh 48V", retrieved 2026-11-30
    # (variant Pro / Pro-B not stated): https://www.jumia.com.ng/deye-5kwh-48v-lithium-battery-419511202.html
    "price_ngn": 1_220_999,
    "initial_soc": 0.50,  # ASSUMPTION: start of every simulation
}


def battery_wear_cost_ngn_per_kwh(battery=None):
    """Wear cost per kWh discharged: price / (cycle life x usable kWh per cycle).

    Brief, section 5. With the Deye values: 1,220,999 / (6000 x 4.608) = about 44 NGN/kWh.
    """
    b = BATTERY if battery is None else battery
    return b["price_ngn"] / (b["cycle_life"] * b["capacity_kwh"] * b["cycle_life_dod"])


# ---------------------------------------------------------------------------
# Hybrid inverter: Growatt SPF 3500 ES (48 V), off-grid inverter with grid charging and
# bypass (no export). Datasheet copy: https://www.solartraders.com/uploads/production/data_sheet/file/23642/datasheet-polish.pdf
# ---------------------------------------------------------------------------
INVERTER = {
    "model": "Growatt SPF 3500 ES",
    "rated_kw": 3.5,  # datasheet: 3500 VA / 3500 W
    # Datasheet AC charger max 60 A (about 2.9 kW at 48 V). The battery's recommended
    # 2.5 kW is the tighter limit, so AC charging (grid or generator) is capped at 2.5 kW.
    "max_ac_charge_kw": 2.5,
    "max_pv_kw": 4.5,  # datasheet: max PV array power 4500 W (so 3.3 kWp fits)
}

# ---------------------------------------------------------------------------
# Grid
# ---------------------------------------------------------------------------
GRID = {
    "import_limit_kw": 3.0,  # ASSUMPTION (brief, section 5): single-phase shop supply
}

# Tariffs (NGN/kWh), "Non-MD" class (no maximum-demand meter), which fits a small shop
# (our mapping; the orders do not mention shops). Bands B-E frozen since Dec 2022,
# Band A since Jul/Aug 2024. Values checked by eye against the order tables.
# - AEDC (FCT): NERC ORDER/NERC/2026/088, effective 1 Sep 2026, Table 3,
#   https://nerc.gov.ng/wp-content/uploads/2026/09/AEDC_HOLDCO_YSS_September_2026_088.pdf
# - Ikeja Electric: NERC ORDER/NERC/2026/093, Table 3, covers IE's Ogun State area only,
#   https://nerc.gov.ng/wp-content/uploads/2026/09/IE_HOLDCO_YSS_September_2026_093.pdf
#   Lagos is now regulated by LASERC. No LASERC tariff order was found; LASERC Order
#   001/2025 kept national tariff instruments in force (Channels TV, 11 Jun 2025,
#   https://www.channelstv.com/2025/06/11/lagos-issues-order-to-regulate-electricity-market-operations/).
#   So the IE rates are used for Lagos: ASSUMPTION that they still apply there.
TARIFF_NGN_PER_KWH = {
    "lagos": {"A": 209.50, "B": 62.48, "C": 45.80, "D": 31.24, "E": 31.24},
    "abuja": {"A": 209.50, "B": 63.35, "C": 51.79, "D": 33.95, "E": 32.88},
}

# ---------------------------------------------------------------------------
# Petrol generator: Sumec Firman SPG3000 (2.5 kVA), PeopleSuN median size.
# Distributor review: https://sumecplaza.com/blogs/product-reviews/complete-product-review-of-sumec-firman-2-5kva-manual-generator-spg3000-with-wheels
#   "Running Watts: 2500W", "15-litre fuel tank", "can run for up to 14 hours at a 50% load".
# Fuel curve form (HOMER Pro manual): F = F0 * Ygen + F1 * Pgen  [L/h]
#   https://support.ul-renewables.com/homer-manual-pro/generator_fuel_curve_intercept_coefficient.html
# ---------------------------------------------------------------------------
GENERATOR = {
    "model": "Sumec Firman SPG3000",
    # Brief, section 5: rated 2.2 kW (2.5 kVA at power factor about 0.88). The distributor
    # quotes 2,500 W running power; 2.2 kW is kept as a conservative continuous rating.
    "rated_kw": 2.2,
    "min_load_fraction": 0.30,  # ASSUMPTION (brief, section 5)
    "tank_l": 15.0,
    # Two points for the fuel curve, (load fraction, litres per hour):
    # 50 % load: 15 L / 14 h = 1.07 L/h (distributor review above).
    # 100 % load: 1.40 L/h (about 10.7 h per tank). Reported by a retail catalogue that
    # could not be opened: ASSUMPTION (unverified).
    "fuel_points": [(0.5, 15.0 / 14.0), (1.0, 1.40)],
    "start_cost_ngn": 200.0,  # ASSUMPTION: per-start penalty to avoid chattering
}


def fuel_curve(generator=None):
    """Return (F0 [L/h per rated kW], F1 [L/kWh]) from the two fuel points.

    A straight line through (P1, F1) and (P2, F2): slope F1 = dF/dP and
    intercept F0 * Ygen = F at P = 0 (HOMER Pro form).
    """
    g = GENERATOR if generator is None else generator
    (x1, f1), (x2, f2) = g["fuel_points"]
    p1, p2 = x1 * g["rated_kw"], x2 * g["rated_kw"]
    slope = (f2 - f1) / (p2 - p1)
    intercept = f1 - slope * p1
    return intercept / g["rated_kw"], slope


# ---------------------------------------------------------------------------
# Prices and penalties
# ---------------------------------------------------------------------------
PETROL = {
    # NBS PMS Price Watch, May 2026 national average, as reported by Premium Times
    # (25 Jun 2026): https://www.premiumtimesng.com/business/business-news/890568-nigerias-petrol-price-climbs-to-₦1596-per-litre-in-may-nbs.html
    # The NBS PDF itself could not be opened. Latest month found.
    "price_ngn_per_l": 1596.25,
    "price_sensitivity": [1200.0, 1596.25, 2000.0, 2500.0],  # brief, section 7
    # US EPA GHG Emission Factors Hub 2025, Table 2: motor gasoline 8.78 kg CO2/gallon
    # = 8.78 / 3.78541 = 2.32 kg/L.
    # https://www.epa.gov/system/files/documents/2025-01/ghg-emission-factors-hub-2025.pdf
    "co2_kg_per_l": 8.78 / 3.78541,
}

PENALTY = {
    "voll_critical_ngn_per_kwh": 10_000.0,  # ASSUMPTION: proxy for spoiled stock
    "voll_noncritical_ngn_per_kwh": 1_000.0,  # ASSUMPTION: fans/lights can be dropped
}

# ---------------------------------------------------------------------------
# Plant simulator (brief, section 6.1)
# ---------------------------------------------------------------------------
SIMULATION = {
    # The time step is fixed at 1 h (brief, section 6.4: dt = 1 h). It is not a setting:
    # the simulator relies on kW and kWh being numerically equal within one hour.
    # Largest allowed energy-balance error per hour, kWh (brief, section 6.1).
    "balance_tolerance_kwh": 1e-6,
    # Deficits smaller than this (kW) are rounding noise, not a reason to start the
    # generator. Numerical setting, not a physical parameter.
    "deficit_tolerance_kw": 1e-9,
    # SOC comparisons in the rules ignore differences below this (floating-point noise,
    # e.g. a battery charged to exactly 80 % reading 0.7999999999). Numerical setting.
    "soc_tolerance": 1e-9,
}

# ---------------------------------------------------------------------------
# Metrics (brief, section 8)
# ---------------------------------------------------------------------------
METRICS = {
    # "Share of run hours below 50 % load": generator loading threshold (fraction of rated).
    "gen_low_load_fraction": 0.50,
}

# ---------------------------------------------------------------------------
# Rule-based baselines (brief, section 6.2). These represent typical installer settings
# of hybrid inverters; the thresholds come from the brief and are ASSUMPTION (not taken
# from a specific installation).
# ---------------------------------------------------------------------------
RULES = {
    # Grid charges the battery up to this SOC whenever it is on (RB-LF and RB-CC).
    "grid_charge_target_soc": 1.00,
    # Generator start trigger when the grid is off (both rules).
    "gen_start_soc": 0.30,
    # RB-CC: the generator runs at rated output and stops once SOC reaches this value.
    "cc_stop_soc": 0.80,
}

# RB-SBU: the inverter's own "SBU priority" mode (Solar -> Battery -> Utility), added in
# milestone 9 at the student's request as a third baseline that needs no forecast.
# Source: Growatt SPF 3500/5000 ES User Manual EN (2021-09), program 01 "SBU priority"
# (manual p. 15), programs 12/13 in Li mode (p. 8), program 14 (p. 16):
# https://cdn.abicart.com/shop/ws7/129907/art41/201882041-c41bed-Growatt_SPF_3500-5000_ES_User_Manual_EN_202109.www.amss.se.pdf
SBU = {
    # Program 12 (Li mode): back to utility when SOC falls to this. Manual default 50 %.
    "back_to_grid_soc": 0.50,
    # Program 13 (Li mode): back to battery mode when SOC reaches this. Manual default 95 %.
    "back_to_battery_soc": 0.95,
    # Program 14 charger source priority = "Only Solar": the grid never charges the
    # battery. ASSUMPTION (installer choice; the usual pairing with SBU, since grid
    # charging would undo the point of running on solar first).
    "grid_charging": False,
    # Grid off: the generator rule is RB-LF's (start at RULES["gen_start_soc"]).
    # Program-12 settings tried on 2024 only (run_baselines), to show that the manual
    # default is not an unfair choice. The main runs always use back_to_grid_soc.
    "check_back_to_grid_socs": [0.2, 0.3, 0.5, 0.7, 0.9],
}

# ---------------------------------------------------------------------------
# Forecasting (brief, section 6.3; milestone 3)
# A forecast is issued at the start of every hour t, using data up to and including
# hour t (hour t itself is observed, see simulator.Observation), for hours t+1 .. t+24.
# There is NO numerical weather prediction input (limitation; see METHODS.md).
# ---------------------------------------------------------------------------
FORECAST = {
    "horizon_h": 24,  # brief, section 6.3
    # Temperature "forecast" for the load model = actual + N(0, sd). ASSUMPTION (brief 6.3).
    "temp_noise_sd_c": 1.0,
    # The clear-sky index (PV / clear-sky PV) is only computed for hours whose clear-sky PV
    # is at least this share of kWp, so dawn/dusk hours do not divide by tiny numbers.
    # ASSUMPTION (numerical choice).
    "csi_min_clearsky_fraction": 0.05,
    "csi_max": 1.5,  # clip of the clear-sky index (cloud-edge spikes). ASSUMPTION.
    # Gradient boosting (scikit-learn HistGradientBoostingRegressor). Settings tried on
    # the 2024 validation year; the one with the lowest 2024 MAE is refitted on 2021-2024.
    # The grid is small on purpose (edge-sized models). ASSUMPTION (design choice).
    "hgb_grid": {
        "learning_rate": [0.05, 0.1],
        "max_leaf_nodes": [15, 31],
        "max_iter": [200, 400],
    },
    # Fixed settings: no early stopping (it would hold out a random 10 % of rows).
    "hgb_fixed": {"early_stopping": False},
    # Grid availability: hour-of-day x month Markov transition estimates with Laplace
    # (add-one) smoothing: p = (transitions + alpha) / (hours in state + 2 * alpha).
    "laplace_alpha": 1.0,
    # Reliability curve: equal-width probability bins.
    "reliability_bins": 10,
}

# Model-mismatch robustness test for the outage forecaster (brief 6.3). The forecaster is
# fitted on the scenario's own 2021-2024 series (reference outage parameters), then
# tested on 2025 grid data generated with different parameters (same target grid hours).
# Values are the sensitivity levels of config.OUTAGE (brief, section 7).
OUTAGE_MISMATCH = {
    "cases": {
        "outage_length_x0.5": {"duration_multiplier": 0.5, "evening_factor": 1.5},
        "outage_length_x2": {"duration_multiplier": 2.0, "evening_factor": 1.5},
        "evening_factor_1.0": {"duration_multiplier": 1.0, "evening_factor": 1.0},
        "evening_factor_2.0": {"duration_multiplier": 1.0, "evening_factor": 2.0},
        "length_x2_evening_2.0": {"duration_multiplier": 2.0, "evening_factor": 2.0},
    },
    # Seed of the alternative series: SEED + offset + scenario number (step 1 uses +100).
    "seed_offset": 200,
}

# ---------------------------------------------------------------------------
# Model predictive control (brief, sections 6.4 and 6.5; milestone 4)
# Horizon: hour 0 (measured now) + the 24 forecast hours of config.FORECAST, so the MILP
# has 25 one-hour steps. MPC-PF: hour 0 + 47 actual future hours (48 steps).
# ---------------------------------------------------------------------------
MPC = {
    "pf_horizon_h": 48,  # brief 6.5
    # HiGHS through Pyomo (appsi_highs), brief 6.4.
    "solver": {"threads": 1, "mip_rel_gap": 0.01, "time_limit_s": 10.0},
    # Settings tried on the whole 2024 validation year (src/tune_mpc.py), every
    # combination; the one with the lowest 2024 cost + penalties is kept (MPC_WEIGHTS).
    # reserve_penalty: NGN per kWh below the outage reserve, per hour (0 = no reserve).
    # reserve_hours: N, how many hours ahead the reserve looks.
    # terminal_factor: value of a kWh left in the battery at the end of the horizon, as a
    # multiple of the scenario's grid tariff. The ranges are design choices (ASSUMPTION).
    "tuning_grid": {
        "reserve_penalty_ngn_per_kwh": [0.0, 100.0, 300.0, 1000.0, 3000.0],
        "reserve_hours": [4, 12],
        "terminal_factor": [1.0, 2.0, 4.0],
    },
    # MPC-PF knows the future, so it needs no outage reserve; only its terminal factor is
    # chosen on 2024 (same candidate values).
    "pf_reserve_penalty_ngn_per_kwh": 0.0,
}

# MPC weights chosen on 2024 by `python -m src.tune_mpc` (lowest 2024 cost + penalties;
# all runs in results/mpc/tuning_2024.csv). Chosen per scenario: an installer would set
# them per site. Never chosen on 2025. On a tie the first candidate in grid order is kept.
_PF = {"reserve_penalty_ngn_per_kwh": 0.0, "reserve_hours": 4}
MPC_WEIGHTS = {
    "lagos_bandA": {
        "MPC-F": {
            "reserve_penalty_ngn_per_kwh": 300.0,
            "reserve_hours": 12,
            "terminal_factor": 2.0,
        },
        "MPC-PF": {**_PF, "terminal_factor": 1.0},
    },
    "lagos_bandB": {
        "MPC-F": {
            "reserve_penalty_ngn_per_kwh": 1000.0,
            "reserve_hours": 12,
            "terminal_factor": 2.0,
        },
        "MPC-PF": {**_PF, "terminal_factor": 1.0},
    },
    "abuja_bandB": {
        "MPC-F": {
            "reserve_penalty_ngn_per_kwh": 100.0,
            "reserve_hours": 12,
            "terminal_factor": 1.0,
        },
        "MPC-PF": {**_PF, "terminal_factor": 1.0},
    },
    "abuja_survey": {
        "MPC-F": {
            "reserve_penalty_ngn_per_kwh": 300.0,
            "reserve_hours": 12,
            "terminal_factor": 2.0,
        },
        "MPC-PF": {**_PF, "terminal_factor": 2.0},
    },
}

# ---------------------------------------------------------------------------
# Sensitivity analysis (brief, section 7; milestone 5, RQ3)
# One factor at a time, on two representative scenarios, whole 2025 test year. Every
# other parameter stays at its reference value. The MPC weights stay the ones chosen on
# 2024 for the scenario (config.MPC_WEIGHTS); nothing is re-tuned, nothing chosen on 2025.
# ---------------------------------------------------------------------------
SENSITIVITY = {
    # lagos_bandB: a NERC Band B customer (cheap grid, ~16 h/day, short outages), where the
    # MPC saving was smallest after penalties. abuja_survey: the survey reality (6 h/day,
    # long outages), where the generator matters. Choice of the two: ASSUMPTION (design).
    "scenarios": ["lagos_bandB", "abuja_survey"],
    # Grid band levels: NERC minimum hours (config.NERC_BAND_HOURS) with that band's
    # tariff for the site (config.TARIFF_NGN_PER_KWH); the scenario's mean outage length
    # is kept. Bands D and E are left out (ASSUMPTION: keeps the run time reasonable).
    "grid_bands": ["A", "B", "C"],
    # Forecast quality: the ML forecasts of PV and load are replaced by actual + Gaussian
    # noise, sd = level x scale (scale: kWp for PV, daylight hours only; the 2021-2024
    # mean of each load component for load). The same sd at every lead. P(grid on) stays
    # the Markov forecast, except in the "perfect" level. Levels: ASSUMPTION (chosen to
    # bracket the ML errors of T2: PV nMAE about 5-6 % of kWp, load nMAE about 12 %).
    "forecast_noise_levels": [0.0, 0.05, 0.10, 0.20],
    # Seed of the forecast noise: SEED + offset + level number (other offsets: step 1
    # uses +100, the T2b mismatch test +200).
    "noise_seed_offset": 300,
    # Mean of |N(0, 1)| = sqrt(2/pi); used only to report the expected nMAE of a level.
    "abs_normal_mean": math.sqrt(2 / math.pi),
}
# Battery size levels keep the reference power limits (2.5 kW charge/discharge, inverter
# limited) and the same wear cost per kWh discharged (price assumed proportional to
# capacity, e.g. two 5.12 kWh units for 10.24 kWh). ASSUMPTION: no datasheet for a
# 2.56 kWh unit of the same family was checked.

# ---------------------------------------------------------------------------
# Report figure format (brief, section 10). Presentation settings, not model inputs.
# ---------------------------------------------------------------------------
REPORT_FIGURE = {
    "width_in": 6.3,  # brief, section 10: exact canvas width (no tight cropping)
    "dpi": 300,  # brief, section 10
    "font_size": 7,  # pt; readable at 100 % in a 6.3 in Word column (ASSUMPTION, style)
    "fonts": ["Arial", "Liberation Sans", "DejaVu Sans"],  # preference order (brief, 10)
}

# ---------------------------------------------------------------------------
# Decision-support view (brief, section 6.8; milestone 7, figure F6)
# A local Streamlit page (src/dss_app.py) that calls the real MPC-F (src/dss.py) for one
# chosen hour. Presentation settings only: nothing here changes a result.
# ---------------------------------------------------------------------------
DSS = {
    # Load groups marked critical by default: refrigeration, as in the whole study
    # (brief, section 5). The other group is lights, fan, phone charging, POS/router and
    # security light (config.NONCRITICAL). The owner can change this in the view.
    "critical_groups": ["refrigeration"],
    # The battery SOC and generator state at the chosen hour come from the saved MPC-F
    # run of the test year (results/hourly/), so the view starts from a realistic state.
    "state_strategy": "MPC-F",
    # A plan value above this counts as "critical load at risk" (kWh). ASSUMPTION:
    # chosen only to ignore solver round-off.
    "warning_tolerance_kwh": 1e-3,
    # Hour shown in the F6 screenshot and opened by default (ASSUMPTION, presentation):
    # abuja_survey (6 h/day of grid) at 17:00 on 20 August 2025, a grid-off evening when
    # MPC-F started the generator in the simulated test year. Picked by looking at the
    # saved run so that the picture shows all four sources and a warning; it chooses
    # nothing in the model.
    "default_scenario": "abuja_survey",
    "default_time": "2025-08-20 17:00",
    # F6 screenshot (src/dss_screenshot.py): headless browser, page width in CSS pixels
    # x scale = 1890 px, the width of the other report figures (6.3 in at 300 dpi).
    "screenshot": {
        "file": "F6_dss_view.png",
        "port": 8599,
        "browser_channel": "msedge",  # an installed Chromium browser; else Playwright's
        "page_width_px": 945,
        "page_height_px": 2400,  # window height; the picture is cut at the content end
        "scale": 2,
        "timeout_s": 120,
    },
}

# ---------------------------------------------------------------------------
# Edge benchmark (brief, section 6.7; milestone 6, RQ4)
# Every strategy runs the whole 2025 test year in its own fresh process, one run after
# the other (never in parallel), with one thread for HiGHS (MPC["solver"]["threads"]) and
# for the numerical libraries. Timings are from the development laptop, not a Raspberry Pi.
# ---------------------------------------------------------------------------
EDGE_BENCHMARK = {
    "dir": RESULTS_DIR / "edge",
    # Environment variables that cap the thread pools of numpy / scikit-learn (OpenMP,
    # OpenBLAS, MKL, Apple Accelerate) at one thread.
    "thread_env": [
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ],
    "threads": 1,  # brief 6.7: single thread
    # Container run (brief 6.7): a Raspberry Pi-like budget of one CPU and 1 GB of memory
    # in the official Python image (arm64 on Apple Silicon, like a Raspberry Pi 4/5).
    "docker": {
        "image": "python:3.13-slim",
        "platform": "linux/arm64",
        "cpus": 1,
        "memory": "1g",
        # Two-week window: abuja_survey (the hardest scenario: long outages, generator
        # needed) from 1 July 2025, the start of the worst grid month in the PeopleSuN
        # survey (config.OUTAGE). Choice of window: ASSUMPTION (design).
        "scenario": "abuja_survey",
        "strategy": "MPC-F",
        "start": "2025-07-01 00:00",
        "hours": 14 * 24,
    },
}
