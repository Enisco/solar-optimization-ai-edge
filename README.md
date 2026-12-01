# Edge-AI decision support for solar-battery operation in Nigerian SMEs

Small businesses in Nigeria, such as provision stores, cold-drink sellers and pharmacies,
depend on electricity they cannot count on. Grid supply comes and goes for hours at a
time, and the usual backup is a petrol generator, which is expensive to run since fuel
subsidies ended. It is also noisy and polluting. For a shop with freezers, an outage
that outlasts the backup means spoiled stock. Rooftop solar with a battery is spreading
fast as the answer, but the hybrid inverters that run these systems follow fixed
installer settings. They either keep the battery topped up from the grid, so free solar
energy is wasted, or run on the battery first, so it is often half empty when the next
outage arrives and the generator has to start.

This project builds and tests a smarter controller for such a system: solar panels,
lithium battery, grid and petrol generator. Every hour it forecasts the next 24 hours of
sunshine, shop demand and the chance that the grid is on. It then plans the cheapest way
to keep the shop running (model predictive control), with the freezers always protected.
It is designed to run on a low-cost edge device next to the inverter, without a cloud
connection. A simple owner dashboard shows the plan, the expected cost and any warnings.

The controller is compared with today's standard inverter settings in four realistic
Lagos and Abuja scenarios. The scenarios use real weather data, survey-based shop
demand, Nigerian electricity tariff bands and petrol prices. All results come from a
computer simulation of a full year, not from a real shop: they show what the approach
could save, not savings that have been measured.

## 1. Set up (once)

Run every command from this folder (the project root). This needs Python 3.13.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python check_setup.py                  # checks the packages and the HiGHS solver
```

In each new terminal afterwards, run `source .venv/bin/activate` first.

## 2. Run the whole study

```
caffeinate -i python -m src.run_all    # about 2.5 h; keeps the Mac awake
```

- The first run needs internet once, to download NASA POWER weather data.
- To see the steps, run `python -m src.run_all --list`.
- To restart from a step, run `python -m src.run_all --from run_mpc`.

## 3. Or run one step at a time (in this order)

| Command | Time | Writes |
|---|---|---|
| `python -m src.build_inputs` | 1 min | `data/processed/`, `results/inputs_summary.csv` |
| `python -m src.run_baselines` | 1 min | `results/annual_baselines.csv`, T3b |
| `python -m src.run_forecasts` | 5 min | `results/models/`, T2, T2b |
| `python -m src.tune_mpc` | 70 min | `results/mpc/tuning_2024.csv` |
| `python -m src.run_mpc` | 3 min | T3, F2, F3 |
| `python -m src.run_sensitivity` | 35 min | T4, F4 |
| `python -m src.run_edge_benchmark` | 17 min | T5, F5 |
| `python -m src.dss_screenshot` | 1 min | F6 |
| `python -m src.report_pack` | 1 min | T1, T2c, F1, `environment.txt`, `RESULTS.md` |

Each step prints its main numbers in the terminal.

## 4. Where the results are

```
results/report_pack/RESULTS.md      start here: results for each research question
results/report_pack/METHODS.md      how everything was done
results/report_pack/MILESTONES.md   notes and open questions for the student
results/report_pack/tables/         T1-T5 (CSV)
results/report_pack/figures/        F1-F6 (PNG)
```

To change the wording of `RESULTS.md`, edit `src/templates/RESULTS_template.md`, then run
`python -m src.report_pack`.

## 5. Owner dashboard (local)

```
python -m streamlit run src/dss_app.py # opens http://localhost:8501
```

This needs `run_forecasts` and `run_mpc` to have been run first.

`dss_screenshot` (F6) uses Microsoft Edge. If Edge is not installed, run
`playwright install chromium` once.

## 6. Checks

```
python -m pytest -q                    # tests
ruff check . && ruff format --check .  # code style
python -m src.check_rerun <folder>     # compare another copy's outputs with this one
```

## Folders

- `src/`: code. `src/config.py` holds every parameter and its source.
- `tests/`: tests.
- `data/raw/`: survey and weather inputs.
- `data/processed/`: built inputs, not kept in git.
- `results/`: outputs.
