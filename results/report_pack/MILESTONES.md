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
