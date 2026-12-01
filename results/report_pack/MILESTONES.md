# Milestone notes for the student

Short plain-English notes after each milestone: what was built, the key numbers, and
anything that looked wrong. All results are **simulated, not measured**.

## Milestone 2: plant simulator and rule-based baselines

**What was built**
- A plant simulator (`src/simulator.py`). Every strategy runs through it. Each hour the
  controller sees the grid state, battery level, PV and load, and says what it wants:
  generator on/off, how much to charge from grid or generator, any load to drop, and
  (new after verification) the most it wants to take from the grid. The simulator then
  applies these in a fixed order: PV, grid, generator, battery, grid backup, an emergency
  generator start, and finally load shedding. It checks every hour that energy in equals
  energy out and that the battery stays between 10 % and 100 %.
- The two rule-based controllers (`src/rule_based.py`): load following (RB-LF) and cycle
  charging (RB-CC), as typical installers set them.
- A metrics module (`src/metrics.py`) that turns a year of hourly results into the
  section-8 numbers. Later milestones reuse it.
- 37 new tests (51 in total, all passing). They cover the energy balance, battery limits,
  fuel use, and the rules on hand-made cases.
- Results: `results/annual_baselines.csv`. Run it with `python -m src.run_baselines`
  (about 3 seconds).

**Key numbers, 2025 test year**

| Scenario | Strategy | Cost NGN/yr | Grid | Fuel | Battery wear | Gen hours | Litres | Unmet critical kWh |
|---|---|---|---|---|---|---|---|---|
| lagos_bandA | RB-LF = RB-CC | 290,259 | 280,132 | 0 | 10,127 | 0 | 0 | 0 |
| lagos_bandB | RB-LF = RB-CC | 102,947 | 83,257 | 0 | 19,690 | 0 | 0 | 0 |
| abuja_bandB | RB-LF = RB-CC | 100,519 | 80,521 | 0 | 19,998 | 0 | 0 | 0 |
| abuja_survey | RB-LF | 195,745 | 66,011 | 87,028 | 42,706 | 58 | 54.52 | 0 |
| abuja_survey | RB-CC | 204,698 | 64,403 | 97,487 | 42,807 | 50 | 61.07 | 0 |

- In `abuja_survey`, RB-CC costs **4.57 % more** than RB-LF. Its generator works harder
  (average load 72.8 % against 30.0 %), but it burns more petrol in total because it charges
  the battery with expensive generator power.
- RB-LF's generator always runs at its minimum load (30 %). The shop's load is only about
  0.3 kW, so 30.2 of its 38.3 kWh of generator output is wasted ("dumped"). This is the
  low-load waste described in Chapter One.
- No critical load is ever lost under either rule. The emergency generator start was
  never needed.

**Things that looked wrong or surprising (please read)**
1. **In 3 of the 4 scenarios the two rules give identical results, and the generator never
   runs.** The usable battery (4.6 kWh) covers the 2-3 hour outages of Bands A and B at the
   shop's average load of about 0.28 kW. The grid also refills the battery to 100 %
   whenever it comes back. So the generator matters only in `abuja_survey`, and even there
   it runs just 58 hours a year. PeopleSuN generator users report about 5 hours a day. The
   reference battery is large compared with this load, so expect the MPC's fuel savings to
   be small outside `abuja_survey`.
2. **About half of the PV is thrown away** (curtailed): 54 % in `lagos_bandA`, 53 % in
   `lagos_bandB`, 57 % in `abuja_bandB`, 47-49 % in `abuja_survey`. The rules charge the
   battery from the grid to 100 % at night, so it is already full when the sun comes up.
   The renewable fraction is only 0.47-0.62, although PV production is about equal to the
   load. This is a real weakness of "grid-first" installer settings. The MPC can use this
   lever because it may cap grid import and run the shop from the battery while the grid
   is on (see item 6). Whether that saves money depends on keeping enough charge for the
   next outage: a crude probe rule (battery first whenever SOC > 30 %, no grid charging)
   cut curtailment in `lagos_bandA` from 54 % to 10 % but *raised* the cost from
   NGN 290,259 to 602,826, because the generator then had to run 336 hours. Using the lever
   well needs forecasts, which is the MPC's job. (Probe only; not a strategy of the study.)
3. Battery wear (NGN 44/kWh) is close to the Band B tariff (about NGN 63/kWh). So in Band B,
   using the battery instead of the grid saves little. Expect small Band B savings.
4. The rules react to the PV and load of the current hour, as an inverter measures them.
   SOC starts at 50 % on 1 January (no warm-up period).
5. Ordering choice: when a controller switches the generator on, the generator serves the
   load before the battery (the brief lists the battery first). This is explained in
   METHODS.md, section 4.2. It changes nothing when the generator is off.
6. **Fix after verification: grid import cap.** The first version always took grid
   before battery, so the MPC of milestone 4 could not plan "use the battery while the grid
   is on" (its plan has free grid and battery flows). A new setpoint, `grid_import_max_kw`
   (default: no cap), now allows this. If the battery cannot cover the rest, the grid still
   backs it up, so a cap never causes lost load. With the default, the rule-based results
   are exactly the same as before (checked).
7. The controller sees the *actual* PV, load and grid state of the hour it is deciding
   (as an inverter measures them). For the MPC this means hour 0 is known and only
   hours 1-24 are forecast. This will be stated in the methods; it is not data leakage.
8. The "share of generator hours below 50 % load" is now given in % (`gen_low_load_hours_pct`):
   100 % for RB-LF and 38 % for RB-CC in `abuja_survey`.

**Open questions for you (Sodiq)**
- **Generator before battery (item 5).** The brief lists the battery before the generator.
  The simulator lets a generator that the controller has switched on serve the load
  first. This only matters when the generator is commanded on, and it keeps the battery
  from emptying while the generator idles. Do you approve this change to the brief's order?
- **Grid import cap (item 6).** This setpoint is not in the brief's list (section 6.1).
  It is needed so that the MPC can use the same simulator unchanged. Do you approve?
- **Hour 0 known exactly (item 7).** Keep it like this (simpler; what a real inverter
  measures), or should MPC-F use a forecast for hour 0 too?

## Milestone 3: forecasting models and RQ1 evaluation (table T2)

**What was built**
- Forecasters for the next 24 hours, issued every hour (`src/forecasting.py`, features in
  `src/forecast_features.py`):
  - **PV**: a gradient-boosting model (scikit-learn `HistGradientBoostingRegressor`), one
    model for all 24 lead times. It uses the hour, the day of the year, the clear-sky PV,
    how cloudy it was most recently and yesterday's PV at that hour.
  - **Load**: two gradient-boosting models, one for the freezers (critical) and one for
    the rest. They use the hour, the weekday, a temperature forecast and the load of the
    same hour yesterday and last week.
  - **Grid**: the chance that the grid is on in each of the next 24 hours, from a Markov
    chain counted on 2021-2024, starting from whether the grid is on now.
- Baselines: PV persistence (same hour yesterday) and climatology (hour x month average);
  load "seasonal naive" (same hour yesterday); grid hour-of-day climatology.
- Time split as agreed: models fitted on 2021-2023, settings chosen on 2024 only, refitted
  on 2021-2024, scored on 2025. Fitted models are saved with joblib (needed for the
  model-size numbers in milestone 6).
- A simple call for the MPC (milestone 4): `load_forecaster(scenario).forecast(inputs, t)`
  returns the next 24 hours of PV, critical load, non-critical load and P(grid on).
- 10 new tests (61 in total, all passing), including the **no-leakage test**: all PV, load
  and grid values after the issue hour are scrambled, and the forecasts must not change.
- Run it with `python -m src.run_forecasts` (about 5 minutes).

**Key numbers, 2025 test year, all 24 lead times together** (T2_forecast_accuracy.csv)

| Target | Where | Model | MAE kW | RMSE kW | nMAE % | Skill % |
|---|---|---|---|---|---|---|
| PV (daylight hours) | Lagos | HGB | 0.1264 | 0.1845 | 5.75 of kWp | 28.9 vs persistence |
| | Lagos | climatology | 0.1332 | 0.1944 | 6.05 | 25.1 |
| | Lagos | persistence | 0.1729 | 0.2596 | 7.86 | 0 |
| | Abuja | HGB | 0.1156 | 0.1642 | 5.26 of kWp | 25.7 vs persistence |
| | Abuja | climatology | 0.1261 | 0.1724 | 5.73 | 22.0 |
| | Abuja | persistence | 0.1494 | 0.2209 | 6.79 | 0 |
| Total load | Lagos | HGB | 0.0340 | 0.0437 | 12.13 of mean load | 31.5 vs seasonal naive |
| | Lagos | seasonal naive | 0.0492 | 0.0637 | 17.54 | 0 |
| | Abuja | HGB | 0.0349 | 0.0451 | 12.17 | 32.3 |
| | Abuja | seasonal naive | 0.0511 | 0.0667 | 17.85 | 0 |
| Critical load | Lagos / Abuja | HGB | 0.0301 / 0.0310 | 0.0382 / 0.0397 | 12.39 / 12.47 | 29.6 / 30.5 |

| Grid P(on) (synthetic outages) | Brier Markov | Brier climatology | Brier skill % |
|---|---|---|---|
| lagos_bandA | 0.1349 | 0.1371 | 1.62 |
| lagos_bandB | 0.2108 | 0.2182 | 3.37 |
| abuja_bandB | 0.2170 | 0.2229 | 2.62 |
| abuja_survey | 0.1781 | 0.1834 | 2.88 |

By lead time (`results/forecasts/by_lead_2025.csv`):
- PV skill vs persistence falls from 55.6 % (Lagos) / 46.1 % (Abuja) one hour ahead to
  25.7 % / 22.4 % at 24 hours. Against climatology the PV model is 40.7 % / 31.0 % better
  one hour ahead, but only 0.8 % / 0.5 % better at 24 hours.
- Grid Brier skill vs climatology: 17.5-25.8 % one hour ahead, 0.8-2.1 % from 6 hours on.
- Load skill is flat (about 30-34 %) over all leads.

Model files: PV 367 kB (Abuja) and 717 kB (Lagos), load 1,071 kB per site (two models),
grid 5 kB per scenario.

**Things that looked wrong or surprising (please read)**
1. **Beyond a few hours, the PV model is hardly better than the hour x month average.**
   There is no weather-forecast (NWP) input, so tomorrow's clouds cannot be predicted.
   Its overall 25-29 % skill over persistence is mostly the advantage of an average over
   "yesterday", which is penalised twice for a cloudy day. Say this in Chapter Four.
2. **The grid forecast beats climatology by only 1.6-3.4 % overall.** It knows a lot about
   the next hour or two (it sees whether the grid is on now), then quickly forgets: the
   synthetic outages have no memory beyond the current state. This is a property of the
   synthetic data, not a coding error. Its value for the MPC is in the first hours.
3. **Synthetic outages flatter the grid forecaster.** It has the same form as the model
   that made the data. In the mismatch test (`T2b_outage_model_mismatch.csv`) the Brier
   score of the mismatched forecaster is at most 4.33 % worse than a refitted one
   (`abuja_survey`, outages half as long); in `lagos_bandA` and `lagos_bandB` with outages
   half as long it becomes slightly *worse than climatology* (Brier skill -0.87 % and
   -0.27 %). In `abuja_survey` with evening factor 2.0 the mismatched model was 0.24 %
   *better* than the refitted one: that is sampling noise, the differences are this small.
4. **The `abuja_survey` "outages half as long" case is not a clean test:** the outage
   generator cannot reach 6 grid hours a day with 4-hour outages, so that test year has
   8.35 grid hours a day.
5. **The reliability curve is good except where there are few forecasts.** In Band A,
   forecasts of P(on) below 0.3 are rare (41 of 209,664) and too low (forecast 0.26,
   observed 0.64). The chain estimates a restore chance for each hour and month (288
   numbers), and in Band A there are few outages to count. A constant restore chance
   would be steadier; I kept the hour x month form the brief asks for.
6. **Tuning picked the smallest settings** (learning rate 0.05, 200 iterations) for every
   model. Smaller still might do as well; the grid was not widened, to stay within the
   brief and keep the models small for the edge device.
7. **Bug found and fixed during this milestone:** the temperature-forecast noise first
   reused the same 24 random numbers for every hour (a date-unit mix-up in pandas). A test
   caught it (the noise had a spread of 0.70 C instead of 1 C). The numbers above are
   from the corrected run.
8. Hour 0 (the current hour) is treated as observed, as decided in milestone 2. The
   forecaster returns hours 1-24; the MPC uses the measured values for hour 0.

**Open questions for you (Sodiq)** (none block milestone 4)
- Do you want the PV forecast evaluated over all hours (nights included) as well? I used
  daylight hours only, which is stricter; including the nights would make every method
  look about twice as good in MAE.

## Milestone 4: MPC-F and MPC-PF, main results (T3, F2, F3)

**What was built**
- The proposed controller **MPC-F** (`src/mpc.py`). Every hour it plans the next 24 hours
  with a small optimisation model (a MILP, solved by HiGHS through Pyomo). It uses the
  forecasts from milestone 3 for PV, load and the chance the grid is on, keeps an
  "outage reserve" in the battery for the critical load, and then carries out only the
  first hour of the plan. The model is written out in METHODS section 6.2.
- The upper bound **MPC-PF**: the same model, but it knows the actual future for 48 hours.
- Both run through **the same plant simulator** as the rule-based controllers. If the
  solver ever fails, that hour falls back to RB-LF, and the fallback is logged. This
  never happened in 2024 or 2025.
- **Weights chosen on 2024 only** (`src/tune_mpc.py`): reserve penalty, reserve look-ahead
  and the value of energy left in the battery at the end of the plan, chosen per scenario
  (METHODS 6.4). 2025 was not used for any choice.
- `src/run_mpc.py` runs the 4 scenarios x 4 strategies for 2025 in parallel (about 3 min)
  and writes table **T3**, figure **F2** (3-day example) and **F3** (annual cost).
- 11 new tests (72 in total, all passing; 10 for the MPC, 1 for the simulator fix), including the required "MPC returns a
  feasible plan on a toy day". Others check that the first planned hour is exactly what
  the simulator then does, the fallback to RB-LF, and that forecasts line up with the
  right hours.

**Key numbers, 2025 test year (simulated, not measured)**

| Scenario | RB-LF cost | RB-CC cost | MPC-F cost | MPC-PF cost | MPC-F saving vs RB-LF | Share of PF saving captured |
|---|---|---|---|---|---|---|
| lagos_bandA | 290,259 | 290,259 | 118,443 | 101,205 | 59.19 % | 90.88 % |
| lagos_bandB | 102,947 | 102,947 | 79,663 | 63,363 | 22.62 % | 58.82 % |
| abuja_bandB | 100,519 | 100,519 | 66,678 | 58,190 | 33.67 % | 79.95 % |
| abuja_survey | 195,745 | 204,698 | 100,163 | 63,281 | 48.83 % (51.07 % vs RB-CC) | 72.16 % |

(NGN per year; cost = grid + fuel + battery wear.)
- Unmet critical load is **0 kWh in all 16 runs**.
- MPC-F sheds some non-critical load (fans and lights): 10.48 kWh in `lagos_bandB` and
  19.73 kWh in `abuja_survey` (0.11-0.13 kWh elsewhere). If the penalty for that is
  added (NGN 1,000/kWh), the MPC-F saving vs RB-LF becomes 59.02 % (lagos_bandA),
  **11.08 %** (lagos_bandB), 32.94 % (abuja_bandB) and 39.15 % (abuja_survey).
- In `abuja_survey`, MPC-F's generator runs 15 h (58 h for RB-LF) and burns 18.74 L
  (54.52 L). Average loading is 77.0 % (RB-LF 30.0 %), and no run hours are below 50 %
  load (RB-LF 100 %). CO2 falls from 126.5 to 43.5 kg.
- The solver takes about 12.3 ms (MPC-F) / 15.3 ms (MPC-PF) per hour at the median and
  25.9-32.4 ms at p95. The slowest solve was 182.4 ms (limit 10 s), with 0 fallbacks and 0
  non-optimal solves. These timings come from the parallel laptop run and vary a little
  from run to run (the costs do not); the edge benchmark is milestone 6.

**Things that looked wrong or surprising (please read)**
1. **The saving is large even in Band A (59 %), which is not what the brief expected.**
   It comes mostly from **using the solar power that the rule-based controllers throw away**,
   not from handling outages. The rules charge the battery from the grid to 100 % at night,
   so 47-57 % of the PV is curtailed. MPC-F runs the shop from the battery while the grid is
   on and lets the sun refill it. Curtailment falls to 11-27 % and the renewable fraction
   rises from 0.47 to 0.90 in Lagos Band A. In Band A grid power costs NGN 209.50/kWh,
   against NGN 44 battery wear, so this is worth a lot. **Be careful in the write-up:** the
   baselines are "grid-first" installer settings. Many hybrid inverters also offer a
   "solar/battery first" (SBU) mode. A baseline like that would capture part of this
   saving without any forecasting. The milestone-2 probe showed that a naive battery-first
   rule can also go badly wrong (it cost more in Band A because the generator then ran
   336 h). So the honest claim is: "MPC beats the grid-first rules mainly through PV
   self-consumption, and the forecasts let it do this without running out of battery
   before outages." Adding an SBU-type baseline would change the decided scope, so I did
   not do it. Please decide (see open questions).
2. **The battery is used much harder.** MPC-F cycles it 214-232 equivalent full cycles a
   year, against 50-98 for the rules (210 in `abuja_survey`). The wear cost (NGN 44/kWh,
   from the 6000-cycle rating) is already inside the cost, so battery wear is 43,620-47,214
   NGN/yr instead of 10,127-19,998. Calendar ageing is not modelled, and at this rate the
   16 MWh warranty throughput would last about 16 years.
3. **Under Band B, MPC-F sometimes starts the generator where the rules never do.** It runs
   the battery low while the grid is on, and an unexpected outage then forces a start: 8 h
   and 8.82 L in Lagos Band B, 4 h in Abuja Band B, 2 h in Lagos Band A. Some of these were
   emergency starts by the simulator (fallback hours 1 / 2 / 3). This is the price of
   using the battery without knowing exactly when the grid will go off. MPC-PF never needs
   it.
4. **The MILP sometimes prefers a tiny planned shortfall of critical load to starting the
   generator.** About 0.006 kWh at NGN 10,000/kWh costs about NGN 60, while one generator
   hour at minimum load costs about NGN 1,400. The simulator's emergency start then covered
   it (once, MPC-PF in `abuja_survey`). So no critical load was lost, but the critical-load
   penalty (an ASSUMPTION) is what the model trades off against the generator. This is
   worth a sensitivity run in milestone 5.
5. **The reserve can work against itself during an outage.** While the grid is off, the
   forecaster says it will probably stay off, so the reserve keeps asking for 12 hours of
   freezer energy. A high reserve penalty then makes the MPC run the generator to protect
   the battery. On 2024 the highest penalty (3,000) never won, and the chosen penalties are
   100-1,000. This follows the brief's recommended form and is documented in METHODS 6.2.
6. **One fix to the simulator:** float rounding of about 1e-16 kW was counted as "hours
   with unmet critical load" (4-7 h for MPC-PF). Leftovers below the 1e-9 kW tolerance are
   now treated as noise. The rule-based results did not change.
7. MPC-PF captures the "possible" saving, but it is not a strict optimum. It is itself a
   rolling 48 h plan with a 1 % MIP gap and a terminal value.

**Open questions for you (Sodiq)**
- Should a "solar/battery first" (SBU) rule be added as a third baseline? It would make the
  RQ2 comparison fairer (item 1). It is a scope change, so I did not add it.
- The MPC weights are chosen per scenario (an installer would set them per site). Is that
  acceptable, or do you prefer one setting for all scenarios?
- The milestone-2 questions (generator before battery, grid cap, hour 0 known exactly) are
  still open. The MPC relies on the grid cap.

### Milestone 4: fixes after verification

- **Figures are now exactly 6.3 in wide** (1890 px at 300 dpi). Before, `bbox_inches="tight"`
  cropped them to about 5.5 in, so stretching them in Word would have made the 7 pt text
  about 14 % larger. They now use matplotlib's constrained layout and are saved uncropped
  (F2: 1890 x 1380 px, F3: 1890 x 780 px). The width, dpi, font size and font list moved to
  `config.REPORT_FIGURE`; greys, hatches and panel heights stay in `src/figures.py` as
  presentation-only settings.
- F3: the light gridlines are now drawn behind the bars.
- Docstrings corrected (`config.MPC_WEIGHTS`; run time about 3 minutes).
- METHODS 4.2 now gives the worst energy-balance residual per strategy: 4.4e-16 kWh for the
  rule-based and MPC-F runs, 1.9e-15 kWh for MPC-PF (tolerance 1e-6).
- `python -m src.run_mpc` re-run: every cost, energy and reliability number is unchanged;
  only the solve timings moved slightly (above).
- Still to carry into the write-up (milestone 8, not a code change): report cost plus
  penalties next to cost (lagos_bandB MPC-F: 22.62 % saving on cost, 11.08 % once the
  non-critical shedding penalty is counted) and keep the grid-first / SBU baseline caveat
  (item 1 above). The SBU baseline question is still open.

## Milestone 5: sensitivity analysis (RQ3)

**What was built**
- `src/sensitivity.py`: the "variants". Each variant changes one factor and leaves the
  rest at the reference. Changed inputs are rebuilt with the step-1 code and the
  step-1 seeds, so at the reference value they reproduce the scenario files exactly
  (tested). `src/run_sensitivity.py` runs all variants and writes **T4** and **F4**.
- Two representative scenarios: **lagos_bandB** (Band B customer) and **abuja_survey**
  (6 h/day survey reality). Whole 2025 test year, not the four representative months:
  160 simulated years in 35 min on the laptop.
- Factors (brief 7): petrol price; grid band A/B/C (supply hours plus that band's
  tariff); mean outage length x0.5/x2; evening factor 1.0/2.0; fridge use factor
  1.2/1.8; battery 2.56/10.24 kWh; PV 1.1/3.3 kWp; forecast quality (actual + noise 0, 5,
  10, 20 %, and a perfect PV/load/grid forecast); and the outage-model mismatch test
  (grid forecaster fitted on the reference outages, tested on changed outages).
- **No re-tuning:** the MPC weights stay those chosen on 2024. Where the grid or load
  series changes, the forecaster is refitted on 2021-2024 of the new series (counting /
  fitting with the milestone-3 settings, not tuning).
- 15 new tests (87 in total, all passing). `load_profile.generate_load` gained an
  optional fridge `use_factor`; `experiments.simulate_with` lets a run take changed
  inputs, plant, prices and forecaster (the main results are unchanged).
- Check: the reference rows reproduce T3 exactly (largest cost difference 0 NGN), and
  the reference forecast errors reproduce T2 (PV nMAE 5.75 % / 5.26 %, load 12.13 % /
  12.17 %).

**Key numbers (2025, simulated, not measured; MPC-F saving vs RB-LF on operating cost,
then on cost + penalties)**

| Factor | lagos_bandB (reference 22.62 % / 11.08 %) | abuja_survey (reference 48.83 % / 39.15 %) |
|---|---|---|
| Petrol NGN 1,200 / 2,000 / 2,500 | 26.15 / 19.48 / 13.24 % | 25.21 / 53.40 / 54.92 % |
| Band A / B / C | 57.46 / 22.62 (ref) / 11.09 % (cost + penalties at C: **-8.24 %**) | 65.65 / 34.34 / 33.37 % |
| Outage length x0.5 / x2 | 26.96 / 21.80 % | 31.98 / 55.63 % |
| Evening factor 1.0 / 2.0 | 19.87 / 23.69 % | 44.89 / 52.04 % |
| Fridge use 1.2 / 1.8 | 35.74 / 10.01 % (cost + penalties at 1.8: **-5.27 %**) | 38.41 / 38.53 % |
| Battery 2.56 / 10.24 kWh | 17.03 / 35.57 % | 71.76 / 43.08 % |
| PV 1.1 / 3.3 kWp | **-40.26 %** / 37.39 % | 27.34 / 45.72 % |
| Forecast noise 0 / 5 / 10 / 20 % | 31.65 / 31.75 / 32.63 / 24.76 % | 46.47 / 49.99 / 46.31 / 41.16 % |
| Perfect PV, load and grid forecast | 34.49 % | **20.99 %** |

- Unmet critical load: **0 kWh in all 160 runs**, for every strategy. 0 solver fallbacks,
  0 non-optimal solves. The worst energy-balance residual was 6.6e-15 kWh.
- Noise levels in error terms (lagos / abuja): 5 % gives PV nMAE 3.85 / 3.93 % of kWp
  and load nMAE 3.48 / 3.32 %; 10 % gives 7.45 / 7.68 and 6.97 / 6.64 %; 20 % gives
  13.97 / 14.54 and 13.94 / 13.27 %. The ML forecasts are 5.75 / 5.26 % (PV) and
  12.13 / 12.17 % (load).
- Mismatch (MPC-F saving vs RB-LF on the changed series; refitted forecaster ->
  forecaster not refitted): lagos_bandB x0.5 26.96 -> 30.30 %, x2 21.80 -> 31.69 %,
  evening 1.0 19.87 -> 18.93 %, evening 2.0 23.69 -> 23.55 %, x2 + evening 2.0 20.43 ->
  32.07 %. abuja_survey: 31.98 -> 30.52 %, 55.63 -> 72.86 %, 44.89 -> 47.20 %,
  52.04 -> 48.96 %, 59.47 -> 71.61 %.
- MPC-PF stays the cheapest strategy in every variant. The share of its saving that MPC-F
  captures ranges from -299.82 % (lagos PV 1.1 kWp) to 98.22 % (abuja 10.24 kWh battery).

**Things that looked wrong or surprising (please read)**
1. **MPC-F loses to the rules in Lagos Band B with a 1.1 kWp array** (cost NGN 167,379
   vs 119,335 for RB-LF, -40.26 %; -78.89 % with penalties). With little spare PV, using
   the battery while the grid is on saves only about NGN 18/kWh (62.48 tariff against
   44 wear), and the battery is then lower when an outage comes: the generator ran 39 h
   (RB-LF: 1 h). The weights were chosen at 2.2 kWp and were not re-tuned. So the MPC
   is **not robust to a much smaller PV array without re-tuning**.
2. **Better forecasts do not always mean lower cost.** In abuja_survey a *perfect*
   PV/load/grid forecast gave the highest MPC-F cost (154,663 vs 100,163 with ML
   forecasts), and noise 0 % was slightly worse than 5 %. In both scenarios the
   mismatched grid forecaster (fitted on the reference outages) did *better* than the
   refitted one when outages became longer (abuja x2: 72.86 % vs 55.63 %). The
   diagnostic in METHODS 7.7 shows why: the outage reserve was tuned on 2024 with the ML
   forecaster. A more pessimistic or certain grid forecast makes the reserve demand more
   stored energy during outages, and MPC-F then runs the generator to meet it (abuja perfect
   forecast: 36 generator hours; with the reserve switched off, 1 hour and NGN 64,619).
   Without the reserve, the ML-forecast MPC is far worse (abuja reference 409,933). So
   the reserve weight is matched to the forecaster. Write-up: this belongs under RQ3/RQ4
   as a limitation of a soft, per-hour reserve with fixed weights, not as "forecasts
   don't matter". In Lagos, perfect forecasts did help (34.49 % vs 22.62 %).
3. **Fridge use 1.8 and Band C in Lagos:** the cost saving stays positive (10.01 %,
   11.09 %), but with the shedding penalty counted MPC-F is worse than RB-LF (-5.27 %,
   -8.24 %). The penalties come from MPC-F shedding fans/lights (15.6 kWh at Band C,
   16.6 kWh at use factor 1.8, NGN 1,000/kWh) and from 10 / 16 generator starts. These
   happen in outages that find the battery low, because MPC-F used it while the grid was
   on. RB-LF shed nothing.
4. **Large percentages can come from a bad baseline.** abuja_survey with 2.56 kWh shows
   71.76 % because RB-LF ran the generator 918 h at 30 % load (NGN 1,471,716/yr), not
   because MPC-F is cheap (NGN 415,659). Read T4 costs next to the percentages.
5. **Petrol price in abuja_survey is not monotonic:** at NGN 1,200 MPC-F saves only
   25.21 % and runs the generator 42 h (15 h at reference). Cheap petrol makes the
   generator a reasonable choice in the MILP, while the rules' cost falls too.
6. abuja_survey with outage length x0.5 has 8.43 grid h/day, not 6, because the step-1
   calibration cannot reach 6 h with 4 h outages (same caveat as T2b). Bands for
   abuja_survey keep its 8 h mean outage length, which is long for Band A.
7. Run time was 35 min, not the ~25 min I expected. The machine was busy, and the
   gradient-boosting predictions inside each worker also use several threads.

**Open questions for you (Sodiq)**
- Should the MPC weights be re-tuned on 2024 for each sensitivity level (more honest for
  "what an installer would set", about 70 min per scenario and setting), or kept fixed
  (as now, which tests robustness to a wrong setting)? I kept them fixed.
- The VOLL (critical-load penalty) sensitivity from brief section 5 is not in the
  section-7 list, so I did not run it. Should it be added?
- The earlier open questions (SBU baseline, per-scenario weights, generator before
  battery, grid cap, hour 0) are still open.

## Milestone 6: edge benchmark (RQ4)

**What was built**
- `src/edge_benchmark.py` times one strategy on one scenario for the whole 2025 test year,
  in its own Python process with one thread (HiGHS and numpy / scikit-learn). Every hour it
  records how long the decision took, how long the forecast and the solve took, the solver
  status and MIP gap, and the memory of the process (psutil).
- MPC-F now forecasts in the benchmark exactly as a device would: one call of the hourly
  forecaster per hour (`mpc.LiveForecastHorizon`). The decisions are the same as in the
  main runs: every benchmark run's annual cost equals T3 to the naira (difference 0).
- `src/run_edge_benchmark.py` runs all 16 strategy x scenario combinations one after the
  other, checks for Docker, and writes **T5** (`tables/T5_compute_benchmark.csv`) and **F5**
  (`figures/F5_tradeoffs.png`). Machine and versions are in METHODS section 8.
- 11 new tests (98 in total, all pass).

**Key numbers** (Apple M1 Pro laptop, single thread; not a Raspberry Pi)
- MPC-F, one hourly decision (forecast + solve + overhead): median about 15.5 ms
  (15.48-15.61), p95 18.69-19.50 ms, slowest 204.79 ms (abuja_bandB). Forecast alone:
  median about 6.4 ms; HiGHS solve alone: median about 8.7 ms, p95 up to 12.54 ms, slowest
  92.74 ms. The per-solve limit is 10 s, so the slowest solve used under 1 % of it.
- MPC-PF (48 h horizon): median about 12 ms per decision. Rule-based: about 0.001 ms.
- 70,080 MPC solves in total: all "optimal" (within the 1 % gap), none hit the time limit,
  0 fallbacks. Largest MIP gap 0.0100.
- Memory of the whole Python process: about 185 MB after loading the libraries, peak about
  221 MB for MPC-F (highest OS peak 241.8 MB, MPC-PF). The rule-based runs also show about
  220 MB, because the same libraries and five years of data are loaded; the MPC itself adds
  little.
- Model files MPC-F loads: 1,793 kB (Lagos) and 1,443 kB (Abuja). Code a device needs:
  326 lines (rules), 987 lines (MPC-F, with the forecaster and the rule fallback).
- A full simulated year of MPC-F takes about 2 min 20 s on one thread.

**Things that looked wrong or need your attention**
1. **The Docker run was not done.** Docker is installed on the laptop but its daemon was
   not running, so the two-week container run (`--cpus=1 --memory=1g`, python:3.13-slim
   arm64) was skipped. T5 has a row that says "NOT RUN" with no numbers, and nothing was
   estimated in its place. If you start Docker Desktop, `python -m src.run_edge_benchmark
   --docker-only` does it (a few minutes, mostly the image download and pip install). That code path has not
   been tested, because Docker was off.
2. **These are laptop numbers.** An M1 Pro core is much faster than a Raspberry Pi core.
   I did not apply any scaling factor, because I have no cited benchmark for one. The
   write-up should say "about 15 ms per decision on one laptop core, with a large margin
   to the 1-hour decision interval and the 10 s solve limit", not "runs in X ms on a Pi".
3. Forecast time is 6.4 ms here, against about 21 ms in milestone 3. That earlier figure
   used scikit-learn's default many-thread setting; for one forecast at a time, one thread
   is faster. Both are real; the single-thread one belongs in RQ4.
4. Memory is the whole process (libraries, simulator, five years of input data), not the
   controller alone, so it is an upper bound.
5. F5's right panel: MPC-F is cheaper, but sheds more fans/lights (19.7 kWh/yr in
   abuja_survey, 10.5 kWh/yr in lagos_bandB) than the rules (0). The freezers (critical
   load) were never short in any run.

## Milestone 7: decision-support view (F6)

**What was built**
- `src/dss.py` gives the plan for any hour of 2025. It reads the battery level from the
  simulated MPC-F year, makes the real 24-hour forecast (hourly forecaster API), applies
  your choice of which loads are critical, and solves the real MPC-F model once. It
  returns:
  - the hour-by-hour schedule (grid / battery / generator / switched-off load);
  - the expected cost for the next 24 hours;
  - the battery SOC path;
  - one sentence on what to do now;
  - warnings.
- `src/dss_app.py` is the page, built with Streamlit. Run it with
  `python -m streamlit run src/dss_app.py` and it opens in your browser. On the page you
  can:
  - pick the scenario, day and hour;
  - move the battery slider;
  - tick which load groups are critical.
- `src/dss_screenshot.py` makes F6. It starts the page and takes a real screenshot in a
  headless browser (Microsoft Edge through Playwright). It is not a matplotlib copy of the
  page. The PNG is 1890 x 2392 px.
- `streamlit` and `playwright` were added to requirements.txt and installed. No existing
  package version changed.
- 7 new tests, 105 in total, all passing. One test checks that, with the normal load
  labels, the page's "do now" step is exactly what MPC-F did at that hour in the
  simulation. Another runs the whole page with Streamlit's test runner.

**Key numbers (simulated)**
- F6 shows abuja_survey at 17:00 on 20 August 2025. The grid is off and the battery is at
  29 %. Expected cost for the next 24 h is NGN 2,039, of which petrol is NGN 1,781 (1 h of
  generator, 1.12 L). Advice: run the generator at 1.25 kW and charge the battery at
  1.04 kW. Warning: the battery is 0.16 kWh below the outage reserve.
- The critical-load control changes the plan. If the freezers are not marked critical,
  the generator is not started and the expected cost falls to NGN 326.54. This shows that
  the generator start at that hour is there to protect the freezers. If everything is
  marked critical, the cost is NGN 2,177.53.
- A recommendation takes about 60 ms (median) on the laptop.

**Things that looked wrong or need your attention**
1. **The "battery below reserve" warning fires often.** Over the year, checked every 6 h,
   it appears in 27.19 % of the hours in abuja_survey and 6.51 % in lagos_bandB. The
   "critical load not covered" warning never fired, because the MPC always plans to cover
   the freezers (with the generator if needed). In the write-up, call the reserve warning
   an early alert, not an alarm. A stricter rule (for example, only within the next 3 h)
   would be a design choice for you.
2. **Only two load groups can be relabelled** (freezers, and everything else), because
   the forecaster predicts only these two series. Relabelling single appliances would need
   per-appliance forecasts, which is outside the decided scope.
3. Grid bars after the current hour are expected values. For example, 0.2 kW at a 15 %
   chance of supply means "about this much on average", not a promise. The page says so.
   This is how the milestone-4 MILP treats an uncertain grid.
4. The hour shown in F6 was picked by looking at the 2025 simulation, so that the picture
   shows the generator and a warning. This is only an illustration and chooses nothing in
   the model, but say "an example hour" in the caption.
5. With no load marked critical, the cost (NGN 347.58) is a little higher than with only
   "other" critical (NGN 326.54). This is not a bug. The MPC minimises cost plus penalties
   minus the value of energy left in the battery, not cost alone.


## Milestone 8: report pack and final check

**What was built**
- `results/report_pack/` is now complete. Start with `RESULTS.md`: it has one section per
  research question (key numbers, 3-4 plain-English findings each), a "surprises and
  caveats" section, and a list saying which figures and tables are "for the report".
- **Every number in RESULTS.md comes from a table in the pack.** The text lives in
  `src/templates/RESULTS_template.md`; each number there is a pointer to a table cell
  (table, row, column). `python -m src.report_pack` fills them in, and refuses to run if
  someone types a decimal number by hand. `RESULTS_number_sources.csv` lists the table cell
  behind each of the 308 numbers. If you want to change the wording, edit the template,
  not RESULTS.md.
- New tables: **T1** (key parameters with value, unit and source, read straight from
  `config.py`, so it cannot disagree with the code) and **T2c** (forecast skill at 1, 6, 12
  and 24 hours ahead, from the milestone-3 results).
- New figure: **F1**, the system and DSS architecture (data, models, dialogue, and a
  dashed frame around what would run on the edge device).
- `environment.txt`: Python version, OS, CPU, memory and `pip freeze`.
- `METHODS.md` section 10, including a table showing where each item the brief asks for
  is found in METHODS.
- **One command for everything:** `python -m src.run_all` (about 2.5 hours). It stops at
  the first failing step. `tune_mpc` now also checks that the weights in `config.py`
  still equal the 2024 winners, and stops the chain if not.
- `python -m src.check_rerun <folder>` compares every output file of another copy with
  this one and writes `rerun_check.csv`.
- 16 new tests (121 in total, all passing). No model, parameter or result was changed;
  `config.py` was not edited.

**Clean-clone check**
A fresh copy of the project was run from scratch with one command (about 2.5 hours, no errors) and its 94 output files compared with this copy. All results (inputs, forecasts, T2-T4, sensitivity) came out the same; only timing numbers differ, as expected. One detail: in the rerun, 1 of 8,760 perfect-foresight solves in abuja_bandB hit the 10-second time limit on the busy laptop (same annual cost). Details in METHODS 10.6.

**Suggested for the paper** (about 5 figures and 4 tables): F1 and F6 in Chapter Three;
F3 (RQ2), F4 (RQ3) and F5 (RQ4) in Chapter Four; tables T2, T3 (selected columns), T4
(shortened) and T5 (MPC-F rows). F2 is a spare; T1 can go in an appendix or as a short
list in the text.

**Things that looked wrong or need your attention**
1. **METHODS said pvlib 0.13; the installed version is 0.16.1.** Corrected in METHODS
   2.1. The inputs did not change (the clean clone rebuilt them identically).
2. **The Docker container run is still not done** (Docker's daemon was not running again).
   Start Docker Desktop and run `python -m src.run_edge_benchmark --docker-only`; then
   `python -m src.report_pack` to refresh RESULTS.md.
3. **One finding in RESULTS needed a careful explanation:** with a 1.1 kWp array in
   lagos_bandB, MPC-F costs 40.26 % more than RB-LF. The outage reserve is not the cause
   (without it the cost is much higher, METHODS 7.7); the likely cause is that the
   weights were tuned for the 2.2 kWp array. RESULTS says "likely", because this was not
   tested separately.
4. MPC-F needed the simulator's emergency generator start in 6 hours of the 2025 test
   year (1, 2 and 3 hours in lagos_bandA, lagos_bandB and abuja_bandB). These hours are
   counted in T3 (`gen_fallback_hours`) and now mentioned in RESULTS.
5. All earlier open questions are still open: SBU (solar-first) baseline, per-scenario
   weights, generator before battery, the grid cap, hour 0 as a measurement, re-tuning
   weights per sensitivity level, VOLL sensitivity, daylight-only PV metrics, and the
   Docker run.

## Milestone 9: solar-first baseline (RB-SBU) and fixes from the milestone-8 review

**Your decisions (2026-12-01):**
- Add a solar/battery-first baseline: yes.
- Milestone-2 simulator choices: approved. These are the commanded generator serving the load before the battery, the grid import cap with grid backup, and hour 0 known exactly.

**What was built**
- **RB-SBU**, the reference inverter's own "SBU priority" mode, set as in the Growatt SPF 3500 ES manual:
  - PV and the battery run the shop while the grid is on.
  - The inverter switches to the grid when the battery falls to 50 %, and back to the battery once solar has refilled it to 95 %.
  - The grid never charges the battery (charger setting "Only Solar"). This charger setting is an assumption; the other option is tested below.
  - In an outage, the generator rule is the same as RB-LF's.
  - The settings were fixed from the manual before any run, never chosen on 2025.
- **RB-SBU runs through every step:** the main results (T3, F3), the sensitivity analysis (T4, F4) and the compute benchmark (T5, F5). The MPC results did not change.
- **T3b:** RB-SBU at 10 inverter settings on 2024 only: five back-to-grid points (20-90 %), each with both charger settings.

**What came out**
- **Lagos Band A (dear grid):** RB-SBU is 37 % cheaper than RB-LF, but MPC-F is still 35 % cheaper than RB-SBU.
- **Band B and abuja_survey:** RB-SBU is the *most expensive* strategy. It runs the battery down to 50 % before outages, so the generator has to run:
  - 640 h a year in abuja_survey, against 58 h for RB-LF;
  - 147 h in lagos_bandB, against 0 h for RB-LF.
- **The settings don't explain it:** at none of the 10 settings tried on 2024 is RB-SBU cheaper than RB-LF in the Band B scenarios.
- **Sensitivity:** MPC-F is cheaper than RB-SBU in every sensitivity row (by 22.6-93.8 %), including the 1.1 kWp case where it loses to RB-LF.

What this means for your thesis: the examiner's likely question, "wouldn't the inverter's solar-first mode do the same?", now has an answer. It helps only when grid power is dear, and even then MPC-F saves another third. Using the battery for solar *and* keeping it full before outages needs to know what is coming.

**Fixes from the independent review of milestone 8** (no simulation results were wrong):
1. **The one solver difference in the clean-clone rerun was explained wrongly.** The real cause: the laptop went to sleep mid-run, and the solver's 10-second clock kept counting while the laptop slept. The macOS power log confirms it.
   - METHODS 10.6 is corrected.
   - Long runs should now be started with `caffeinate -i` (README; `run_all` reminds you).
   - In the new run, all 70,080 benchmark solves were optimal.
2. **Corrected wording in RESULTS:**
   - RQ1 finding 4 now says the outage test only covers mismatches of the same synthetic kind.
   - RQ3 finding 4 is limited to outages twice as long.
   - RQ4 finding 4 now says the MPC-F/MPC-PF gap comes from information, horizon and settings, not computing power.
3. **Every worded claim in RESULTS.md is now checked by code**, for example "cheaper than all three rules" and "no rule sheds any load". If a future rerun breaks one, `report_pack` stops and says which.
4. **T1 additions:** T1 now lists the rule thresholds, the RB-SBU settings, each scenario's grid hours and tariff band, and the MPC-PF settings.
5. **Smaller fixes:** clearer error messages, a stricter rerun comparison, and stale numbers in METHODS removed.

**Things that need your attention**
1. **Per-scenario MPC settings:** see my answer in chat. I kept them per scenario.
2. **The Docker run is still not done.** It is optional; see the chat explanation.
3. **The figures changed:**
   - F3 now cuts the one very tall bar (RB-SBU in abuja_survey, NGN 1,014k) and writes its value on it.
   - F5 uses a log scale for cost.
   - Check both look right to you.
