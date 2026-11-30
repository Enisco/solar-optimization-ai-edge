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
