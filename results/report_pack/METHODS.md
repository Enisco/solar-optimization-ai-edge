# Methods

How the simulation was built, milestone by milestone; this is the report pack's
`METHODS.md` (brief, section 10). Every parameter value is in `src/config.py` with its
source, and the key ones are listed in `tables/T1_key_parameters.csv`; this file explains
the choices. Section 10 says where each item the brief asks for is found.
**All results are simulated, not measured.**

## 1. Data and time split

- Hourly, 2021-01-01 to 2025-12-31, local time Africa/Lagos (UTC+1, no daylight saving).
  Each row is labelled with the start of its hour.
- Train 2021-2023, validate (choose settings) on 2024, refit on 2021-2024, test on 2025.
  2025 is never used to choose anything. Seed 42 throughout.

## 2. Inputs (step 1)

The original step-1 code was lost and was rebuilt on 2026-11-30 from the project brief. The
brief's section 4 table (from the lost code) cannot be reproduced exactly; the rebuilt
values below are the reference.

| Scenario (2025) | PV kWh/kWp/yr | Load kWh/day | Critical share | Grid h/day | Outages/day | Mean outage h |
|---|---|---|---|---|---|---|
| lagos_bandA | 1138 (lost code: 1092) | 6.74 (6.45) | 0.87 (0.80) | 20.05 (19.78) | 1.85 (2.01) | 2.14 (2.10) |
| lagos_bandB | 1138 (1092) | 6.74 (6.45) | 0.87 (0.80) | 16.22 (16.48) | 2.58 (2.63) | 3.01 (2.86) |
| abuja_bandB | 1349 (1278) | 6.88 (6.50) | 0.87 (0.81) | 15.86 (16.37) | 2.69 (2.61) | 3.03 (2.93) |
| abuja_survey | 1349 (1278) | 6.88 (6.50) | 0.87 (0.81) | 5.85 (6.11) | 2.22 (2.25) | 8.16 (7.94) |

Source file: `results/inputs_summary.csv`.

### 2.1 Weather and PV
- NASA POWER hourly API (v2.10.5, sources MERRA-2 and CERES SYN1deg), cached as JSON in
  `data/raw/nasa_power/`: GHI, DNI, DHI, 2 m air temperature, 10 m wind speed.
  Sites: Ikeja (6.60 N, 3.35 E) and Abuja (9.06 N, 7.49 E).
- PVWatts-style chain in pvlib (0.16.1 in the final runs, see `environment.txt`): sun
  position at mid-hour; Hay-Davies transposition to a 10 deg south-facing plane; Faiman
  cell temperature; PVWatts DC model with gamma = -0.35 %/C (JA Solar JAM72S30-550/MR
  datasheet); 14.08 % system losses and a 96 % nominal inverter efficiency (PVWatts v5
  defaults, Dobos 2014).
- The yield is 4-5 % above the lost code's. Its settings were not recorded, so the gap
  cannot be traced; plausible causes are a different temperature model or loss factor.
- `pv_clearsky_kw`: the same model under Ineichen clear-sky irradiance; a forecasting
  feature known in advance.

### 2.2 Load (reference provision store)
- Bottom-up stochastic profile in the spirit of RAMP (Lombardi et al., 2019).
- Opening 07:30-21:00 (PeopleSuN grocery-shop medians), daily, with Sundays from 12:00
  (ASSUMPTION) and +-0.5 h day-to-day jitter.
- Critical load: 2 chest freezers (Haier Thermocool HTF-379IS, 1.09 kWh/24 h) and 1
  display cooler (1.5 kWh/24 h, ASSUMPTION: no datasheet found). Rated energy x use factor
  1.5 (ASSUMPTION). Scales with (ambient - setpoint)/(25 C - setpoint), plus a door-opening
  uplift while the shop is open, normalised so a standard day averages 1. Hourly noise of
  15 %.
- Non-critical load: lights, fan, phone charger (PeopleSuN counts and day/night hours),
  POS/router and security light (ASSUMPTION). Wattages are ASSUMPTION. Fan hours rise 10 %
  per degree above 27 C daily mean.
- PeopleSuN has no Lagos businesses, so Lagos uses the overall grocery-shop patterns with
  Lagos weather.
- The critical share (0.87) is above the lost code's 0.80. Refrigeration is about 5.9
  kWh/day against about 0.9 kWh/day for everything else.

### 2.3 Grid availability (synthetic)
- Two-state Markov chain by hour of day and month. P(on to off) = base x month factor x
  evening factor (1.5 for 18:00-23:00, ASSUMPTION). P(off to on) = 1 / mean outage length.
- Month factor = 1 + 0.5 x (share naming the month among worst / mean share - 1), from
  PeopleSuN q307_2. The worst months are July, August and June; the best are November
  and December.
- `base` is set by bisection so the expected grid hours per day equal the target: NERC
  band minimum (A 20 h, B 16 h) or the PeopleSuN FCT median (6 h). Mean outage lengths are
  2 / 3 / 8 h (ASSUMPTION).
- **These outage data are synthetic.** They are calibrated to NERC bands and PeopleSuN
  patterns, not measured.

## 3. Reference system (milestone 1)

| Item | Value | Source |
|---|---|---|
| PV | 2.2 kWp, 10 deg, south | Brief; JA Solar 550 W module datasheet |
| Battery | Deye SE-G5.1 Pro-B, 5.12 kWh, SOC 10-100 %, 2.5 kW, eta 0.95 each way | Deye brochure 2026-09 (efficiency: ASSUMPTION) |
| Battery life and price | 6000 cycles at 90 % DoD; NGN 1,220,999 | Deye; Jumia Nigeria, 2026-11-30 |
| Battery wear cost | NGN 44.2 per kWh discharged = price / (6000 x 4.608 kWh) | Derived |
| Inverter | Growatt SPF 3500 ES, 3.5 kW, AC charging capped at 2.5 kW | Growatt datasheet |
| Grid import limit | 3.0 kW | ASSUMPTION |
| Generator | Sumec Firman SPG3000, 2.5 kVA, rated 2.2 kW, min load 30 % | Sumec Plaza review; min load ASSUMPTION |
| Fuel curve | F = 0.338 x 2.2 + 0.299 x P (L/h); no-load 0.74 L/h | HOMER form; points 1.07 L/h at 50 % (Sumec Plaza), 1.40 L/h at 100 % (ASSUMPTION, unverified) |
| Petrol | NGN 1,596.25/L | NBS May 2026, via Premium Times |
| CO2 | 2.32 kg/L | US EPA Emission Factors Hub 2025 |
| Tariff, Band A | NGN 209.50/kWh (both cities) | NERC orders 2026/088 (AEDC), 2026/093 (IE) |
| Tariff, Band B Non-MD | NGN 62.48 (IE), 63.35 (AEDC) | Same orders |
| VOLL critical / non-critical | NGN 10,000 / 1,000 per kWh | ASSUMPTION |
| Generator start | NGN 200 | ASSUMPTION |

Notes:
- Lagos is regulated by LASERC, which has published no tariff order. Its Order 001/2025
  kept national tariff instruments in force. The IE rates (NERC order for IE's Ogun area)
  are therefore assumed to apply in Lagos.
- Cost per kWh at the reference prices:

  | Source | NGN/kWh |
  |---|---|
  | Grid, Band A | 209.50 |
  | Grid, Band B | about 63 |
  | Generator, full load | about 1,016 |
  | Generator, 50 % load | about 1,555 |
  | Generator, 30 % load | about 2,273 |

## 4. Plant simulator, rule-based baselines and metrics (milestone 2)

Code: `src/simulator.py` (plant), `src/rule_based.py` (RB-LF, RB-CC), `src/metrics.py`
(section-8 metrics), `src/inputs.py` (scenario files and prices), `src/run_baselines.py`
(runs everything). Output: `results/annual_baselines.csv` (scenario x strategy). Hourly
flows go to `results/hourly/` (not in git; rebuilt by the script).

### 4.1 Controller-simulator interface

Every strategy is run through the same function, `simulator.run(plant, controller, inputs)`.
At the start of each hour the controller receives an **Observation**: time, grid on/off
now, battery SOC now, PV and critical/non-critical load this hour (as an inverter measures
them), and whether the generator ran last hour. It returns **Setpoints**:

| Setpoint | Meaning | Default |
|---|---|---|
| `gen_on` | switch the generator on this hour | off |
| `grid_charge_kw` | battery charging from the grid, if the grid is actually on | 0 |
| `gen_charge_kw` | battery charging from the generator, if it is on | 0 |
| `charge_soc_target` | grid/generator charging stops at this SOC | 1.0 |
| `shed_noncritical_kw` | non-critical load dropped on purpose | 0 |
| `grid_import_max_kw` | most grid import wanted this hour (load + charging) | no cap |

The simulator caps every request at what is physically possible. The MPC controllers
(milestone 4) plug into the same interface: they turn the first hour of their plan into
these setpoints. In particular the MILP has a free grid import `g` and battery discharge
`d`, so it may plan to use the battery while the grid is on (in Band A the grid costs
NGN 209.50/kWh and battery wear NGN 44.16/kWh). It does this by setting
`grid_import_max_kw` to its planned `g`; the battery then covers the rest of the load.
Without this field the simulator would always take grid before battery and silently
override such a plan. The rule-based controllers leave it at "no cap", so their results
are exactly the grid-first order of the brief (checked: the 2025 results did not change
when the field was added).

**Hour-0 information (perfect nowcast).** The Observation holds the *actual* PV, critical
and non-critical load and grid state of the hour being decided, as an inverter measures
them at that moment. This suits the rule-based controllers. For MPC-F (milestone 4) it
means hour 0 of the horizon is known exactly and only hours 1-24 are forecast. This is a
stated modelling choice, not forecast leakage; the no-leakage test of milestone 3/4 must
treat hour 0 as an observation. (Alternative, if the student prefers: replace hour 0 by
the forecast as well.)

### 4.2 Plant model (one hour, dt = 1 h)

Fixed priority order, applied to the *actual* PV, load and grid:

1. PV serves the load. Spare PV charges the battery up to SOC max (limited by the 2.5 kW
   charge power). The rest is curtailed (no export).
2. Grid, if actually on: serves the remaining load (up to 3.0 kW), then planned charging,
   both within the controller's `grid_import_max_kw` (default: no cap).
3. Generator, if commanded on: serves the remaining load (up to 2.2 kW), then planned
   charging. Output is never below the minimum load (30 % = 0.66 kW). Output forced by the
   minimum load that nothing uses is recorded as **dumped** energy; fuel is still burnt.
4. Battery discharges for the remaining deficit, down to SOC min (10 %), max 2.5 kW.
5. **Grid backup:** if a deficit is still left and the grid is on, the grid covers it up to
   its 3.0 kW limit, even above the controller's cap. So a cap can never cause lost load or
   a generator start while the grid is on. With no cap this step never does anything.
6. **Fallback:** if a deficit is still left and the generator is off, it is started this hour
   (any strategy), serving the deficit at no less than minimum load.
7. Remaining deficit: non-critical load is shed first, then unmet critical load is recorded.

**Choice (deviation from the brief's ordering, awaiting the student's OK):** the brief lists the battery
(3) before the generator (4). When the controller has commanded the generator on, the
generator serves the load first and the battery only covers what the generator cannot.
Otherwise the battery would discharge while the generator idled at minimum load; real
inverters in generator mode pass the generator through to the load. When the generator is
off, the battery comes first, exactly as in the brief. In the 2025 baseline runs the
generator is only ever commanded on while the grid is off, and in `abuja_survey` only.

**Addition (grid import cap, steps 2 and 5):** not in the brief's list of setpoints. It was
added so that the MPC can plug into the simulator unchanged (section 4.1). With the
default (no cap) the order is exactly the brief's.

The time step is fixed at 1 h, so kW and kWh are numerically equal within an hour; it is
not a configurable setting.

Further rules:
- AC charging (grid + generator) is limited to 2.5 kW (inverter/battery) and shares the
  2.5 kW battery charge limit with PV charging. PV charging always comes first.
- Battery energy: `e[t+1] = e[t] + 0.95 * charge - discharge / 0.95`, with
  `0.512 kWh <= e <= 5.12 kWh`. Start of every run: SOC 50 % (ASSUMPTION, no warm-up).
- Fuel per hour when on: `F = F0 * 2.2 + F1 * P` (L), with `F0`, `F1` from
  `config.fuel_curve()` and `P` the generator output including dumped energy.
- A start is counted when the generator is on and was off the hour before (fallback starts
  included).
- Checks in every run (and in the tests): energy balance
  `PV + grid + generator + discharge = served load + charge + curtailed + dumped` with
  residual < 1e-6 kWh in every hour; SOC stays within [10 %, 100 %]. In the 2025 runs the
  worst residual was 4.4e-16 kWh for RB-LF, RB-CC and MPC-F and 1.9e-15 kWh for MPC-PF.
- Numerical settings (not physical): deficits below 1e-9 kW are ignored; SOC comparisons
  in the rules ignore differences below 1e-9 (`config.SIMULATION`).

### 4.3 Rule-based baselines (typical installer settings, thresholds ASSUMPTION)

Both rules react only to what the inverter sees in the current hour; no forecasts.
Thresholds in `config.RULES` come from the brief and represent typical installer settings,
not a specific installation.

- **RB-LF (load following).** Grid on: charge the battery from the grid at up to 2.5 kW
  towards 100 % SOC; generator off. Grid off: start the generator when SOC <= 30 %. Once
  running, it serves the load only (no battery charging) and stops when the grid returns or
  when PV covers the load in that hour.
- **RB-CC (cycle charging).** Grid on: as RB-LF. Grid off: same start trigger (SOC <= 30 %).
  Once running, it runs at rated output as far as the battery can absorb it (load plus
  charging up to 2.5 kW AC charge limit); it stops at SOC >= 80 % or when the grid returns.
  It does not stop because PV covers the load. Near 80 % the battery can take less than the
  spare output, so the generator then runs below rated (or at minimum load with dumping).

### 4.4 Metrics (brief, section 8)

- Operating cost = grid energy x tariff + litres x petrol price + battery discharge x wear
  cost (NGN 44.16/kWh discharged). Penalties (unmet critical x NGN 10,000/kWh, shed
  non-critical x NGN 1,000/kWh, starts x NGN 200) are reported separately, not in the cost.
- Saving vs RB-LF / RB-CC = (reference cost - cost) / reference cost x 100. Share of the
  perfect-foresight saving = (RB-LF cost - cost) / (RB-LF cost - MPC-PF cost) x 100
  (filled in at milestone 4).
- Battery throughput = energy delivered by the battery (kWh, at the bus). Equivalent full
  cycles = throughput / usable capacity (4.608 kWh).
- Renewable fraction = (PV - curtailed PV) / total load. PV that goes through the battery
  counts as used, before battery losses.
- Generator: run hours, starts, fallback hours, litres, average loading (% of 2.2 kW over
  running hours), share of running hours below 50 % load (`gen_low_load_hours_pct`, in %, threshold
`config.METRICS`), dumped kWh. CO2 = litres x 2.32.
- Tariffs: site and band from `config.TARIFF_NGN_PER_KWH`; `abuja_survey` uses the AEDC
  Band B rate (student decision, 2026-11-30).

## 5. Forecasting (milestone 3, RQ1)

Code: `src/forecast_features.py` (features), `src/forecasting.py` (models, baselines and the
forecaster the MPC calls), `src/run_forecasts.py` (tuning, evaluation, tables). Run with
`python -m src.run_forecasts` (about 5 minutes on the development laptop). Parameters are
in `config.FORECAST` and `config.OUTAGE_MISMATCH`.

**Limitations stated up front.**
- There is **no numerical weather prediction (NWP) input**. The PV forecast only knows the
  clear-sky PV of the target hour (astronomy) and recent PV. Cloudiness tomorrow is not
  predictable from these, so the PV model cannot beat climatology by much beyond a few
  hours ahead.
- The **outage data are synthetic**: they come from the step-1 Markov chain (section 2.3).
  The grid forecaster is a Markov chain of the same family, so it is close to the ideal
  forecaster for these data. A model-mismatch test (5.5) checks how much this flatters it.
- The temperature "forecast" used by the load model is the actual temperature plus
  Gaussian noise, sigma = 1 C (ASSUMPTION, brief 6.3).

### 5.1 Issue time, horizon and the no-leakage rule

A 24 h forecast is issued at the start of every hour t, for the target hours t+1 .. t+24
(lead 1 .. 24 h). Hour t itself is observed (section 4.1: the controller measures the
current hour), so data up to and including hour t may be used. Features may use:
calendar values and clear-sky PV of the target hour (known in advance); the synthetic
temperature forecast of the target hour; and PV, load and grid state **only at hours <= t**.
This is enforced in code: lags are taken relative to the target hour and refused if they
would reach past t (`lagged`), and the hourly API (`known_at_issue`) blanks out PV, load and
grid after t before any feature is built. The test `tests/test_forecasting.py` scrambles
every PV, load and grid value after t and checks that the features and the forecasts do
not change, and that the hourly API gives the same numbers as the batch evaluation.

The temperature noise is drawn from a random generator seeded with (SEED = 42, issue hour),
so every forecast is reproducible and does not depend on the order in which forecasts are
made. Each issue hour gets a fresh draw for each lead.

### 5.2 Models

| Target | Model | Features (all for the target hour t+k unless stated) | Baselines |
|---|---|---|---|
| PV (kW, 2.2 kWp) | `HistGradientBoostingRegressor`, one model for all leads (lead is a feature) | hour of day; day of year as sin/cos; clear-sky PV (pvlib Ineichen, same PV chain); lead k; latest observed clear-sky index (at hour <= t, see below); PV of the same hour yesterday (t+k-24 <= t) | persistence: PV of the same hour yesterday; climatology: hour x month mean PV (fitting years) |
| Critical load, non-critical load (kW) | one `HistGradientBoostingRegressor` each | hour of day; weekday; temperature forecast (actual + N(0, 1 C)); load at t+k-24 and t+k-168 | seasonal naive: same hour yesterday |
| P(grid on) | two-state Markov chain, transition probabilities by hour of day x month | grid state observed at hour t | climatology: share of hours on, by hour of day (fitting years) |

- Clear-sky index = PV / clear-sky PV, only for hours with clear-sky PV >= 5 % of kWp
  (ASSUMPTION, avoids dividing by tiny numbers at dawn/dusk), clipped at 1.5 (ASSUMPTION),
  and carried forward through the night (so at night the feature is the last daytime value).
- The PV model is fitted on target hours with clear-sky PV > 0. Its output is clipped at 0
  and set to 0 when the clear-sky PV of the target hour is 0 (no sun).
- Load forecasts are clipped at 0. Total load = critical + non-critical forecast.
- Gradient boosting settings: `random_state = 42`, no early stopping (it would hold out a
  random 10 % of rows), squared-error loss; all other settings scikit-learn 1.9.1 defaults.
- **Markov forecaster.** Transitions from hour h to h+1 are counted on the fitting years,
  separately for each hour of day h and month m, with Laplace (add-one) smoothing:
  `p_fail[h,m] = (n_on->off + 1) / (n_on + 2)`, `p_restore[h,m] = (n_off->on + 1) / (n_off + 2)`.
  From the observed state at t (P(on) = 1 or 0) the chain is propagated:
  `pi(t+k) = pi(t+k-1) (1 - p_fail[h,m]) + (1 - pi(t+k-1)) p_restore[h,m]`, where (h, m) are
  the hour and month of hour t+k-1. The outage generator of step 1 has a constant
  restore probability; the forecaster does not know this and estimates 288 values, which
  is noisy where outages are rare (Band A; see 5.4).

### 5.3 Time split and tuning

- Gradient-boosting settings tried (`config.FORECAST["hgb_grid"]`): learning rate
  {0.05, 0.1} x max leaf nodes {15, 31} x iterations {200, 400} = 8 settings per model.
  Each was fitted on 2021-2023 and scored by MAE on all forecasts issued in 2024 (PV:
  daylight target hours). The lowest 2024 MAE was chosen (`results/forecasts/tuning_2024.csv`).
  2025 was not used for any choice.
- Chosen: learning rate 0.05 and 200 iterations for every model; max leaf nodes 31 for
  PV Lagos and both non-critical load models, 15 for the others. The chosen settings are
  at the small end of the grid (see MILESTONES, note on tuning).
- The chosen settings are then refitted on 2021-2024 ("final" stage, used for the 2025
  evaluation and the 2025 MPC runs). The 2021-2023 fits are also saved ("validation"
  stage) so that MPC settings can be chosen on 2024 without in-sample forecasts.
  Laplace alpha = 1 is fixed, not tuned.
- Training pairs: every issue hour whose 24 targets lie in the fitting years (lags may reach
  into the previous days, which is information available at issue time). Evaluation pairs:
  every issue hour from 2025-01-01 00:00 to 2025-12-30 23:00 (all 24 targets in 2025),
  8,736 issues x 24 leads = 209,664 pairs.
- Models are saved with joblib in `results/models/{validation,final}/` (not in git, rebuilt
  by the script). File sizes: `results/forecasts/model_files.csv`.

### 5.4 Metrics (table T2)

- PV and load: MAE, RMSE (kW) over all (issue, lead) pairs of 2025; PV only over daylight
  target hours (clear-sky PV > 0; at night every method is exactly 0).
- nMAE: PV as % of kWp (2.2 kW); load as % of the mean actual 2025 load of that component.
- Skill (%) = 100 x (1 - RMSE / RMSE of the reference); reference persistence for PV and
  seasonal naive for load. Climatology rows for PV are also scored against persistence.
- Grid: Brier score = mean of (P(on) - actual 0/1)^2; Brier skill score = 100 x (1 - BS /
  BS of climatology). Reliability curve: 10 equal-width probability bins, mean forecast vs
  observed frequency (`results/forecasts/reliability_2025.csv`,
  `results/figures/forecast_reliability.png`).
- Errors and skill by lead: `results/forecasts/by_lead_2025.csv`,
  `results/figures/forecast_skill_by_lead.png` (checking figures, not for the report).
- Table: `results/report_pack/tables/T2_forecast_accuracy.csv`. Its `note` column repeats
  the limitations (no NWP; synthetic outages; synthetic temperature forecast).

### 5.5 Model-mismatch test for the outage forecaster (`T2b_outage_model_mismatch.csv`)

The Markov forecaster and the climatology are fitted on each scenario's own 2021-2024 grid
series (reference parameters: scenario mean outage length, evening factor 1.5). They are
then tested on 2025 grid data generated with `outages.simulate_grid` using other
parameters, with the same target grid hours per day and the seed
SEED + 200 + scenario number (`config.OUTAGE_MISMATCH`):
mean outage length x0.5 and x2; evening factor 1.0 and 2.0; and x2 length with evening
factor 2.0 together. For comparison, a "refitted" Markov forecaster is fitted on 2021-2024
of the alternative series (what the forecaster would reach once it has learnt the new
behaviour). Reported: Brier scores, Brier skill vs the (also mismatched) climatology, and the
Brier increase of the mismatched over the refitted forecaster.

Caveat: in `abuja_survey` with outage length x0.5 (4 h), the calibration of step 1 cannot
reach 6 grid hours per day (the hourly failure probability would have to exceed 1 in some
hours); the generated 2025 series has 8.35 h/day. That case therefore also changes the
supply level, not only the outage length.

## 6. Model predictive control (milestone 4, RQ2)

Code: `src/mpc.py` (MILP, controller, horizon sources), `src/experiments.py` (one strategy x
scenario x year through the shared simulator), `src/tune_mpc.py` (weights chosen on 2024),
`src/run_mpc.py` (2025 main runs, T3, F2, F3), `src/figures.py` (report figure style).
Parameters: `config.MPC` and `config.MPC_WEIGHTS`.

### 6.1 Receding horizon

Every hour t the controller solves a MILP over a horizon of one-hour steps k = 0 .. H-1
and applies only step 0 (brief 6.4).

- **MPC-F:** step 0 is the hour being decided, with the *measured* PV, critical and
  non-critical load and grid state (0/1) from the Observation (section 4.1, "perfect
  nowcast"). Steps 1 .. 24 are the milestone-3 forecasts issued at t: PV, critical load,
  non-critical load and P(grid on) = pi. So H = 25 (the "24 h horizon" of the brief is the
  24 forecast hours after the current one).
- **MPC-PF:** the same MILP; steps 1 .. 47 hold the *actual* PV, loads and grid state
  (pi = 0 or 1); H = 48 (brief 6.5).
- Horizons stop at the end of the simulated year: no data from the next year is used
  (2024 runs never see 2025). Near the year end the horizon gets shorter. For the last 23
  hours of 2025 no new forecast can be issued (the forecaster needs the 24 hours after the
  issue hour to exist in the data frame), so the forecast issued at 2025-12-30 23:00 is
  reused for its remaining hours (stale but issued in the past: no leakage).
- Forecasters: for 2024 (tuning) the "validation" fits (2021-2023); for 2025 the "final"
  fits (2021-2024). The forecasts of a whole year are computed up front with the batch
  method `predict_matrix`, which the milestone-3 test shows to equal the hourly
  `forecast()` call that only sees data up to the issue hour.

### 6.2 MILP as implemented

Sets and data, for each step k: PV[k], Lc[k], Ln[k] (kW, = kWh per step), pi[k]. Plant
(section 3): Emin = 0.512 kWh, Emax = 5.12 kWh, eta_c = eta_d = 0.95, Cmax = Dmax = 2.5 kW,
Cac = 2.5 kW (AC charging), Gmax = 3.0 kW, Ygen = 2.2 kW, m = 0.30, fuel F0 = 0.338 L/h per
rated kW and F1 = 0.299 L/kWh. e0 = stored energy now (clipped to [Emin, Emax] against
float noise); u_prev = 1 if the generator ran last hour.

Variables (k = 0 .. H-1; all continuous ones >= 0): q curtailed PV; g grid import;
p generator output; u generator on (binary); s generator start (binary); d battery
discharge; c_pv, c_g, c_u battery charging from PV, grid and generator; w generator output
dumped (forced by the minimum load); r non-critical shed; x unmet critical; z reserve
shortfall; e[0 .. H] stored energy, Emin <= e <= Emax.

Constraints, every k:

    PV[k] - q + g + p + d = Lc[k] + Ln[k] - r - x + c_pv + c_g + c_u + w     (balance)
    e[0] = e0;   e[k+1] = e[k] + eta_c (c_pv + c_g + c_u) - d / eta_d       (battery)
    g <= Gmax * pi[k]                                       (grid under uncertainty)
    m Ygen u <= p <= Ygen u;   s[k] >= u[k] - u[k-1]  (u[-1] = u_prev)      (generator)
    c_pv + c_g + c_u <= Cmax;   c_g + c_u <= Cac;   d <= Dmax               (power limits)
    q <= PV[k];  c_pv <= PV[k] - q;  c_g <= g;  c_u + w <= p                 (flow labels)
    r <= Ln[k];  x <= Lc[k]
    e[k+1] >= Emin + R[k] - z                                    (soft outage reserve)

Outage reserve (the brief's recommended form, made soft):

    R[k] = min( Emax - Emin,  (1/eta_d) * sum_{j=k+1}^{min(k+N, H-1)} Lc[j] (1 - pi[j]) )

i.e. the critical energy needed, at the end of step k, for the outage hours expected in
the next N hours; hours beyond the horizon are not counted.

Objective (NGN):

    min  sum_k [ c_grid g + c_fuel (F0 Ygen u + F1 p) + c_start s + c_wear d
                 + VOLL_c x + VOLL_n r + c_res z ]  -  v_term e[H]

with c_grid the scenario tariff, c_fuel NGN 1,596.25/L, c_start NGN 200, c_wear NGN 44.16
per kWh discharged, VOLL_c NGN 10,000/kWh, VOLL_n NGN 1,000/kWh (section 3), c_res the
reserve penalty and v_term = terminal factor x c_grid (both chosen on 2024, 6.4).

Notes on the formulation:
- The three charging flows are separate only so that the plan can be turned into the
  simulator's setpoints. No binary is used to forbid charging and discharging in the same
  hour: doing both only loses energy and adds wear, and surplus can be curtailed (q) or
  dumped (w) at no cost, so it is never optimal.
- `g <= Gmax * pi` is the brief's "expected availability" form. For pi between 0 and 1 it
  lets the plan count on a fraction of the grid in every uncertain hour, which is
  optimistic for long outages; the reserve and the terminal value counter this.
- With N hours of high outage probability ahead the reserve also binds *during* an
  outage (pi stays low after the grid has gone off), so a large reserve penalty makes the
  MPC run the generator to protect the battery instead of using it. This is why the
  penalty is a tuned weight with 0 among the candidates (6.4).
- MPC-PF has no reserve (penalty 0): with perfect foresight it is not needed.

### 6.3 From plan to setpoints, solver and fallback

Step 0 of the solved plan becomes the simulator Setpoints: `gen_on = u[0]`,
`grid_charge_kw = c_g[0]`, `gen_charge_kw = c_u[0]`, `shed_noncritical_kw = r[0]`,
`charge_soc_target = 1.0`, and, when the grid is on, `grid_import_max_kw = g[0]` (the
battery then covers the load that the capped grid does not; section 4.2). Because step 0
uses the measured values, the simulated hour equals the planned hour 0 (tested); the grid
backup step of the simulator only acts if a plan is numerically off.

Solver: HiGHS 1.16 (highspy) through Pyomo 6.11 `appsi` (`appsi_highs`), `threads = 1`,
`mip_rel_gap = 0.01`, `time_limit = 10 s` per solve. The Pyomo model is built once per
horizon length with mutable parameters and re-solved every hour (persistent interface).
If a solve returns no feasible solution (or errors), the hour falls back to RB-LF; a
solve stopped by the time limit with a feasible solution uses that solution. Every solve
is logged (status, objective, MIP gap, wall time, fallback) in
`results/mpc/solve_logs/` (not in git); the counts are in T3.

### 6.4 Choosing the weights on 2024 (never 2025)

`python -m src.tune_mpc` simulates the **whole 2024 validation year** for every scenario
with every combination of `config.MPC["tuning_grid"]` (design-choice ranges, ASSUMPTION):
reserve penalty {0, 100, 300, 1,000, 3,000} NGN per kWh below the reserve per hour;
reserve look-ahead N {4, 12} h (irrelevant when the penalty is 0); terminal factor
{1, 2, 4} x grid tariff. That is 27 MPC-F runs per scenario. MPC-PF runs only the three
terminal factors (no reserve). MPC-F uses the forecasters fitted on 2021-2023. Score:
operating cost + all penalties (unmet critical, shed non-critical, starts) of the 2024
simulation; lowest wins, the first in grid order on a tie (terminal factors 2 and 4 often
tie). Weights are chosen **per scenario**, as an installer would set them per site. All
120 runs: `results/mpc/tuning_2024.csv`; winners copied into `config.MPC_WEIGHTS`.

| Scenario | MPC-F reserve penalty (NGN/kWh/h) | N (h) | Terminal factor | v_term (NGN/kWh) | MPC-PF terminal factor | 2024 cost + penalties MPC-F / RB-LF (NGN) |
|---|---|---|---|---|---|---|
| lagos_bandA | 300 | 12 | 2 | 419.00 | 1 | 124,936 / 293,569 |
| lagos_bandB | 1,000 | 12 | 2 | 124.96 | 1 | 96,290 / 107,198 |
| abuja_bandB | 100 | 12 | 1 | 63.35 | 1 | 64,508 / 98,178 |
| abuja_survey | 300 | 12 | 2 | 126.70 | 2 | 124,215 / 219,505 |

N = 12 h won everywhere a reserve was used. The largest penalty (3,000) never won: it
makes the controller run the generator during outages to keep the battery above the
reserve (6.2). No 2024 tuning run needed a fallback; the slowest 2024 run had a p95 solve
time of 23.7 ms.

### 6.5 Main runs (2025) and outputs

`python -m src.run_mpc`: 4 scenarios x 4 strategies for 2025, all through
`simulator.run` with the same inputs and prices; the 16 runs are spread over the CPU cores
with `multiprocessing` (HiGHS itself single-threaded). About 3 minutes on the development
laptop (8 cores). Every run passes `check_run` (energy balance < 1e-6 kWh every hour, SOC
within bounds).

- **T3** `results/report_pack/tables/T3_annual_results.csv`: section-8 metrics per scenario
  and strategy, savings vs RB-LF and RB-CC, share of the perfect-foresight saving
  captured = (RB-LF cost - cost) / (RB-LF cost - MPC-PF cost) x 100 (empty when MPC-PF is
  not cheaper than RB-LF), penalties and cost + penalties, solver statistics (solve time
  p50/p95/max, non-optimal solves, fallbacks). The solve times come from the parallel run;
  the single-process edge benchmark is milestone 6. Full metric set:
  `results/annual_results_2025.csv`.
- **F2** `figures/F2_dispatch_3day.png`: RB-LF vs MPC-F in `abuja_survey` (the scenario where
  the generator matters), panels SOC, grid import, generator output, unmet critical load,
  grid-off hours shaded. The window is chosen by a fixed rule, not by eye: the 3 calendar
  days of 2025 with the most RB-LF generator hours (earliest on a tie): 10-12 September 2025.
- **F3** `figures/F3_annual_cost.png`: annual operating cost by scenario and strategy; MPC
  bars are labelled with the cost change vs RB-LF.
- Figure style (`src/figures.py`, format in `config.REPORT_FIGURE`): PNG, 300 dpi, exactly
  6.3 in wide (1890 px; constrained layout, saved without cropping, so the 7 pt text is
  7 pt when the figure is inserted at 6.3 in), Arial (found on the development Mac; the
  code falls back to Liberation Sans, then DejaVu Sans, and prints the font used), greys
  and hatching only, gridlines behind the data, no titles.

### 6.6 Simulator change in this milestone

A deficit left after step 7 that is below the numerical tolerance (1e-9 kW,
`config.SIMULATION["deficit_tolerance_kw"]`) is now treated as rounding noise, not unmet
critical load. Before, MPC-PF (which plans the battery down to exactly SOC min) showed 4-7
"hours with unmet critical load" of 1e-17 to 2e-15 kW. The noise stays in the balance
residual (< 1e-6 kWh). The rule-based results did not change (maximum difference 0.0).

## 7. Sensitivity analysis (milestone 5, RQ3)

Code: `src/sensitivity.py` (what each variant changes), `src/run_sensitivity.py` (runs,
table T4, figure F4), `src/figures.py` (F4). Run with `python -m src.run_sensitivity`
(about 35 minutes on the 8-core development laptop; 160 simulated years). Parameters:
`config.SENSITIVITY` plus the sensitivity lists already in config (petrol price, outage
length and evening factor, fridge use factor, battery, PV).

### 7.1 Design

- **One factor at a time** (brief 7). Every other parameter stays at its reference value.
- **Two representative scenarios** (`config.SENSITIVITY["scenarios"]`, a design choice):
  `lagos_bandB` (NERC Band B customer: cheap grid, about 16 h/day, short outages; the
  scenario with the smallest MPC-F saving once penalties are counted) and `abuja_survey`
  (the PeopleSuN reality: 6 h/day, long outages, the generator matters).
- **Whole 2025 test year** for every run (not the four representative months): the run
  time allowed it.
- **Same simulator, same strategies:** RB-LF, RB-CC, MPC-F and MPC-PF, all through
  `experiments.simulate_with` -> `simulator.run`, with `check_run` (energy balance < 1e-6
  kWh every hour, SOC within bounds) on every run.
- **Nothing is re-tuned.** The MPC weights are those chosen on 2024 for the scenario
  (`config.MPC_WEIGHTS`, section 6.4). The terminal value is terminal factor x tariff,
  so it follows the tariff when the grid band changes. No setting is chosen on 2025.
- **Reference check:** the reference variant reproduces the main 2025 results of T3 for
  all four strategies (the runner prints the largest cost difference; it was 0 NGN), and
  its forecast errors reproduce T2.

### 7.2 Factors and levels

| Factor | Levels | What changes in the simulation |
|---|---|---|
| Petrol price | NGN 1,200 / **1,596.25** / 2,000 / 2,500 per L | price used in the cost and in the MILP objective |
| Grid band and tariff | Band A (20 h/day, NGN 209.50) / **B** (16 h/day, NGN 62.48 Lagos, 63.35 Abuja) / C (12 h/day, NGN 45.80 Lagos, 51.79 Abuja); `abuja_survey`'s reference is its own 6 h/day at the Band B tariff, so A, B and C are all variants there | grid series regenerated for the band's NERC minimum hours (mean outage length of the scenario kept); tariff of that band and site (`config.TARIFF_NGN_PER_KWH`) |
| Mean outage length | x0.5 / **x1** / x2 | grid series regenerated, same target hours |
| Evening outage factor | 1.0 / **1.5** / 2.0 | grid series regenerated, same target hours |
| Fridge use factor | 1.2 / **1.5** / 1.8 | load series regenerated |
| Battery capacity | 2.56 / **5.12** / 10.24 kWh | plant capacity (SOC limits 10-100 % of it) |
| PV size | 1.1 / **2.2** / 3.3 kWp | PV and clear-sky PV scaled linearly by kWp / 2.2 |
| Forecast quality (MPC-F only) | ML (reference) / actual + noise 0, 5, 10, 20 % / perfect PV, load and grid | what MPC-F plans with |
| Outage-model mismatch (MPC-F only) | the five cases of milestone 3 (`config.OUTAGE_MISMATCH`): length x0.5, x2; evening 1.0, 2.0; length x2 with evening 2.0 | grid forecaster fitted on the reference series, tested on the changed series |

Bold = reference. Levels come from the brief (section 7); bands D and E are left out
(`config.SENSITIVITY["grid_bands"]`, ASSUMPTION, run time).

### 7.3 How changed inputs are regenerated

- Inputs are regenerated with the step-1 modules and **the step-1 seeds**: grid with
  `outages.simulate_grid(index, target hours, mean outage length, build_inputs.grid_seed)`
  for all of 2021-2025, load with `load_profile.generate_load(weather, build_inputs.load_seed,
  use_factor)`. At the reference values both reproduce the scenario files exactly (tested).
  `load_profile` gained an optional `use_factor` argument for this (default from config;
  the random draws do not depend on it, so the critical load scales exactly by
  use factor / 1.5).
- Because the same random numbers are reused, the grid variants differ only through the
  outage parameters, not through a new random draw (common random numbers).
- Mean outage length x0.5 in `abuja_survey` (4 h): the step-1 calibration cannot reach 6
  grid hours per day (section 5.5); the regenerated 2025 series has more grid hours (T4
  column `test_grid_h_per_day`), so this level also changes the supply level.

### 7.4 What MPC-F forecasts with in each variant

- Default: the milestone-3 models fitted on 2021-2024 (stage "final").
- Grid series changed (band, outage length, evening factor): the Markov grid model is
  **refitted on 2021-2024 of the new series** (the forecaster has learnt the new
  behaviour). Counting transitions is not tuning; Laplace alpha stays 1.
- **Outage-model mismatch:** the grid model stays the one fitted on the reference series
  (brief 6.3). T4 gives, for these rows, the MPC-F saving with the mismatched forecaster
  (`mpc_f_saving_vs_rb_lf_pct`) and with the refitted one
  (`mpc_f_refitted_saving_vs_rb_lf_pct`), both against RB-LF on the same changed series.
- Fridge use factor: both load models are **refitted on 2021-2024 of the new load with
  the hyperparameters chosen in milestone 3** (no new tuning). Gradient-boosted trees
  cannot extrapolate to a 20 % higher load level, so keeping the old models would test
  an obviously broken forecaster rather than the shop.
- PV size: the PV model was fitted at 2.2 kWp. Its inputs are scaled back to 2.2 kWp and
  its forecast is scaled by kWp / 2.2 (linear PV scaling, as in step 1).
- **Forecast quality:** PV and load forecasts are replaced by the actual future values
  plus Gaussian noise, `forecast = max(0, actual + N(0, sd))` with
  `sd = level x kWp` for PV (only in hours with clear-sky PV > 0; 0 at night) and
  `sd = level x (2021-2024 mean of the component)` for critical and non-critical load.
  Levels 0, 5, 10, 20 % (`config.SENSITIVITY["forecast_noise_levels"]`, ASSUMPTION,
  chosen to bracket the ML errors of T2). The sd is the same at every lead
  (ASSUMPTION; real errors grow with lead). Noise is drawn once per run with seed
  SEED + 300 + level number. P(grid on) stays the Markov forecast, except in the level
  "perfect PV, load and grid", where it is the actual 0/1 state (a 24 h perfect-foresight
  forecast with the MPC-F weights and reserve, unlike MPC-PF's 48 h). Hour 0 is still the
  measured hour (section 6.1). This is an oracle experiment by design (brief 7): it uses
  the actual future on purpose and is not a forecaster.
- The realised forecast errors of each forecast-quality level are reported in T4
  (`forecast_pv_nmae_pct`: % of kWp over sunny target hours; `forecast_load_nmae_pct`:
  total load, % of mean load; same definitions as T2).

### 7.5 Battery-size assumption

Battery variants change only the capacity. The charge/discharge power limits stay 2.5 kW
(the inverter's AC charging limit and the reference battery's recommended power), and
the wear cost per kWh discharged stays NGN 44.16 (price assumed proportional to capacity,
for example two 5.12 kWh units for 10.24 kWh). ASSUMPTION: no datasheet of a 2.56 kWh unit
of the same family was checked; 2.5 kW is about 1C for it.

### 7.6 Outputs

- **T4** `tables/T4_sensitivity.csv`: one row per scenario x factor x level (each factor
  block starts with the reference row). Columns: the test-year grid hours, mean outage
  length, load and PV of that variant; forecast errors (forecast-quality rows and the
  reference); annual cost of RB-LF, RB-CC, MPC-F, MPC-PF; MPC-F saving vs RB-LF and vs
  RB-CC, saving vs RB-LF on cost + penalties, MPC-PF saving, share of the PF saving
  captured; unmet critical load, shed non-critical load, generator hours, litres and
  emergency (fallback) generator hours, battery cycles and solver fallbacks.
- **F4** `figures/F4_sensitivity.png`: one panel per scenario; bars = MPC-F saving vs
  RB-LF on operating cost for each non-reference level; dots = the same saving with
  penalties; dashed line = the reference set-up; for the mismatch rows the bar is the
  refitted forecaster and a hollow diamond the mismatched one. Same style as F2/F3
  (6.3 in wide, 300 dpi, greyscale, no title).
- Every run and every metric: `results/sensitivity/sensitivity_runs.csv`.

### 7.7 Diagnostic run (not a result, not used to choose anything)

To explain why some "better information" levels made MPC-F *more* expensive, five MPC-F
runs were repeated with the outage-reserve penalty set to 0 (all else unchanged). This
was done after the 2025 results existed, so it is a diagnostic only: no setting was
changed and nothing in T4 comes from it. Script not kept in the repository.

| Case (2025) | MPC-F cost, chosen weights (NGN) | MPC-F cost, reserve penalty 0 (NGN) | Generator hours (chosen / 0) |
|---|---|---|---|
| lagos_bandB reference (penalty 1,000) | 79,663 | 184,417 | 8 / 81 |
| lagos_bandB PV 1.1 kWp | 167,379 | 950,155 | 39 / 577 |
| abuja_survey reference (penalty 300) | 100,163 | 409,933 | 15 / 236 |
| abuja_survey mean outage x2 (refitted) | 197,148 | 453,715 | 71 / 266 |
| abuja_survey perfect PV, load and grid | 154,663 | 64,619 | 36 / 1 |

Reading: with the ML (probabilistic) grid forecast the reserve is essential; without it
MPC-F empties the battery while the grid is on and is caught by outages. With a perfect
(0/1) grid forecast the same reserve over-protects: during a known outage every hour
asks for 12 h of freezer energy, so the generator runs to keep the battery above it. The
reserve weight chosen on 2024 therefore suits the ML forecaster, not forecasts in general.
In no case did the generator run while the grid was on.

## 8. Edge benchmark (milestone 6, RQ4)

Code: `src/edge_benchmark.py` (one timed run, worker mode), `src/run_edge_benchmark.py`
(all runs, the container check, T5, F5), `src/figures.py` (`tradeoff_figure`), and
`mpc.LiveForecastHorizon`. Parameters: `config.EDGE_BENCHMARK`; solver settings unchanged
(`config.MPC["solver"]`: HiGHS `threads = 1`, `mip_rel_gap = 0.01`, `time_limit = 10 s`).
Run: `python -m src.run_edge_benchmark` (about 17 minutes).

### 8.1 Machine and software (all timings in T5 come from this machine)

- Development laptop: **Apple M1 Pro**, 8 logical cores, 16 GB memory, macOS 26.4.1
  (arm64). This is **not** a Raspberry Pi; no Raspberry Pi was measured and no scaling
  factor is applied (none with a cited benchmark source was used).
- Python 3.13.18; numpy 2.5.5, pandas 3.1.1, scikit-learn 1.9.1, scipy 1.18.1,
  joblib 1.6.0, threadpoolctl 3.8.0, Pyomo 6.11.0, highspy (HiGHS) 1.16.0, psutil 7.2.2.
  Recorded by the run in `results/edge/machine.json` and in every run summary.

### 8.2 Protocol

- Every strategy x scenario (4 x 4) simulates the whole 2025 test year (8,760 hours)
  through the same plant simulator as the main runs, with the same 2024-chosen weights.
- **One run at a time**, each in a **new Python process** (so memory figures do not mix),
  with one thread: HiGHS `threads = 1`, and `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`,
  `MKL_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS` = 1 plus `threadpoolctl` limits for numpy /
  scikit-learn. Each run checks and records the largest library thread pool (1 in every run).
  Nothing else heavy ran on the laptop during the benchmark.
- **MPC-F forecasts as a device would:** instead of the batch forecasts of the main runs,
  `LiveForecastHorizon` calls the hourly forecaster API `forecast(inputs, t)` once per hour
  (it only sees data up to hour t; loaded from the joblib files of the "final" fit). The
  forecasts are the same as the batch ones (tested), and so are the results: the annual
  cost of every run equals T3 (`cost_diff_vs_t3_ngn` = 0 in all 16 runs).
- Per hour the run records: the **decision time** (wall time of the whole
  `controller.decide()` call: forecast + writing the horizon into the Pyomo model +
  HiGHS solve + turning the plan into setpoints), the **forecast time** (MPC-F), the
  **solve time** (`solver.solve`, including Pyomo's update of the persistent model),
  solver status, MIP gap (|objective - bound| / |objective|), fallback, and the process
  resident memory (psutil RSS, sampled after every decision). Per run: setup time
  (loading the three joblib files), first decision (includes building the MILP), RSS after
  the imports, peak sampled RSS, and the operating system's peak RSS (`getrusage`
  `ru_maxrss`, which also catches short peaks between samples).
- **Memory is the whole Python process**: libraries (pandas, Pyomo, scikit-learn, HiGHS),
  the plant simulator and five years of hourly inputs, not just the controller. All
  strategies import the same modules, so even the rule-based runs show about 220 MB. It is
  an upper bound on what the controller itself needs.
- **Model file sizes:** the three joblib files MPC-F loads (PV and load models of the
  site, Markov grid model of the scenario).
- **Lines of code:** `results/edge/lines_of_code.csv` counts every `src/` file (all lines,
  and code lines = not blank and not a comment line; docstrings counted). T5 gives the code
  lines a device would need per strategy: RB = `rule_based.py` + `config.py`; MPC-F =
  `mpc.py`, `forecasting.py`, `forecast_features.py`, `rule_based.py` (fallback),
  `config.py`; MPC-PF = `mpc.py`, `rule_based.py`, `config.py`. The simulator, the
  experiment runners and the figures are not counted (on a device the real plant replaces
  the simulator). config.py includes all study parameters, so the counts are generous.

### 8.3 Container run (brief 6.7): NOT RUN

The brief asks for a two-week repeat in `docker run --cpus=1 --memory=1g` on
`python:3.13-slim` (arm64 on this Mac). Docker (client 29.6.2) is installed, but **its daemon was
not running** when the benchmark ran ("Cannot connect to the Docker daemon"), so the
container run was **skipped**; T5 has a row marked "NOT RUN" with no numbers. Nothing was
estimated in its place. The code for it is in place but has not been executed: with
Docker Desktop started, `python -m src.run_edge_benchmark --docker-only` runs MPC-F on
`abuja_survey` for the 336 hours from 1 July 2025 (start of the worst grid month in the
PeopleSuN survey; ASSUMPTION, design choice) inside the container (pip installs the
laptop's exact package versions, so the joblib models load), runs the same window on the
laptop for comparison, and rebuilds T5 and F5. The exact command is stored in
`results/edge/docker_status.json`.

### 8.4 Outputs

- **T5** `tables/T5_compute_benchmark.csv`: one row per strategy x scenario (laptop, full
  year) plus the container row. Columns: decision, forecast and solve time p50 / p95 / max
  (ms), first decision and setup time, solver status counts, non-optimal solves, solves
  that reached the time limit, fallbacks, MIP gap p50 / max, RSS after imports / peak
  sampled / OS peak (MB), library and solver threads, model file size (kB, MPC-F), code
  lines, run wall time, and the run's cost, cost + penalties, unmet critical load, shed
  non-critical load and generator hours (for F5; identical to T3).
- **F5** `figures/F5_tradeoffs.png`: y = 2025 operating cost per scenario x strategy;
  left x = median time per hourly decision (log scale, whisker to p95); right x = load not
  served (unmet critical + shed non-critical, kWh/yr), with a note that the unmet critical
  part is 0 kWh in every run. RB-LF is drawn smaller on top of RB-CC because they coincide
  in three scenarios. Same style as F2-F4 (6.3 in = 1890 px wide, 300 dpi, greyscale).
- Per-run summaries `results/edge/runs/*.json`; per-hour timings `results/edge/timing/`
  (not in git, 11 MB).

### 8.5 Results in brief (laptop, single thread; simulated plant)

- MPC-F decision time per hour: median 15.48-15.61 ms, p95 18.69-19.50 ms, max
  89.98-204.79 ms (abuja_bandB) over the four scenarios; of this, forecast inference median
  6.32-6.47 ms (p95 7.25-7.39 ms, max 38.18-159.99 ms) and HiGHS solve median 8.73-8.76 ms
  (p95 11.93-12.54 ms, max 60.07-92.74 ms). First decision (builds the MILP) 49.6-64.6 ms;
  loading the forecaster files 28.2-31.4 ms.
- MPC-PF (48 h horizon): decision median 11.82-12.20 ms, p95 14.99-16.45 ms, max
  105.48-140.92 ms. Rule-based: about 0.001 ms per decision.
- All 8,760 x 8 MPC solves: status optimal (within the 1 % gap), 0 at the 10 s time limit,
  0 fallbacks. Largest MIP gap 0.0100 (MPC-F abuja_survey), median 0.
- Memory: RSS after imports 184.1-185.9 MB; peak sampled RSS 217.4-222.4 MB in every run
  (MPC-F 220.6-222.4 MB); OS peak up to 241.8 MB (MPC-PF abuja_survey). So the process
  stays far below the 1 GB container budget of the brief, but this was measured on macOS,
  not inside the container.
- MPC-F model files: 1,793.2 kB (Lagos scenarios) and 1,443.2 kB (Abuja scenarios).
  Code lines a device needs: T5, column `controller_code_lines` (the counts include
  config.py, so they change whenever it grows; not repeated here to avoid stale numbers).
- The forecast time (6.4 ms median) is lower than the ~21 ms of milestone 3, which was
  measured with scikit-learn's default multi-threading: for one forecast at a time, one
  thread is faster than many.

## 9. Decision-support view (milestone 7, figure F6)

Brief section 6.8 asks for a minimal owner-facing "dialogue" view. It is a local Streamlit
page (`src/dss_app.py`, run with `python -m streamlit run src/dss_app.py`). Its logic is in
`src/dss.py`, which has no Streamlit code and is unit-tested. The view adds no new model.
It calls the milestone-3 forecaster and the milestone-4 MPC-F exactly as the simulation
does. All settings are in `config.DSS` and are presentation choices that change no result.

### 9.1 What happens when the owner picks an hour t (2025 test year)

1. **State.** Battery SOC at the start of t and whether the generator ran in t-1 are read
   from the saved MPC-F test-year run (`results/hourly/<scenario>_MPC-F.csv`). If that file
   is missing, SOC = `BATTERY['initial_soc']` and the generator is off. The owner can
   override the SOC with a slider.
2. **Observation.** The actual PV, load and grid state of hour t (hour 0 is measured, as
   in section 4.1).
3. **Forecast.** The model fitted on 2021-2024 (`stage="final"`) is called once through the
   hourly API `forecast(inputs, t)` (`mpc.LiveForecastHorizon`). It sees only data up to t.
4. **Load labels.** The forecaster predicts two load groups: refrigeration (freezers and
   display cooler) and "other" (lights, fan, phone charging, POS/router, security light).
   The owner can mark either group critical. `dss.relabel` sets the MILP's critical load
   Lc to the sum of the groups marked critical and the non-critical load Ln to the rest.
   Critical load can only go unserved at VOLL_c, and the outage reserve R[k] is computed
   from Lc. Non-critical load can be shed at VOLL_n. The reference labels (refrigeration
   critical) are the ones used in the whole study.
5. **Plan.** One solve of the MPC-F MILP of section 6.2 with the scenario's 2024-chosen
   weights (`config.MPC_WEIGHTS`), over 25 steps (hour 0 + 24 forecast hours). The view
   shows the first 24 steps (t to t+23).

### 9.2 What the view shows

- **Schedule** for every hour: PV used (forecast minus curtailment); grid import g; battery
  discharge d; generator output p (and on/off); shed non-critical load r; load; battery
  charging; SOC at the end of the hour; and P(grid on). After hour 0 the grid values are
  the MILP's expected values (g <= Gmax x pi), not a promise of supply.
- **Expected cost for the day** = sum over the 24 hours shown of grid tariff x g + petrol
  price x fuel(u, p) + wear cost x d. This is the same definition as `metrics.cost_terms`,
  applied to the plan. Generator starts are a penalty and are not included.
- **What to do now:** one sentence built from step 0. With the reference labels it is
  exactly the setpoint that MPC-F gave the simulator at that hour; a test checks this at
  the default hour.
- **Warnings** (tolerance `DSS['warning_tolerance_kwh']` = 1e-3 kWh, ASSUMPTION, only to
  ignore solver round-off):
  (a) the plan leaves critical load unserved (x > 0) in some hour ("critical load at
  risk");
  (b) the battery is planned below the outage reserve (z > 0), so if the grid fails then,
  the critical load depends on the generator starting;
  (c) no feasible plan (the controller would fall back to RB-LF). This never happened in
  the test year.
- **SOC trajectory** with the SOC floor, and a stacked-bar chart of the sources per hour
  (`figures.dss_schedule_figure`, greyscale like F2-F5).

### 9.3 F6 screenshot

`python -m src.dss_screenshot` starts the app headless and opens it in a real headless
browser: Playwright 1.65.2 driving the installed Microsoft Edge, or Playwright's own
Chromium if Edge is missing. It saves `figures/F6_dss_view.png`. F6 is therefore a
**browser screenshot of the running app, not a matplotlib re-drawing**. The page is 945
CSS px wide at device scale 2, so the PNG is 1890 px wide like the other figures (6.3 in
at 300 dpi). Its height is 2392 px (8.0 in at 300 dpi). The hour shown is
`DSS['default_time']`: abuja_survey, 2025-08-20 17:00, a grid-off evening when MPC-F
started the generator in the simulated test year. This hour was picked by looking at the
saved 2025 run so that the picture shows all four sources and a warning. It is a choice
of illustration and selects nothing in the model.

### 9.4 Numbers (simulated)

- F6 hour (abuja_survey, 2025-08-20 17:00, SOC 29 % from the simulated run, grid off):
  expected cost for the next 24 h NGN 2,039 (grid 258, petrol 1,781, battery wear 0);
  generator 1 h, 1.12 L; nothing shed. Do now: run the generator at 1.25 kW and charge
  the battery at 1.04 kW. Warning (b): the battery is 0.16 kWh below the reserve at 17:00.
- Load labels at the same hour: everything critical gives NGN 2,177.53 (generator 1 h,
  reserve 0.24 kWh short). Only "other" critical gives NGN 326.54, and nothing critical
  gives NGN 347.58; in both cases there is no generator and no warning, because the
  reserve is computed from critical load only. Freezers critical (reference) gives
  NGN 2,038.97.
- Warning frequency over the test year, one recommendation every 6 h (1,460 hours per
  scenario, reference labels): warning (b) in 397 (27.19 %) for abuja_survey and 95
  (6.51 %) for lagos_bandB; warning (a) in 0 for both.
- Time per recommendation (forecast + building the MILP + solve, laptop, default threads,
  same 1,460 hours): median 61.1 / 59.5 ms, p95 93.5 / 103.5 ms, max 907.0 / 714.9 ms
  (abuja_survey / lagos_bandB). This is more than the 15.5 ms of T5 because the view
  builds a new MILP for every request. These are not RQ4 benchmark numbers.

## 10. Report pack and final check (milestone 8)

Code: `src/report_pack.py` (T1, T2c, F1, `environment.txt`, `RESULTS.md`),
`src/templates/RESULTS_template.md` (the text of RESULTS.md), `src/run_all.py` (the
whole study in one command), `src/check_rerun.py` (compares a rerun with this copy),
`figures.architecture_figure` (F1). No model, parameter or result changed in this
milestone; `src/config.py` was not edited.

### 10.1 Contents of the pack

| File | What it is | Made by |
|---|---|---|
| `RESULTS.md` | one section per research question, key numbers, findings, caveats; which figures and tables are "for the report" | `report_pack` |
| `RESULTS_number_sources.csv` | the table, row filter and column behind every number of RESULTS.md, in order | `report_pack` |
| `METHODS.md` | this file | by hand, milestones 1-8 |
| `MILESTONES.md` | plain-English notes to the student after each milestone | by hand |
| `environment.txt` | Python version, OS, CPU, memory and `pip freeze` | `report_pack` |
| `rerun_check.csv` | file-by-file comparison of the clean-clone rerun with this copy (10.6) | `check_rerun` |
| `tables/T1_key_parameters.csv` | key parameters with value, unit and source | `report_pack`, from config.py |
| `tables/T2_forecast_accuracy.csv`, `T2b_outage_model_mismatch.csv` | RQ1 | `run_forecasts` |
| `tables/T2c_forecast_skill_by_lead.csv` | RQ1: skill at leads 1, 6, 12 and 24 h | `report_pack`, from `results/forecasts/by_lead_2025.csv` |
| `tables/T3_annual_results.csv` | RQ2 | `run_mpc` |
| `tables/T4_sensitivity.csv` | RQ3 | `run_sensitivity` |
| `tables/T5_compute_benchmark.csv` | RQ4 | `run_edge_benchmark` |
| `figures/F1_architecture.png` | system and DSS architecture | `report_pack` |
| `figures/F2` to `F6` | dispatch, annual cost, sensitivity, trade-offs, DSS screenshot | milestones 4-7 |

### 10.2 Where the brief's METHODS items are (brief, section 10)

| Item | Section of this file |
|---|---|
| Every parameter with source or ASSUMPTION | 3 (reference system), 2 (inputs), 4.3, 5, 6.4, 7.2, 7.5, 9; all values with sources in `tables/T1_key_parameters.csv` and `src/config.py` |
| Exact MILP as implemented | 6.2 (and 6.3 for plan to setpoints) |
| Rule-based logic | 4.3 |
| Forecasting features and models | 5.1-5.3 |
| Outage model | 2.3 (generation) and 5.2 (forecaster) |
| Data years and splits | 1, 5.3, 6.4 |
| Software and versions | 8.1 and `environment.txt` (10.5) |
| Benchmark machine | 8.1 |

### 10.3 T1, T2c and F1

- **T1** is generated from `src/config.py` by `report_pack.t1_rows()`: every value is read
  from config at run time (lists are joined with " / "), so T1 cannot drift from the code.
  The source column repeats the source recorded in config.py, shortened, or says
  ASSUMPTION where config does (a test checks a sample of both).
- **T2c** takes the rows of `results/forecasts/by_lead_2025.csv` (milestone 3) at leads 1,
  6, 12 and 24 h (a presentation choice) and adds, for PV, the RMSE skill against
  climatology at the same lead: 100 x (1 - RMSE / RMSE of climatology). It adds no new
  forecast.
- **F1** (`figures.architecture_figure`) is a block diagram drawn with matplotlib in the
  report style (6.3 in = 1890 px wide at 300 dpi, Arial, greys). It labels the parts by
  Sprague's DSS framework (data, models, dialogue) and marks with a dashed frame what
  would run on the edge device (forecasters, MPC-F, owner view). Box positions and
  wording are presentation choices in `figures.py`.

### 10.4 How RESULTS.md is tied to the tables

RESULTS.md is not typed by hand. Its text is `src/templates/RESULTS_template.md`, where
every number is a placeholder naming a table of the pack, the rows and the column, for
example `{{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}}`.
A placeholder must match exactly one row, or use `min`, `max`, `sum` or `count` over the
matching rows (used for ranges such as "median 15.48-15.61 ms over the four scenarios").
`report_pack.render` fills them from the CSV files and stops with an error if a row is
missing or ambiguous, or if the template contains a decimal or thousands-separated number
typed outside a placeholder. Every filled number is listed with its table, rows and
column in `RESULTS_number_sources.csv`. Plain integers in the prose (years, "24 h",
"4 x 4") are not placeholders. Rounding is done only when the number is printed.

### 10.5 Software and environment

`environment.txt` holds the Python version (3.13.18, CPython), OS
(macOS-26.4.1-arm64), CPU (Apple M1 Pro, 8 logical cores), memory (16 GB) and the full
`pip freeze` of the project's virtual environment. Main packages: numpy 2.5.5, pandas
3.1.1, scikit-learn 1.9.1, scipy 1.18.1, pvlib 0.16.1, Pyomo 6.11.0, highspy (HiGHS)
1.16.0, matplotlib 3.11.2, joblib 1.6.0, psutil 7.2.2, streamlit 1.67.0, playwright
1.65.2, pytest 9.2.0, ruff 0.17.6. (Correction: section 2.1 said pvlib 0.13 before this
milestone; the installed and used version is 0.16.1.)

### 10.6 One command for the whole study, and the clean-clone rerun

`python -m src.run_all` runs, in order and each in a new process: `build_inputs`,
`run_baselines`, `run_forecasts`, `tune_mpc`, `run_mpc`, `run_sensitivity`,
`run_edge_benchmark`, `dss_screenshot`, `report_pack` (about 2.5 hours on the development
laptop). It stops at the first failing step. `--from`, `--only`, `--skip` and `--list`
select steps. `tune_mpc` now ends by checking that `config.MPC_WEIGHTS` equals the 2024
winners it has just computed, and stops the chain if not, so later steps never use stale
weights.

**Clean-clone rerun (2026-11-30; corrected 2026-12-01 after the independent review).** A
fresh clone of the repository (the same `src/` and `tests/` as the milestone-8 commit
`0910698`; it was cloned from a work-in-progress commit later folded into `0910698`) had
its `results/` folder deleted, and `python -m src.run_all --skip report_pack` was run from
scratch (all 8 steps finished, exit 0, about 2.5 hours). `python -m src.check_rerun` then
compared all 94 output files with this copy (`rerun_check.csv`):

- 52 files identical value for value, including every input file, the forecast-accuracy
  tables (T2, T2b), T4 and the sensitivity tables.
- 27 files identical apart from timing and memory columns, including T3 (its only
  differing column is the solve time) and every MPC solve log.
- `mpc/tuning_2024.csv`: `cost_plus_penalties_ngn` differs by at most 7e-12 NGN and
  `unmet_critical_kwh` by at most 7e-16 kWh (floating-point rounding); the same weights won.
- **Not reproduced: one MPC-PF solve in the edge benchmark.** In the rerun's
  `edge/runs/laptop_abuja_bandB_MPC-PF.json`, 1 of 8,760 solves ended with HiGHS status
  `maxTimeLimit` and used the RB-LF fallback (`fallbacks` 1; main copy 0); the annual cost
  came out the same. The cause is the laptop going to sleep, not solver effort. The
  measured solve time of that hour was short (all solves under 133 ms, so
  `solves_at_time_limit`, which counts measured times of 10 s or more, stayed 0). The
  macOS power log (`pmset -g log`) shows the laptop asleep from 18:05:06 to 18:20:10, inside
  that run (its result file was written at 18:20:38). The benchmark's clock
  (`time.perf_counter`) stops during sleep, but the clock HiGHS checks for its 10 s limit
  does not, so the solve in progress "timed out". Since milestone 9, `run_all` reminds the
  user to run it under `caffeinate -i`, which keeps a Mac awake.
- `edge/lines_of_code.csv` and the code-lines column of T5 differed because the main
  copy's line counts predated the milestone 7-8 files; they were rebuilt here from the
  same benchmark runs. Memory columns (`rss`, `_mb`) are treated as timing by
  `check_rerun`, so peak memory is not part of the reproducibility check.
- F5 and F6 differ in pixels only (F5 plots timings; F6 is a browser screenshot).
- 8 report-pack files were not in the rerun because `report_pack` was skipped there; they
  are rebuilt from the tables above by `python -m src.report_pack`.

Conclusion: every simulated result (inputs, forecasts, costs, sensitivity) was
reproduced exactly from the code, the cached NASA POWER files and the PeopleSuN data with
seed 42. Timing and memory vary between runs, and the one solver fallback above shows that
solver status can depend on the machine's state (here, sleep), not on the model.

## 11. Milestone 9: solar-first baseline (RB-SBU) and review fixes (2026-12-01)

### 11.1 Why

The student asked for a third baseline after milestone 4 showed that most of MPC-F's
saving is PV that the grid-first rules waste. RB-SBU tests whether an inverter's own
solar-first setting gets that saving without forecasts.

### 11.2 The rule (`src/rule_based.py`, `SolarBatteryFirst`; parameters `config.SBU`)

Source: Growatt SPF 3500/5000 ES User Manual EN (2021-09), the reference inverter's
manual (URL in `config.py`). Program 01 "SBU priority": "Solar energy provides power to
the loads as first priority. If solar energy is not sufficient ..., battery will supply
power to the loads at the same time. Utility provides power to the loads only when
battery voltage drops to either low-level warning voltage or the setting point in
program 12." In Li mode, programs 12 and 13 are SOC points: back to utility at 50 %
(default; range 6-95 %), back to battery mode at 95 % (default; range 10-100 %).

- Grid on, battery mode: PV, then the battery serve the load; the grid covers only what
  the battery cannot (its 2.5 kW limit, or SOC at the program-12 point). The inverter
  switches the moment SOC crosses the point; with hourly steps the rule lets the battery
  cover the load only down to that point within the hour (grid import cap), so SOC does
  not overshoot below 50 % (tested).
- Grid on, grid ("line") mode, entered at 50 % SOC: the grid serves the load; the rule
  returns to battery mode once SOC reaches 95 %.
- Program 14 (charger source priority) = "Only Solar": the grid never charges the battery.
  ASSUMPTION: the manual's default could not be read from the PDF text. "Only Solar" is the
  usual pairing with SBU; the other option ("Solar first": the grid charges when there is
  no PV) is tried in T3b.
- Grid off: RB-LF's generator rule (start at 30 % SOC, stop once PV covers the load).
  Like RB-LF, the generator serves the load only.
- No tuning on 2025: the manual's defaults were fixed before any run. On 2024 only,
  `run_baselines` tries back-to-grid points 20/30/50/70/90 % with both charger priorities
  (table T3b). In the three Band B scenarios no setting is cheaper than RB-LF. In
  lagos_bandA the 50 % default is the best setting.

### 11.3 What was rerun

RB-SBU joins `experiments.STRATEGIES`, so `run_baselines`, `run_mpc` (T3, F3),
`run_sensitivity` (T4, F4; 195 runs) and `run_edge_benchmark` (T5, F5) were rerun on
2026-12-01, under `caffeinate -i`. Neither the MPC weights nor the forecasters depend on
the baselines, so `tune_mpc` and `run_forecasts` were not rerun. MPC-F and MPC-PF costs
in T3 are identical to milestone 8. The sensitivity reference rows reproduce T3 exactly,
and every benchmark run reproduces its T3 cost (`cost_diff_vs_t3_ngn` = 0). All
70,080 benchmark MPC solves were optimal, with no fallbacks (the sleep fallback of section 10.6 did
not recur). New columns: `saving_vs_rb_sbu_pct` (T3), and `rb_sbu_cost_ngn` and
`mpc_f_saving_vs_rb_sbu_pct` (T4). Figures: F3 cuts the one very tall bar (RB-SBU,
abuja_survey) and writes its value on it; F5's cost axis is logarithmic.

### 11.4 Review fixes (independent review of milestone 8)

- `report_pack` checks every worded claim of RESULTS.md (e.g. "cheaper than all three
  rules", "no rule sheds any") against the tables and stops if one no longer holds
  (`claims()`; also a test). A test also checks that RESULTS.md matches a fresh render.
- Clearer errors for a wrong table, column or empty cell in a placeholder, and for a
  placeholder split over two lines.
- T1 now lists the rule thresholds, the RB-SBU settings, the grid hours, outage length and
  tariff band of each scenario, and the MPC-PF terminal factor. T1's values are read from
  config; its source texts are typed in `report_pack.t1_rows()`.
- `check_rerun` excuses a differing docker command only if it differs by the project
  folder alone.
- `run_all` prints which step failed and how to restart from it, refuses an empty
  selection, and reminds the user about `caffeinate`.
- RESULTS wording: RQ1 finding 4 is limited to mismatches within the same Markov model
  family. RQ3 finding 4 is limited to outages twice as long. RQ4 finding 4 now says the
  MPC-F/MPC-PF gap comes from information, horizon and weights. METHODS 8.5 points to
  T5 for code lines. METHODS 10.6 is corrected (see there).
