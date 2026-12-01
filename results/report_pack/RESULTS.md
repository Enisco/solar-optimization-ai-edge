# Results

All results are **simulated, not measured**. Test year 2025; every setting was chosen on
2024 or earlier. Outage data are **synthetic** (Markov model calibrated to NERC bands and
PeopleSuN). Costs are in Nigerian naira (NGN) per year, at 2026 prices.

Every number below is copied by `python -m src.report_pack` from a table in
`tables/`; `RESULTS_number_sources.csv` lists the table, row and column behind each one
(in order of appearance). How the numbers were produced is in `METHODS.md`.

## Figures and tables for the report

The paper has room for about 5 figures and 4 tables (brief, section 1).

| Item | For the report? | Use |
|---|---|---|
| F1 `F1_architecture.png` | **for the report** (Chapter Three) | data, models and dialogue of the DSS; what runs on the edge device |
| F6 `F6_dss_view.png` | **for the report** (Chapter Three) | screenshot of the owner view at an example hour |
| F3 `F3_annual_cost.png` | **for the report** (RQ2) | annual cost by scenario and strategy, with % change vs RB-LF |
| F4 `F4_sensitivity.png` | **for the report** (RQ3) | MPC-F saving for every sensitivity level |
| F5 `F5_tradeoffs.png` | **for the report** (RQ4) | cost vs decision time and vs load not served |
| F2 `F2_dispatch_3day.png` | spare | three days of dispatch, RB-LF vs MPC-F (explains the mechanism) |
| T1 `T1_key_parameters.csv` | optional (Chapter Three as a short list, or an appendix); keeps the table count at four | key parameters and sources |
| T2 `T2_forecast_accuracy.csv` | **for the report** (RQ1) | forecast errors and skill |
| T3 `T3_annual_results.csv` | **for the report** (RQ2), selected columns | annual results, scenario x strategy |
| T4 `T4_sensitivity.csv` | **for the report** (RQ3), shortened | sensitivity summary |
| T5 `T5_compute_benchmark.csv` | **for the report** (RQ4), MPC-F rows | compute benchmark |
| T2b, T2c, T3b | supporting | outage-model mismatch; forecast skill by lead time; RB-SBU at other inverter settings (2024) |

## RQ1. How accurately can solar output, demand and grid availability be forecast 24 h ahead?

Every forecast issued in 2025, all 24 lead times pooled (T2). PV is scored on daylight
target hours only; nMAE is % of kWp for PV and % of mean load for load. Skill = 1 -
RMSE / RMSE of the reference (persistence for PV, same hour yesterday for load).

| Target | Site | Model | MAE (kW) | RMSE (kW) | nMAE (%) | Skill vs reference (%) |
|---|---|---|---|---|---|---|
| PV | Lagos | gradient boosting | 0.1264 | 0.1845 | 5.75 | 28.93 |
| PV | Lagos | climatology | 0.1332 | 0.1944 | 6.05 | 25.11 |
| PV | Lagos | persistence | 0.1729 | 0.2596 | 7.86 | reference |
| PV | Abuja | gradient boosting | 0.1156 | 0.1642 | 5.26 | 25.67 |
| PV | Abuja | climatology | 0.1261 | 0.1724 | 5.73 | 21.96 |
| Load (total) | Lagos | gradient boosting | 0.0340 | 0.0437 | 12.13 | 31.46 |
| Load (total) | Lagos | same hour yesterday | 0.0492 | 0.0637 | 17.54 | reference |
| Load (total) | Abuja | gradient boosting | 0.0349 | 0.0451 | 12.17 | 32.26 |
| Load, critical | Lagos | gradient boosting | 0.0301 | 0.0382 | 12.39 | 29.59 |
| Load, non-critical | Lagos | gradient boosting | 0.0133 | 0.0197 | 35.27 | 33.68 |

Grid availability, P(grid on) (T2; Brier skill = 1 - Brier score / Brier score of the
hour-of-day climatology):

| Scenario | Brier, Markov | Brier, climatology | Brier skill (%) | Brier skill at 1 h lead (%) | at 24 h lead (%) |
|---|---|---|---|---|---|
| lagos_bandA | 0.1349 | 0.1371 | 1.62 | 17.51 | 0.77 |
| lagos_bandB | 0.2108 | 0.2182 | 3.37 | 25.67 | 2.05 |
| abuja_bandB | 0.2170 | 0.2229 | 2.62 | 24.32 | 1.36 |
| abuja_survey | 0.1781 | 0.1834 | 2.88 | 25.77 | 1.38 |

**Findings**

1. **Solar: good in the next few hours, close to the seasonal average beyond that.** The
   gradient-boosting model beats persistence by 28.93 % (Lagos) and
   25.67 % (Abuja), but the plain hour x month average already does
   25.11 % and 21.96 %. Against that average the model's RMSE is
   40.71 % lower at 1 h ahead, 5.06 % at 6 h and only
   0.81 % at 24 h (Lagos; T2c). The model has no weather-forecast (NWP) input, so
   it cannot know tomorrow's clouds. This is the main limit of the solar forecast.
2. **Demand: the easiest of the three.** The load models cut the RMSE of "same hour
   yesterday" by 31.46 % (Lagos) and 32.26 % (Abuja), with an
   nMAE of about 12.1 % of mean load, and the skill hardly changes with lead
   time (T2c). The freezer load (critical) is forecast better than lights and fans
   (nMAE 12.39 % vs 35.27 % in Lagos).
3. **Grid outages: only the next few hours are predictable.** Over all leads the
   Markov forecast is only 1.62-3.37 % better than the hour-of-day
   average. Knowing whether the grid is on now helps a lot 1 h ahead
   (17.51-25.77 %) and almost nothing at 6 h and beyond
   (0.78-2.05 %). The synthetic outages have no memory
   beyond the current state, so this is the expected pattern, and real outage data could
   behave differently.
4. **The outage forecaster copes with a wrong outage pattern of the same kind; real
   outage data were not tested.** Trained on one synthetic outage pattern and tested on
   another of the same Markov type (T2b), its Brier score rises by at most
   4.33 % against a refitted forecaster. With outages half as long it becomes slightly
   worse than the hour-of-day average in lagos_bandA (-0.87 %) and lagos_bandB
   (-0.27 %). This says nothing about how a forecaster would do on
   real outage records, which may follow a different kind of pattern.

## RQ2. How much can the system reduce energy cost while meeting critical demand?

Three rule-based baselines, all without forecasts: RB-LF and RB-CC are the usual
"grid-first" installer settings (the grid charges the battery whenever it is on); RB-SBU
is the inverter's own solar-first mode ("SBU priority", Growatt manual defaults: back to
the grid at 0.5 / 0.95 SOC, and the grid never charges the battery).
Operating cost = grid + petrol + battery wear (NGN per year). Penalties (non-critical load
shed at NGN 1000 per kWh, generator starts at NGN 200 each) are kept out of the
cost and shown in "cost + penalties" (T3).

| Scenario | RB-LF | RB-CC | RB-SBU | MPC-F | MPC-PF (bound) | MPC-F saving vs RB-LF (%) | MPC-F saving vs RB-SBU (%) | share of the PF saving captured (%) | RB-LF cost + penalties | MPC-F cost + penalties | unmet critical load, all strategies (kWh) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lagos_bandA | 290,259 | 290,259 | 182,694 | 118,442 | 101,205 | 59.19 | 35.17 | 90.88 | 290,259 | 118,957 | 0 |
| lagos_bandB | 102,947 | 102,947 | 286,279 | 79,663 | 63,363 | 22.62 | 72.17 | 58.82 | 102,947 | 91,540 | 0 |
| abuja_bandB | 100,519 | 100,519 | 171,276 | 66,678 | 58,190 | 33.67 | 61.07 | 79.95 | 100,519 | 67,406 | 0 |
| abuja_survey | 195,745 | 204,698 | 1,014,047 | 100,163 | 63,281 | 48.83 | 90.12 | 72.16 | 201,945 | 122,890 | 0 |

**Findings**

1. **MPC-F is cheaper than all three rules in all four scenarios, and no critical load
   is lost.** It saves 22.62-59.19 % against RB-LF, 35.17-90.12 % against RB-SBU, and captures
   58.82-90.88 % of what a controller with perfect foresight could save.
   Unmet critical (freezer) load is 0 kWh in every one of the 20 runs. The saving is
   largest where grid power is expensive (Band A tariff: 59.19 %) or the grid
   is poor (abuja_survey: 48.83 %), and smallest on a cheap, fairly reliable Band B grid
   (lagos_bandB: 22.62 %).
2. **Most of the saving comes from using more of the solar energy.** The grid-first rules
   charge the battery from the grid whenever it is on, so the battery is full when the sun
   rises and PV is thrown away. In lagos_bandA, curtailed PV falls from
   1,354 kWh (RB-LF) to 278 kWh (MPC-F), the renewable fraction rises from
   0.47 to 0.90, and the grid bill falls from NGN 280,132 to
   71,748.
3. **A simple solar-first setting does not get this saving by itself.** On the dear Band A
   tariff RB-SBU is 37.06 % cheaper than RB-LF, yet MPC-F is still 35.17 % cheaper
   than RB-SBU. On Band B and in abuja_survey RB-SBU is the *most expensive* strategy
   (NGN 286,279 against 102,947 for RB-LF in lagos_bandB). It empties the battery into
   the load down to the back-to-grid point, so outages often find it half empty and
   the generator has to run: 640 h a year in abuja_survey against 58 h for
   RB-LF, and 147 h against 0 h in lagos_bandB. This is not caused by the chosen
   settings: across the ten inverter settings tried on 2024 (back-to-grid point and
   whether the grid may charge the battery; T3b), RB-SBU is never cheaper than RB-LF in
   the three Band B scenarios (best case: -18.53 % in lagos_bandB,
   -13.79 % in abuja_bandB, -86.80 % in abuja_survey; negative = dearer). Using the battery for
   solar energy *and* keeping it full before outages needs to know what is coming: that
   is what the forecasts add.
4. **Where the generator matters (abuja_survey), MPC-F runs it less and at a better
   load.** Generator hours fall from 58 (RB-LF) to 15, petrol from
   54.52 L to 18.74 L, and the average loading rises from 30.00 % to
   77.04 % of rated (share of run hours below 50 % load: 100 % vs
   0 %). Cycle charging (RB-CC) loads the generator better too but costs more than
   RB-LF (saving -4.57 %, i.e. dearer), because it charges the battery with expensive
   petrol power. In the other three scenarios the grid-first rules never start the
   generator: the
   5.12 kWh battery rides through the short Band A and B outages.
5. **Counting penalties makes the saving smaller.** MPC-F sometimes switches off lights and
   fans instead of starting the generator (10.48 kWh in lagos_bandB,
   19.73 kWh in abuja_survey per year; no rule sheds any). With penalties the
   saving in lagos_bandB falls from 22.62 % to 11.08 %, and in abuja_survey
   from 48.83 % to 39.15 % (T4 reference rows). MPC-F also needed the
   simulator's emergency generator start in 6 hours of the year across the four
   scenarios: hours in which the battery could not cover the load and no generator run
   had been planned.

## RQ3. How well does it perform under uncertain solar, grid availability and demand?

One factor at a time on lagos_bandB and abuja_survey, whole 2025 test year, MPC weights
fixed at their 2024 values (T4). Cells: MPC-F saving vs RB-LF on cost (%) / on cost +
penalties (%).

| Factor, level | lagos_bandB | abuja_survey |
|---|---|---|
| Reference | 22.62 / 11.08 | 48.83 / 39.15 |
| Petrol NGN 1,200.00/L | 26.15 / 14.73 | 25.21 / 12.62 |
| Petrol NGN 2,500.00/L | 13.24 / 1.55 | 54.92 / 47.22 |
| Grid Band A | 57.46 / 56.43 | 65.65 / 65.17 |
| Grid Band C | 11.09 / -8.24 | 33.37 / 29.63 |
| Mean outage length x0.5 | 26.96 / 21.22 | 31.98 / 30.45 |
| Mean outage length x2 | 21.80 / 9.21 | 55.63 / 47.24 |
| Evening outage factor 1.0 | 19.87 / 7.93 | 44.89 / 34.67 |
| Evening outage factor 2.0 | 23.69 / 13.77 | 52.04 / 42.70 |
| Fridge use factor 1.2 | 35.74 / 32.85 | 38.41 / 34.70 |
| Fridge use factor 1.8 | 10.01 / -5.27 | 38.53 / 27.94 |
| Battery 2.56 kWh | 17.03 / 3.81 | 71.76 / 64.83 |
| Battery 10.24 kWh | 35.57 / 35.57 | 43.08 / 42.89 |
| PV 1.1 kWp | **-40.26** / **-78.89** | 27.34 / 12.72 |
| PV 3.3 kWp | 37.39 / 30.77 | 45.72 / 38.94 |
| Forecast: actual + noise 0 % | 31.65 / 25.60 | 46.47 / 36.53 |
| Forecast: actual + noise 20 % | 24.76 / 19.13 | 41.16 / 31.67 |
| Forecast: perfect PV, load and grid | 34.49 / 33.68 | **20.99** / **5.30** |
| Outage model mismatch, length x2 (forecaster not refitted) | 31.69 / 23.60 | 72.86 / 67.37 |

**Findings**

1. **The saving survives most changes, and critical load is always met.** On operating
   cost, MPC-F beats RB-LF at every level except one: across all 71 rows of T4 (the
   reference row is repeated in each factor block) the
   saving ranges from -40.26 % to 72.86 %. Unmet critical load is
   0 kWh in every MPC-F run of T4 and there were 0 solver fallbacks. Savings
   grow with a dearer grid tariff (Band A) and with a bigger battery or more PV in
   lagos_bandB. Dearer petrol raises the saving in abuja_survey, where RB-LF runs the
   generator 58 h, but lowers it in lagos_bandB, where RB-LF never runs it and MPC-F runs
   it 8 h.
2. **It fails with a small solar array on a cheap grid.** With 1.1 kWp in
   lagos_bandB, MPC-F costs NGN 167,379 against NGN 119,335 for RB-LF
   (generator 39 h vs 1 h; non-critical load shed 39.06 kWh). With little spare
   solar there is little to gain, while RB-LF simply keeps the battery full from the cheap
   grid. MPC-F, with weights tuned for the reference array, is more often caught by outages with a
   low battery (likely cause; the reserve itself is not the problem: without it the cost
   is far higher, METHODS section 7.7). Two more cases turn negative once penalties are
   counted: Band C in lagos_bandB
   (-8.24 %) and fridge use factor 1.8 (-5.27 %), mostly from shed
   fans and lights during outages and extra generator starts.
3. **Better information does not always mean lower cost.** In lagos_bandB, forecasts closer
   to the truth help (perfect forecast: 34.49 % vs 22.62 % with the ML
   forecasts). In abuja_survey the perfect forecast gives the *smallest* saving
   (20.99 %; MPC-F NGN 154,663 vs 100,163 with the ML forecasts). The
   outage-reserve weight was tuned on 2024 with the ML forecaster; with a certain (0/1)
   grid forecast the same reserve over-protects the battery during known outages and the
   generator runs more (diagnostic in METHODS section 7.7). The weights belong to the
   forecaster they were tuned with.
4. **Outages twice as long as the forecaster expects did not hurt here, for the same
   reason.** With a forecaster
   fitted on the reference outages but tested on outages twice as long, MPC-F saved
   72.86 % in abuja_survey, against 55.63 % with a refitted forecaster. This
   is not evidence that a wrong model is better: it is the same reserve-weight
   interaction. Other mismatches (outages half as long, no evening peak) cost a little
   (T4 column `mpc_f_refitted_saving_vs_rb_lf_pct`). The controller copes with these
   mismatches, but it is not "tuned once, right everywhere".

5. **Against the solar-first rule, MPC-F wins at every level.** Across all rows of T4,
   MPC-F is 22.59-93.76 % cheaper than RB-SBU, including the 1.1 kWp case where it loses
   to RB-LF. RB-SBU beats RB-LF only where solar-first pays on its own: the Band A tariff
   (NGN 208,610 against 287,829 in lagos_bandB) and a 10.24 kWh battery in lagos_bandB
   (NGN 85,824 against 103,115), where half the battery is still a large reserve.
   The smallest MPC-F margin over RB-SBU is in that big-battery case.

## RQ4. What trade-offs arise among cost, unmet load, battery wear, generator use and computation?

Compute was measured on the development laptop, one thread, one run at a time, over the
whole 2025 test year (T5, column `environment`: laptop: Apple M1 Pro, 8 cores, 16 GB, macOS-26.4.1-arm64-arm-64bit-Mach-O). These are
**not** Raspberry Pi timings. The two-week container run (`--cpus=1 --memory=1g`) was
**not run**, because the Docker daemon was not running (T5, `docker` row); no container
numbers exist.

| Strategy | Decision time median (ms) | p95 (ms) | max (ms) | peak memory, whole process (MB) | model files (kB) | code lines |
|---|---|---|---|---|---|---|
| MPC-F | 15.36-16.57 | 18.98-32.56 | 177.61 | 250.0 | 1,443.2-1,793.2 | 1,059 |
| MPC-PF | 11.79-12.62 | 14.88-25.55 | 143.11 | 263.5 | - | 743 |
| RB-LF | 0.0008 | 0.0009 | 4.0439 | 250.3 | - | 398 |
| RB-SBU | 0.0009 | 0.0012 | 0.0446 | 250.1 | - | 398 |

Ranges are over the four scenarios. Of the MPC-F decision time, the forecast takes a
median of 6.56-7.18 ms and the HiGHS solve 8.57-9.06 ms. Of
70,080 MPC solves, 0 were not optimal (within the 1 % gap), 0 reached the 10 s
time limit and 0 fell back to the rules; the largest MIP gap was 0.0100.

**Findings**

1. **Computation is not the bottleneck.** One MPC-F decision (forecast + MILP + solve)
   takes about 17 ms on one laptop core and at most 178 ms in a whole year, against
   a decision interval of one hour and a 10 s solver limit. The whole Python process
   (libraries, simulator and five years of data included) peaked at
   263.5 MB. The rules' process is about as large (RB-LF up to 250.3 MB), so this
   figure is mostly Python and its libraries, not the controller. Even a much slower edge
   device has a large margin, but this was not measured on one; the container test is
   still to be run.
2. **Lower cost is bought with more battery cycling.** MPC-F uses the battery much more:
   214.35 equivalent full cycles a year in lagos_bandA against 49.76 for RB-LF, and a
   battery wear cost of NGN 43,620 against 10,127. Wear is priced inside the
   objective (throughput proxy), so this is a deliberate trade; at this rate the
   battery's rated 6000 cycles would last decades, so calendar ageing, not cycling,
   would limit its life (not modelled).
3. **Lower cost is also bought with some non-critical load shed, never critical load.**
   MPC-F sheds up to 19.73 kWh of fans and lights a year; no rule sheds any; unmet
   critical load is 0 kWh everywhere (F5, right panel). Where the generator matters it
   runs less and fuller, so petrol CO2 in abuja_survey falls from 126.46 kg to
   43.46 kg a year.
4. **Extra computation is not what limits the saving.** The 48 h perfect-foresight
   MPC-PF takes no longer per decision than MPC-F (median 12.62 ms; MPC-F's time includes
   the forecast) yet saves more. The gap between them comes from information, horizon
   (24 h vs 48 h) and the reserve weights: even with perfect forecasts MPC-F stays well
   below MPC-PF in abuja_survey (RQ3, finding 3). Solver time is not the limit, so on an
   edge device the forecasts and the weights matter more than spare computing power.

## Surprises and caveats

- **The baselines are fixed installer settings, not the best possible rules.** Much of
  MPC-F's saving is PV that the grid-first rules waste. The inverter's solar-first mode
  (RB-SBU) was added to test this: it captures part of the saving on Band A but is the
  dearest strategy elsewhere (RQ2, finding 3). A cleverer rule (for example, switching
  between the two modes by season or band) was not tried.
- **Synthetic outages.** The grid data come from a Markov model, and the forecaster is a
  Markov model of the same family. Real outage records could be harder or easier to
  forecast. Grid hours are calibrated to NERC band minimums and the PeopleSuN FCT median.
- **The battery is large for this load.** Outside abuja_survey the rules never start the
  generator, so fuel savings exist only in abuja_survey; elsewhere the saving is grid and
  PV use.
- **Percentages can look large when a baseline is bad.** With a 2.56 kWh battery in
  abuja_survey, RB-LF runs the generator 918 h and costs NGN 1,471,716, so
  MPC-F's 71.76 % saving says more about the rule than about MPC-F.
- **The MPC weights are tied to the forecaster** (RQ3, finding 3). They were chosen per
  scenario on 2024 and not re-tuned for the sensitivity runs.
- **Hour 0 is measured, not forecast.** The controller sees the actual PV, load and grid
  state of the hour it decides, as an inverter would; only the next 24 hours are forecast.
- **Penalties change the picture in a few cases**; report cost and cost + penalties side
  by side.
- **Compute numbers are from a laptop**, single thread; no Raspberry Pi and no container
  run were measured, and no scaling factor was applied.
- **Inputs were rebuilt** after the original step-1 code was lost; the 2025 input numbers
  differ slightly from the brief's section-4 table (METHODS section 2).
- **Simulation only.** None of these are measured savings of a real shop.
