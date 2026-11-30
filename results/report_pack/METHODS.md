# Methods log

Running record of how the simulation was built. It becomes the report pack's `METHODS.md`
(brief, section 10). Every parameter value is in `src/config.py` with its source; this file
explains the choices. **All results are simulated, not measured.**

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
- PVWatts-style chain in pvlib 0.13: sun position at mid-hour; Hay-Davies transposition
  to a 10 deg south-facing plane; Faiman cell temperature; PVWatts DC model with
  gamma = -0.35 %/C (JA Solar JAM72S30-550/MR datasheet); 14.08 % system losses and a 96 %
  nominal inverter efficiency (PVWatts v5 defaults, Dobos 2014).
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
  worst residual was 4.4e-16 kWh.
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
