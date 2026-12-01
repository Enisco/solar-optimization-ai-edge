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
| PV | Lagos | gradient boosting | {{T2 | target=pv; scope=lagos; model=HGB | mae_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=HGB | rmse_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=HGB | nmae_pct | .2f}} | {{T2 | target=pv; scope=lagos; model=HGB | skill_rmse_pct | .2f}} |
| PV | Lagos | climatology | {{T2 | target=pv; scope=lagos; model=climatology | mae_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=climatology | rmse_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=climatology | nmae_pct | .2f}} | {{T2 | target=pv; scope=lagos; model=climatology | skill_rmse_pct | .2f}} |
| PV | Lagos | persistence | {{T2 | target=pv; scope=lagos; model=persistence | mae_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=persistence | rmse_kw | .4f}} | {{T2 | target=pv; scope=lagos; model=persistence | nmae_pct | .2f}} | reference |
| PV | Abuja | gradient boosting | {{T2 | target=pv; scope=abuja; model=HGB | mae_kw | .4f}} | {{T2 | target=pv; scope=abuja; model=HGB | rmse_kw | .4f}} | {{T2 | target=pv; scope=abuja; model=HGB | nmae_pct | .2f}} | {{T2 | target=pv; scope=abuja; model=HGB | skill_rmse_pct | .2f}} |
| PV | Abuja | climatology | {{T2 | target=pv; scope=abuja; model=climatology | mae_kw | .4f}} | {{T2 | target=pv; scope=abuja; model=climatology | rmse_kw | .4f}} | {{T2 | target=pv; scope=abuja; model=climatology | nmae_pct | .2f}} | {{T2 | target=pv; scope=abuja; model=climatology | skill_rmse_pct | .2f}} |
| Load (total) | Lagos | gradient boosting | {{T2 | target=load_total; scope=lagos; model=HGB | mae_kw | .4f}} | {{T2 | target=load_total; scope=lagos; model=HGB | rmse_kw | .4f}} | {{T2 | target=load_total; scope=lagos; model=HGB | nmae_pct | .2f}} | {{T2 | target=load_total; scope=lagos; model=HGB | skill_rmse_pct | .2f}} |
| Load (total) | Lagos | same hour yesterday | {{T2 | target=load_total; scope=lagos; model=seasonal_naive | mae_kw | .4f}} | {{T2 | target=load_total; scope=lagos; model=seasonal_naive | rmse_kw | .4f}} | {{T2 | target=load_total; scope=lagos; model=seasonal_naive | nmae_pct | .2f}} | reference |
| Load (total) | Abuja | gradient boosting | {{T2 | target=load_total; scope=abuja; model=HGB | mae_kw | .4f}} | {{T2 | target=load_total; scope=abuja; model=HGB | rmse_kw | .4f}} | {{T2 | target=load_total; scope=abuja; model=HGB | nmae_pct | .2f}} | {{T2 | target=load_total; scope=abuja; model=HGB | skill_rmse_pct | .2f}} |
| Load, critical | Lagos | gradient boosting | {{T2 | target=load_critical; scope=lagos; model=HGB | mae_kw | .4f}} | {{T2 | target=load_critical; scope=lagos; model=HGB | rmse_kw | .4f}} | {{T2 | target=load_critical; scope=lagos; model=HGB | nmae_pct | .2f}} | {{T2 | target=load_critical; scope=lagos; model=HGB | skill_rmse_pct | .2f}} |
| Load, non-critical | Lagos | gradient boosting | {{T2 | target=load_noncritical; scope=lagos; model=HGB | mae_kw | .4f}} | {{T2 | target=load_noncritical; scope=lagos; model=HGB | rmse_kw | .4f}} | {{T2 | target=load_noncritical; scope=lagos; model=HGB | nmae_pct | .2f}} | {{T2 | target=load_noncritical; scope=lagos; model=HGB | skill_rmse_pct | .2f}} |

Grid availability, P(grid on) (T2; Brier skill = 1 - Brier score / Brier score of the
hour-of-day climatology):

| Scenario | Brier, Markov | Brier, climatology | Brier skill (%) | Brier skill at 1 h lead (%) | at 24 h lead (%) |
|---|---|---|---|---|---|
| lagos_bandA | {{T2 | target=grid_on_probability; scope=lagos_bandA; model=Markov | brier | .4f}} | {{T2 | target=grid_on_probability; scope=lagos_bandA; model=climatology | brier | .4f}} | {{T2 | target=grid_on_probability; scope=lagos_bandA; model=Markov | brier_skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=lagos_bandA; model=Markov; lead_h=1 | skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=lagos_bandA; model=Markov; lead_h=24 | skill_pct | .2f}} |
| lagos_bandB | {{T2 | target=grid_on_probability; scope=lagos_bandB; model=Markov | brier | .4f}} | {{T2 | target=grid_on_probability; scope=lagos_bandB; model=climatology | brier | .4f}} | {{T2 | target=grid_on_probability; scope=lagos_bandB; model=Markov | brier_skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=lagos_bandB; model=Markov; lead_h=1 | skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=lagos_bandB; model=Markov; lead_h=24 | skill_pct | .2f}} |
| abuja_bandB | {{T2 | target=grid_on_probability; scope=abuja_bandB; model=Markov | brier | .4f}} | {{T2 | target=grid_on_probability; scope=abuja_bandB; model=climatology | brier | .4f}} | {{T2 | target=grid_on_probability; scope=abuja_bandB; model=Markov | brier_skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=abuja_bandB; model=Markov; lead_h=1 | skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=abuja_bandB; model=Markov; lead_h=24 | skill_pct | .2f}} |
| abuja_survey | {{T2 | target=grid_on_probability; scope=abuja_survey; model=Markov | brier | .4f}} | {{T2 | target=grid_on_probability; scope=abuja_survey; model=climatology | brier | .4f}} | {{T2 | target=grid_on_probability; scope=abuja_survey; model=Markov | brier_skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=abuja_survey; model=Markov; lead_h=1 | skill_pct | .2f}} | {{T2c | target=grid_on_probability; scope=abuja_survey; model=Markov; lead_h=24 | skill_pct | .2f}} |

**Findings**

1. **Solar: good in the next few hours, close to the seasonal average beyond that.** The
   gradient-boosting model beats persistence by {{T2 | target=pv; scope=lagos; model=HGB | skill_rmse_pct | .2f}} % (Lagos) and
   {{T2 | target=pv; scope=abuja; model=HGB | skill_rmse_pct | .2f}} % (Abuja), but the plain hour x month average already does
   {{T2 | target=pv; scope=lagos; model=climatology | skill_rmse_pct | .2f}} % and {{T2 | target=pv; scope=abuja; model=climatology | skill_rmse_pct | .2f}} %. Against that average the model's RMSE is
   {{T2c | target=pv; scope=lagos; model=HGB; lead_h=1 | skill_vs_climatology_pct | .2f}} % lower at 1 h ahead, {{T2c | target=pv; scope=lagos; model=HGB; lead_h=6 | skill_vs_climatology_pct | .2f}} % at 6 h and only
   {{T2c | target=pv; scope=lagos; model=HGB; lead_h=24 | skill_vs_climatology_pct | .2f}} % at 24 h (Lagos; T2c). The model has no weather-forecast (NWP) input, so
   it cannot know tomorrow's clouds. This is the main limit of the solar forecast.
2. **Demand: the easiest of the three.** The load models cut the RMSE of "same hour
   yesterday" by {{T2 | target=load_total; scope=lagos; model=HGB | skill_rmse_pct | .2f}} % (Lagos) and {{T2 | target=load_total; scope=abuja; model=HGB | skill_rmse_pct | .2f}} % (Abuja), with an
   nMAE of about {{T2 | target=load_total; scope=lagos; model=HGB | nmae_pct | .1f}} % of mean load, and the skill hardly changes with lead
   time (T2c). The freezer load (critical) is forecast better than lights and fans
   (nMAE {{T2 | target=load_critical; scope=lagos; model=HGB | nmae_pct | .2f}} % vs {{T2 | target=load_noncritical; scope=lagos; model=HGB | nmae_pct | .2f}} % in Lagos).
3. **Grid outages: only the next few hours are predictable.** Over all leads the
   Markov forecast is only {{T2 | target=grid_on_probability; model=Markov | min(brier_skill_pct) | .2f}}-{{T2 | target=grid_on_probability; model=Markov | max(brier_skill_pct) | .2f}} % better than the hour-of-day
   average. Knowing whether the grid is on now helps a lot 1 h ahead
   ({{T2c | target=grid_on_probability; model=Markov; lead_h=1 | min(skill_pct) | .2f}}-{{T2c | target=grid_on_probability; model=Markov; lead_h=1 | max(skill_pct) | .2f}} %) and almost nothing at 6 h and beyond
   ({{T2c | target=grid_on_probability; model=Markov; lead_h=6 | min(skill_pct) | .2f}}-{{T2c | target=grid_on_probability; model=Markov; lead_h=6 | max(skill_pct) | .2f}} %). The synthetic outages have no memory
   beyond the current state, so this is the expected pattern, and real outage data could
   behave differently.
4. **The outage forecaster copes with a wrong outage pattern of the same kind; real
   outage data were not tested.** Trained on one synthetic outage pattern and tested on
   another of the same Markov type (T2b), its Brier score rises by at most
   {{T2b | | max(brier_increase_from_mismatch_pct) | .2f}} % against a refitted forecaster. With outages half as long it becomes slightly
   worse than the hour-of-day average in lagos_bandA ({{T2b | scenario=lagos_bandA; mismatch_case=outage_length_x0.5 | bss_mismatched_vs_climatology_pct | .2f}} %) and lagos_bandB
   ({{T2b | scenario=lagos_bandB; mismatch_case=outage_length_x0.5 | bss_mismatched_vs_climatology_pct | .2f}} %). This says nothing about how a forecaster would do on
   real outage records, which may follow a different kind of pattern.

## RQ2. How much can the system reduce energy cost while meeting critical demand?

Three rule-based baselines, all without forecasts: RB-LF and RB-CC are the usual
"grid-first" installer settings (the grid charges the battery whenever it is on); RB-SBU
is the inverter's own solar-first mode ("SBU priority", Growatt manual defaults: back to
the grid at {{T1 | parameter=RB-SBU: back to grid / back to battery | value}} SOC, and the grid never charges the battery).
Operating cost = grid + petrol + battery wear (NGN per year). Penalties (non-critical load
shed at NGN {{T1 | parameter=Value of lost load, non-critical | value}} per kWh, generator starts at NGN {{T1 | parameter=Start cost (penalty) | value}} each) are kept out of the
cost and shown in "cost + penalties" (T3).

| Scenario | RB-LF | RB-CC | RB-SBU | MPC-F | MPC-PF (bound) | MPC-F saving vs RB-LF (%) | MPC-F saving vs RB-SBU (%) | share of the PF saving captured (%) | RB-LF cost + penalties | MPC-F cost + penalties | unmet critical load, all strategies (kWh) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lagos_bandA | {{T3 | scenario=lagos_bandA; strategy=RB-LF | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=RB-CC | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=RB-SBU | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-F | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-PF | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_sbu_pct | .2f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-F | pf_saving_captured_pct | .2f}} | {{T3 | scenario=lagos_bandA; strategy=RB-LF | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA; strategy=MPC-F | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=lagos_bandA | sum(unmet_critical_kwh) | .0f}} |
| lagos_bandB | {{T3 | scenario=lagos_bandB; strategy=RB-LF | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=RB-CC | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=RB-SBU | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-F | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-PF | cost_total_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-F | saving_vs_rb_sbu_pct | .2f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-F | pf_saving_captured_pct | .2f}} | {{T3 | scenario=lagos_bandB; strategy=RB-LF | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB; strategy=MPC-F | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=lagos_bandB | sum(unmet_critical_kwh) | .0f}} |
| abuja_bandB | {{T3 | scenario=abuja_bandB; strategy=RB-LF | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=RB-CC | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=RB-SBU | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-F | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-PF | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-F | saving_vs_rb_sbu_pct | .2f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-F | pf_saving_captured_pct | .2f}} | {{T3 | scenario=abuja_bandB; strategy=RB-LF | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB; strategy=MPC-F | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=abuja_bandB | sum(unmet_critical_kwh) | .0f}} |
| abuja_survey | {{T3 | scenario=abuja_survey; strategy=RB-LF | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=RB-CC | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=RB-SBU | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=MPC-F | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=MPC-PF | cost_total_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} | {{T3 | scenario=abuja_survey; strategy=MPC-F | saving_vs_rb_sbu_pct | .2f}} | {{T3 | scenario=abuja_survey; strategy=MPC-F | pf_saving_captured_pct | .2f}} | {{T3 | scenario=abuja_survey; strategy=RB-LF | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=abuja_survey; strategy=MPC-F | cost_plus_penalties_ngn | ,.0f}} | {{T3 | scenario=abuja_survey | sum(unmet_critical_kwh) | .0f}} |

**Findings**

1. **MPC-F is cheaper than all three rules in all four scenarios, and no critical load
   is lost.** It saves {{T3 | strategy=MPC-F | min(saving_vs_rb_lf_pct) | .2f}}-{{T3 | strategy=MPC-F | max(saving_vs_rb_lf_pct) | .2f}} % against RB-LF, {{T3 | strategy=MPC-F | min(saving_vs_rb_sbu_pct) | .2f}}-{{T3 | strategy=MPC-F | max(saving_vs_rb_sbu_pct) | .2f}} % against RB-SBU, and captures
   {{T3 | strategy=MPC-F | min(pf_saving_captured_pct) | .2f}}-{{T3 | strategy=MPC-F | max(pf_saving_captured_pct) | .2f}} % of what a controller with perfect foresight could save.
   Unmet critical (freezer) load is {{T3 | | max(unmet_critical_kwh) | .0f}} kWh in every one of the {{T3 | | count(cost_total_ngn) | .0f}} runs. The saving is
   largest where grid power is expensive (Band A tariff: {{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} %) or the grid
   is poor (abuja_survey: {{T3 | scenario=abuja_survey; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} %), and smallest on a cheap, fairly reliable Band B grid
   (lagos_bandB: {{T3 | scenario=lagos_bandB; strategy=MPC-F | saving_vs_rb_lf_pct | .2f}} %).
2. **Most of the saving comes from using more of the solar energy.** The grid-first rules
   charge the battery from the grid whenever it is on, so the battery is full when the sun
   rises and PV is thrown away. In lagos_bandA, curtailed PV falls from
   {{T3 | scenario=lagos_bandA; strategy=RB-LF | pv_curtailed_kwh | ,.0f}} kWh (RB-LF) to {{T3 | scenario=lagos_bandA; strategy=MPC-F | pv_curtailed_kwh | ,.0f}} kWh (MPC-F), the renewable fraction rises from
   {{T3 | scenario=lagos_bandA; strategy=RB-LF | renewable_fraction | .2f}} to {{T3 | scenario=lagos_bandA; strategy=MPC-F | renewable_fraction | .2f}}, and the grid bill falls from NGN {{T3 | scenario=lagos_bandA; strategy=RB-LF | cost_grid_ngn | ,.0f}} to
   {{T3 | scenario=lagos_bandA; strategy=MPC-F | cost_grid_ngn | ,.0f}}.
3. **A simple solar-first setting does not get this saving by itself.** On the dear Band A
   tariff RB-SBU is {{T3 | scenario=lagos_bandA; strategy=RB-SBU | saving_vs_rb_lf_pct | .2f}} % cheaper than RB-LF, yet MPC-F is still {{T3 | scenario=lagos_bandA; strategy=MPC-F | saving_vs_rb_sbu_pct | .2f}} % cheaper
   than RB-SBU. On Band B and in abuja_survey RB-SBU is the *most expensive* strategy
   (NGN {{T3 | scenario=lagos_bandB; strategy=RB-SBU | cost_total_ngn | ,.0f}} against {{T3 | scenario=lagos_bandB; strategy=RB-LF | cost_total_ngn | ,.0f}} for RB-LF in lagos_bandB). It empties the battery into
   the load down to the back-to-grid point, so outages often find it half empty and
   the generator has to run: {{T3 | scenario=abuja_survey; strategy=RB-SBU | gen_hours | .0f}} h a year in abuja_survey against {{T3 | scenario=abuja_survey; strategy=RB-LF | gen_hours | .0f}} h for
   RB-LF, and {{T3 | scenario=lagos_bandB; strategy=RB-SBU | gen_hours | .0f}} h against {{T3 | scenario=lagos_bandB; strategy=RB-LF | gen_hours | .0f}} h in lagos_bandB. This is not caused by the chosen
   settings: across the ten inverter settings tried on 2024 (back-to-grid point and
   whether the grid may charge the battery; T3b), RB-SBU is never cheaper than RB-LF in
   the three Band B scenarios (best case: {{T3b | scenario=lagos_bandB | max(rb_sbu_saving_vs_rb_lf_pct) | .2f}} % in lagos_bandB,
   {{T3b | scenario=abuja_bandB | max(rb_sbu_saving_vs_rb_lf_pct) | .2f}} % in abuja_bandB, {{T3b | scenario=abuja_survey | max(rb_sbu_saving_vs_rb_lf_pct) | .2f}} % in abuja_survey; negative = dearer). Using the battery for
   solar energy *and* keeping it full before outages needs to know what is coming: that
   is what the forecasts add.
4. **Where the generator matters (abuja_survey), MPC-F runs it less and at a better
   load.** Generator hours fall from {{T3 | scenario=abuja_survey; strategy=RB-LF | gen_hours | .0f}} (RB-LF) to {{T3 | scenario=abuja_survey; strategy=MPC-F | gen_hours | .0f}}, petrol from
   {{T3 | scenario=abuja_survey; strategy=RB-LF | fuel_l | .2f}} L to {{T3 | scenario=abuja_survey; strategy=MPC-F | fuel_l | .2f}} L, and the average loading rises from {{T3 | scenario=abuja_survey; strategy=RB-LF | gen_avg_loading_pct | .2f}} % to
   {{T3 | scenario=abuja_survey; strategy=MPC-F | gen_avg_loading_pct | .2f}} % of rated (share of run hours below 50 % load: {{T3 | scenario=abuja_survey; strategy=RB-LF | gen_low_load_hours_pct | .0f}} % vs
   {{T3 | scenario=abuja_survey; strategy=MPC-F | gen_low_load_hours_pct | .0f}} %). Cycle charging (RB-CC) loads the generator better too but costs more than
   RB-LF (saving {{T3 | scenario=abuja_survey; strategy=RB-CC | saving_vs_rb_lf_pct | .2f}} %, i.e. dearer), because it charges the battery with expensive
   petrol power. In the other three scenarios the grid-first rules never start the
   generator: the
   {{T1 | parameter=Capacity | value}} kWh battery rides through the short Band A and B outages.
5. **Counting penalties makes the saving smaller.** MPC-F sometimes switches off lights and
   fans instead of starting the generator ({{T3 | scenario=lagos_bandB; strategy=MPC-F | shed_noncritical_kwh | .2f}} kWh in lagos_bandB,
   {{T3 | scenario=abuja_survey; strategy=MPC-F | shed_noncritical_kwh | .2f}} kWh in abuja_survey per year; no rule sheds any). With penalties the
   saving in lagos_bandB falls from {{T4 | scenario=lagos_bandB; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_pct | .2f}} % to {{T4 | scenario=lagos_bandB; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} %, and in abuja_survey
   from {{T4 | scenario=abuja_survey; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_pct | .2f}} % to {{T4 | scenario=abuja_survey; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} % (T4 reference rows). MPC-F also needed the
   simulator's emergency generator start in {{T3 | strategy=MPC-F | sum(gen_fallback_hours) | .0f}} hours of the year across the four
   scenarios: hours in which the battery could not cover the load and no generator run
   had been planned.

## RQ3. How well does it perform under uncertain solar, grid availability and demand?

One factor at a time on lagos_bandB and abuja_survey, whole 2025 test year, MPC weights
fixed at their 2024 values (T4). Cells: MPC-F saving vs RB-LF on cost (%) / on cost +
penalties (%).

| Factor, level | lagos_bandB | abuja_survey |
|---|---|---|
| Reference | {{T4 | scenario=lagos_bandB; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=fuel_price; is_reference=True | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Petrol {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 1,200.00/L | level}} | {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 1,200.00/L | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 1,200.00/L | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=fuel_price; level=NGN 1,200.00/L | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=fuel_price; level=NGN 1,200.00/L | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Petrol {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 2,500.00/L | level}} | {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 2,500.00/L | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=fuel_price; level=NGN 2,500.00/L | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=fuel_price; level=NGN 2,500.00/L | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=fuel_price; level=NGN 2,500.00/L | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Grid Band A | {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band A | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band A | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=grid_band; level=Band A | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=grid_band; level=Band A | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Grid Band C | {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band C | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band C | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=grid_band; level=Band C | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=grid_band; level=Band C | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Mean outage length x0.5 | {{T4 | scenario=lagos_bandB; factor=outage_length; level=x0.5 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=outage_length; level=x0.5 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=outage_length; level=x0.5 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=outage_length; level=x0.5 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Mean outage length x2 | {{T4 | scenario=lagos_bandB; factor=outage_length; level=x2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=outage_length; level=x2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=outage_length; level=x2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=outage_length; level=x2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Evening outage factor {{T4 | scenario=lagos_bandB; factor=evening_factor; level=1.0 | level}} | {{T4 | scenario=lagos_bandB; factor=evening_factor; level=1.0 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=evening_factor; level=1.0 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=evening_factor; level=1.0 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=evening_factor; level=1.0 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Evening outage factor {{T4 | scenario=lagos_bandB; factor=evening_factor; level=2.0 | level}} | {{T4 | scenario=lagos_bandB; factor=evening_factor; level=2.0 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=evening_factor; level=2.0 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=evening_factor; level=2.0 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=evening_factor; level=2.0 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Fridge use factor {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.2 | level}} | {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=fridge_use_factor; level=1.2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=fridge_use_factor; level=1.2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Fridge use factor {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.8 | level}} | {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.8 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.8 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=fridge_use_factor; level=1.8 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=fridge_use_factor; level=1.8 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Battery {{T4 | scenario=lagos_bandB; factor=battery; level=2.56 kWh | level}} | {{T4 | scenario=lagos_bandB; factor=battery; level=2.56 kWh | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=battery; level=2.56 kWh | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Battery {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | level}} | {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=battery; level=10.24 kWh | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=battery; level=10.24 kWh | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| PV {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | level}} | **{{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | mpc_f_saving_vs_rb_lf_pct | .2f}}** / **{{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}}** | {{T4 | scenario=abuja_survey; factor=pv; level=1.1 kWp | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=pv; level=1.1 kWp | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| PV {{T4 | scenario=lagos_bandB; factor=pv; level=3.3 kWp | level}} | {{T4 | scenario=lagos_bandB; factor=pv; level=3.3 kWp | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=pv; level=3.3 kWp | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=pv; level=3.3 kWp | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=pv; level=3.3 kWp | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Forecast: {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 0 % | level}} | {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 0 % | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 0 % | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=forecast_quality; level=actual + noise 0 % | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=forecast_quality; level=actual + noise 0 % | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Forecast: {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 20 % | level}} | {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 20 % | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=actual + noise 20 % | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=forecast_quality; level=actual + noise 20 % | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=forecast_quality; level=actual + noise 20 % | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |
| Forecast: perfect PV, load and grid | {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | **{{T4 | scenario=abuja_survey; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_pct | .2f}}** / **{{T4 | scenario=abuja_survey; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}}** |
| Outage model mismatch, length x2 (forecaster not refitted) | {{T4 | scenario=lagos_bandB; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=lagos_bandB; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} | {{T4 | scenario=abuja_survey; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_saving_vs_rb_lf_pct | .2f}} / {{T4 | scenario=abuja_survey; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} |

**Findings**

1. **The saving survives most changes, and critical load is always met.** On operating
   cost, MPC-F beats RB-LF at every level except one: across all {{T4 | | count(mpc_f_saving_vs_rb_lf_pct) | .0f}} rows of T4 (the
   reference row is repeated in each factor block) the
   saving ranges from {{T4 | | min(mpc_f_saving_vs_rb_lf_pct) | .2f}} % to {{T4 | | max(mpc_f_saving_vs_rb_lf_pct) | .2f}} %. Unmet critical load is
   {{T4 | | max(mpc_f_unmet_critical_kwh) | .0f}} kWh in every MPC-F run of T4 and there were {{T4 | | sum(mpc_f_solver_fallbacks) | .0f}} solver fallbacks. Savings
   grow with a dearer grid tariff (Band A) and with a bigger battery or more PV in
   lagos_bandB. Dearer petrol raises the saving in abuja_survey, where RB-LF runs the
   generator {{T4 | scenario=abuja_survey; factor=fuel_price; is_reference=True | rb_lf_gen_hours | .0f}} h, but lowers it in lagos_bandB, where RB-LF never runs it and MPC-F runs
   it {{T4 | scenario=lagos_bandB; factor=fuel_price; is_reference=True | mpc_f_gen_hours | .0f}} h.
2. **It fails with a small solar array on a cheap grid.** With {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | level}} in
   lagos_bandB, MPC-F costs NGN {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | mpc_f_cost_ngn | ,.0f}} against NGN {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | rb_lf_cost_ngn | ,.0f}} for RB-LF
   (generator {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | mpc_f_gen_hours | .0f}} h vs {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | rb_lf_gen_hours | .0f}} h; non-critical load shed {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | mpc_f_shed_noncritical_kwh | .2f}} kWh). With little spare
   solar there is little to gain, while RB-LF simply keeps the battery full from the cheap
   grid. MPC-F, with weights tuned for the reference array, is more often caught by outages with a
   low battery (likely cause; the reserve itself is not the problem: without it the cost
   is far higher, METHODS section 7.7). Two more cases turn negative once penalties are
   counted: Band C in lagos_bandB
   ({{T4 | scenario=lagos_bandB; factor=grid_band; level=Band C | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} %) and fridge use factor {{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.8 | level}} ({{T4 | scenario=lagos_bandB; factor=fridge_use_factor; level=1.8 | mpc_f_saving_vs_rb_lf_with_penalties_pct | .2f}} %), mostly from shed
   fans and lights during outages and extra generator starts.
3. **Better information does not always mean lower cost.** In lagos_bandB, forecasts closer
   to the truth help (perfect forecast: {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_pct | .2f}} % vs {{T4 | scenario=lagos_bandB; factor=forecast_quality; level=ML forecasts (reference) | mpc_f_saving_vs_rb_lf_pct | .2f}} % with the ML
   forecasts). In abuja_survey the perfect forecast gives the *smallest* saving
   ({{T4 | scenario=abuja_survey; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_saving_vs_rb_lf_pct | .2f}} %; MPC-F NGN {{T4 | scenario=abuja_survey; factor=forecast_quality; level=perfect PV, load and grid | mpc_f_cost_ngn | ,.0f}} vs {{T4 | scenario=abuja_survey; factor=forecast_quality; level=ML forecasts (reference) | mpc_f_cost_ngn | ,.0f}} with the ML forecasts). The
   outage-reserve weight was tuned on 2024 with the ML forecaster; with a certain (0/1)
   grid forecast the same reserve over-protects the battery during known outages and the
   generator runs more (diagnostic in METHODS section 7.7). The weights belong to the
   forecaster they were tuned with.
4. **Outages twice as long as the forecaster expects did not hurt here, for the same
   reason.** With a forecaster
   fitted on the reference outages but tested on outages twice as long, MPC-F saved
   {{T4 | scenario=abuja_survey; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_saving_vs_rb_lf_pct | .2f}} % in abuja_survey, against {{T4 | scenario=abuja_survey; factor=outage_model_mismatch; level=outage_length_x2 | mpc_f_refitted_saving_vs_rb_lf_pct | .2f}} % with a refitted forecaster. This
   is not evidence that a wrong model is better: it is the same reserve-weight
   interaction. Other mismatches (outages half as long, no evening peak) cost a little
   (T4 column `mpc_f_refitted_saving_vs_rb_lf_pct`). The controller copes with these
   mismatches, but it is not "tuned once, right everywhere".

5. **Against the solar-first rule, MPC-F wins at every level.** Across all rows of T4,
   MPC-F is {{T4 | | min(mpc_f_saving_vs_rb_sbu_pct) | .2f}}-{{T4 | | max(mpc_f_saving_vs_rb_sbu_pct) | .2f}} % cheaper than RB-SBU, including the {{T4 | scenario=lagos_bandB; factor=pv; level=1.1 kWp | level}} case where it loses
   to RB-LF. RB-SBU beats RB-LF only where solar-first pays on its own: the Band A tariff
   (NGN {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band A | rb_sbu_cost_ngn | ,.0f}} against {{T4 | scenario=lagos_bandB; factor=grid_band; level=Band A | rb_lf_cost_ngn | ,.0f}} in lagos_bandB) and a {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | level}} battery in lagos_bandB
   (NGN {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | rb_sbu_cost_ngn | ,.0f}} against {{T4 | scenario=lagos_bandB; factor=battery; level=10.24 kWh | rb_lf_cost_ngn | ,.0f}}), where half the battery is still a large reserve.
   The smallest MPC-F margin over RB-SBU is in that big-battery case.

## RQ4. What trade-offs arise among cost, unmet load, battery wear, generator use and computation?

Compute was measured on the development laptop, one thread, one run at a time, over the
whole 2025 test year (T5, column `environment`: {{T5 | label=laptop; scenario=abuja_survey; strategy=MPC-F | environment}}). These are
**not** Raspberry Pi timings. The two-week container run (`--cpus=1 --memory=1g`) was
**not run**, because the Docker daemon was not running (T5, `docker` row); no container
numbers exist.

| Strategy | Decision time median (ms) | p95 (ms) | max (ms) | peak memory, whole process (MB) | model files (kB) | code lines |
|---|---|---|---|---|---|---|
| MPC-F | {{T5 | label=laptop; strategy=MPC-F | min(decide_ms_p50) | .2f}}-{{T5 | label=laptop; strategy=MPC-F | max(decide_ms_p50) | .2f}} | {{T5 | label=laptop; strategy=MPC-F | min(decide_ms_p95) | .2f}}-{{T5 | label=laptop; strategy=MPC-F | max(decide_ms_p95) | .2f}} | {{T5 | label=laptop; strategy=MPC-F | max(decide_ms_max) | .2f}} | {{T5 | label=laptop; strategy=MPC-F | max(max_rss_os_mb) | .1f}} | {{T5 | label=laptop; strategy=MPC-F | min(model_files_kb) | ,.1f}}-{{T5 | label=laptop; strategy=MPC-F | max(model_files_kb) | ,.1f}} | {{T5 | label=laptop; scenario=abuja_survey; strategy=MPC-F | controller_code_lines | ,.0f}} |
| MPC-PF | {{T5 | label=laptop; strategy=MPC-PF | min(decide_ms_p50) | .2f}}-{{T5 | label=laptop; strategy=MPC-PF | max(decide_ms_p50) | .2f}} | {{T5 | label=laptop; strategy=MPC-PF | min(decide_ms_p95) | .2f}}-{{T5 | label=laptop; strategy=MPC-PF | max(decide_ms_p95) | .2f}} | {{T5 | label=laptop; strategy=MPC-PF | max(decide_ms_max) | .2f}} | {{T5 | label=laptop; strategy=MPC-PF | max(max_rss_os_mb) | .1f}} | - | {{T5 | label=laptop; scenario=abuja_survey; strategy=MPC-PF | controller_code_lines | ,.0f}} |
| RB-LF | {{T5 | label=laptop; strategy=RB-LF | max(decide_ms_p50) | .4f}} | {{T5 | label=laptop; strategy=RB-LF | max(decide_ms_p95) | .4f}} | {{T5 | label=laptop; strategy=RB-LF | max(decide_ms_max) | .4f}} | {{T5 | label=laptop; strategy=RB-LF | max(max_rss_os_mb) | .1f}} | - | {{T5 | label=laptop; scenario=abuja_survey; strategy=RB-LF | controller_code_lines | ,.0f}} |
| RB-SBU | {{T5 | label=laptop; strategy=RB-SBU | max(decide_ms_p50) | .4f}} | {{T5 | label=laptop; strategy=RB-SBU | max(decide_ms_p95) | .4f}} | {{T5 | label=laptop; strategy=RB-SBU | max(decide_ms_max) | .4f}} | {{T5 | label=laptop; strategy=RB-SBU | max(max_rss_os_mb) | .1f}} | - | {{T5 | label=laptop; scenario=abuja_survey; strategy=RB-SBU | controller_code_lines | ,.0f}} |

Ranges are over the four scenarios. Of the MPC-F decision time, the forecast takes a
median of {{T5 | label=laptop; strategy=MPC-F | min(forecast_ms_p50) | .2f}}-{{T5 | label=laptop; strategy=MPC-F | max(forecast_ms_p50) | .2f}} ms and the HiGHS solve {{T5 | label=laptop; strategy=MPC-F | min(solve_ms_p50) | .2f}}-{{T5 | label=laptop; strategy=MPC-F | max(solve_ms_p50) | .2f}} ms. Of
{{T5 | label=laptop | sum(solves) | ,.0f}} MPC solves, {{T5 | label=laptop | sum(solves_not_optimal) | .0f}} were not optimal (within the 1 % gap), {{T5 | label=laptop | sum(solves_at_time_limit) | .0f}} reached the 10 s
time limit and {{T5 | label=laptop | sum(fallbacks) | .0f}} fell back to the rules; the largest MIP gap was {{T5 | label=laptop | max(mip_gap_max) | .4f}}.

**Findings**

1. **Computation is not the bottleneck.** One MPC-F decision (forecast + MILP + solve)
   takes about {{T5 | label=laptop; strategy=MPC-F | max(decide_ms_p50) | .0f}} ms on one laptop core and at most {{T5 | label=laptop; strategy=MPC-F | max(decide_ms_max) | .0f}} ms in a whole year, against
   a decision interval of one hour and a 10 s solver limit. The whole Python process
   (libraries, simulator and five years of data included) peaked at
   {{T5 | label=laptop | max(max_rss_os_mb) | .1f}} MB. The rules' process is about as large (RB-LF up to {{T5 | label=laptop; strategy=RB-LF | max(max_rss_os_mb) | .1f}} MB), so this
   figure is mostly Python and its libraries, not the controller. Even a much slower edge
   device has a large margin, but this was not measured on one; the container test is
   still to be run.
2. **Lower cost is bought with more battery cycling.** MPC-F uses the battery much more:
   {{T3 | scenario=lagos_bandA; strategy=MPC-F | battery_efc | .2f}} equivalent full cycles a year in lagos_bandA against {{T3 | scenario=lagos_bandA; strategy=RB-LF | battery_efc | .2f}} for RB-LF, and a
   battery wear cost of NGN {{T3 | scenario=lagos_bandA; strategy=MPC-F | cost_wear_ngn | ,.0f}} against {{T3 | scenario=lagos_bandA; strategy=RB-LF | cost_wear_ngn | ,.0f}}. Wear is priced inside the
   objective (throughput proxy), so this is a deliberate trade; at this rate the
   battery's rated {{T1 | parameter=Cycle life (90 % DoD) | value}} cycles would last decades, so calendar ageing, not cycling,
   would limit its life (not modelled).
3. **Lower cost is also bought with some non-critical load shed, never critical load.**
   MPC-F sheds up to {{T3 | strategy=MPC-F | max(shed_noncritical_kwh) | .2f}} kWh of fans and lights a year; no rule sheds any; unmet
   critical load is {{T3 | | max(unmet_critical_kwh) | .0f}} kWh everywhere (F5, right panel). Where the generator matters it
   runs less and fuller, so petrol CO2 in abuja_survey falls from {{T3 | scenario=abuja_survey; strategy=RB-LF | co2_kg | .2f}} kg to
   {{T3 | scenario=abuja_survey; strategy=MPC-F | co2_kg | .2f}} kg a year.
4. **Extra computation is not what limits the saving.** The 48 h perfect-foresight
   MPC-PF takes no longer per decision than MPC-F (median {{T5 | label=laptop; strategy=MPC-PF | max(decide_ms_p50) | .2f}} ms; MPC-F's time includes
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
- **Percentages can look large when a baseline is bad.** With a {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | level}} battery in
  abuja_survey, RB-LF runs the generator {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | rb_lf_gen_hours | .0f}} h and costs NGN {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | rb_lf_cost_ngn | ,.0f}}, so
  MPC-F's {{T4 | scenario=abuja_survey; factor=battery; level=2.56 kWh | mpc_f_saving_vs_rb_lf_pct | .2f}} % saving says more about the rule than about MPC-F.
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
