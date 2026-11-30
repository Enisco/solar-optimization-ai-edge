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
