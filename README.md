# Edge-AI decision support for solar-battery operation in Nigerian SMEs

Simulation code for the MIT 8212 seminar (Miva Open University). It compares rule-based
control of a shop's solar + battery + grid + petrol generator system with a forecast-driven,
outage-aware model predictive controller. **All results are simulated, not measured.**

Full specification: `docs/PROJECT_BRIEF.md`. Short version and rules: `CLAUDE.md`.

## Folder layout

```
src/                 the code (one module per job; run as python -m src.<module>)
  config.py          every parameter and its source: the single source of truth
tests/               pytest tests
data/raw/            inputs we did not make (PeopleSuN survey, NASA POWER cache)
data/processed/      files the code builds (not in git; rebuild with build_inputs)
results/             tables and figures the code produces
results/report_pack/ the final hand-over (brief, section 10)
docs/                brief, approved topic, chapters 1-2, course guideline
```

## Quick start

```
source .venv/bin/activate
pip install -r requirements.txt
python check_setup.py            # checks packages and the HiGHS solver
python -m src.build_inputs       # builds hourly inputs for the 4 scenarios
python -m pytest                 # runs the tests
ruff check . && ruff format .    # code style checks
```

## Run the whole study (milestone 8)

```
source .venv/bin/activate
python -m src.run_all --list         # the 9 steps, in order
caffeinate -i python -m src.run_all  # everything, about 2.5 hours (Mac kept awake; leave it idle)
python -m src.run_all --from run_mpc # start at a step
python -m src.report_pack            # only rebuild T1, T2c, F1, environment.txt, RESULTS.md
python -m src.check_rerun <folder>   # compare another copy's outputs with this one
```

The hand-over is `results/report_pack/`: `RESULTS.md` (start here), `METHODS.md`,
`tables/`, `figures/`, `environment.txt`. Every number in RESULTS.md comes from a table in
`tables/` (see `RESULTS_number_sources.csv`); edit the text in
`src/templates/RESULTS_template.md`, never RESULTS.md itself.

## Decision-support view (milestone 7, figure F6)

The owner-facing page shows, for one chosen hour of 2025, the MPC's plan for the next
24 hours: grid, battery, generator and switched-off load; expected cost; battery SOC; and
warnings. It also lets you mark load groups as critical or not. It calls the real
forecaster and MPC, so it needs the forecasters (`python -m src.run_forecasts`). The
battery level comes from the saved MPC-F run (`python -m src.run_mpc`); without it, the
page starts at 50 %.

```
source .venv/bin/activate
python -m streamlit run src/dss_app.py    # opens http://localhost:8501 in your browser
python -m src.dss_screenshot              # saves results/report_pack/figures/F6_dss_view.png
```

The screenshot uses Microsoft Edge through Playwright. If Edge is not installed, run
`playwright install chromium` once.
