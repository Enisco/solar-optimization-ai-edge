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
