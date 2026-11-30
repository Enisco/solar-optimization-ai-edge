"""Tests for the edge benchmark (milestone 6, brief section 6.7). Run: python -m pytest -q

Only the last test needs the data files and the fitted forecasters (skipped without them).
"""

import numpy as np
import pytest

from src import config, mpc
from src.edge_benchmark import (
    CONTROLLER_FILES,
    TimedController,
    code_lines,
    controller_code_lines,
    lines_of_code_table,
    percentiles,
    single_thread_env,
    solver_summary,
    timing_frame,
)
from src.inputs import scenario_prices
from src.mpc import ForecastHorizon, LiveForecastHorizon, MPCController, PerfectForesight
from src.rule_based import LoadFollowing
from src.run_edge_benchmark import docker_command, skipped_docker_row
from src.simulator import check_run, reference_plant, run
from tests.test_mpc import WEIGHTS, observation, random_inputs

PLANT = reference_plant()


class LeadCodedForecaster:
    """Fake forecaster: each forecast value is the target hour's row number. Offers both
    the batch method and the hourly forecast() call, like forecasting.ScenarioForecaster."""

    def predict_matrix(self, df, issue_pos):
        target = np.asarray(issue_pos)[:, None] + np.arange(1, 25)[None, :]
        return {n: target.astype(float) for n in mpc.FORECAST_COLUMNS}

    def forecast(self, inputs, issue_time):
        pos = inputs.index.get_loc(issue_time)
        values = self.predict_matrix(inputs, [pos])

        class Forecast:
            pass

        f = Forecast()
        for name, matrix in values.items():
            setattr(f, name, matrix[0])
        return f


def test_live_forecast_horizon_equals_the_batch_horizon_and_times_every_call():
    """The hourly (live) forecaster path gives the same horizons as the batch path, also
    at the very end of the data where the last forecast is reused."""
    inputs = random_inputs(300, seed=2)
    period = inputs.iloc[250:]
    batch = ForecastHorizon(LeadCodedForecaster(), inputs, period.index)
    live = LiveForecastHorizon(LeadCodedForecaster(), inputs, period.index)
    for k in range(len(period)):
        obs = observation(period, k)
        a, b = batch(obs), live(obs)
        for name in ("pv_kw", "load_critical_kw", "load_noncritical_kw", "p_grid_on"):
            assert getattr(a, name).tolist() == getattr(b, name).tolist()
    assert len(live.forecast_s) == len(period)
    assert all(t >= 0 for t in live.forecast_s)


def test_timed_controller_changes_no_decision():
    """Wrapping a controller for timing leaves the simulated flows unchanged."""
    inputs = random_inputs(48, seed=5)
    plain = run(PLANT, LoadFollowing(), inputs)
    timed = TimedController(LoadFollowing())
    wrapped = run(PLANT, timed, inputs)
    assert wrapped.equals(plain)
    assert len(timed.decide_s) == len(timed.rss_mb) == len(inputs)
    assert min(timed.rss_mb) > 0


def test_timing_frame_and_solver_summary_of_an_mpc_run():
    inputs = random_inputs(12, seed=3)
    prices = scenario_prices("abuja_survey")
    controller = MPCController("MPC-PF", PLANT, prices, WEIGHTS, PerfectForesight(inputs))
    timed = TimedController(controller)
    hourly = run(PLANT, timed, inputs)
    check_run(PLANT, hourly)
    frame = timing_frame(timed, inputs.index)
    assert list(frame.index) == list(inputs.index)
    assert (frame["decide_ms"] >= frame["solve_ms"]).all()  # a decision includes its solve
    summary = solver_summary(frame)
    assert summary["solves"] == 12
    assert summary["fallbacks"] == 0
    assert summary["solver_status"] == "optimal: 12"
    assert summary["solve_ms_p50"] <= summary["solve_ms_p95"] <= summary["solve_ms_max"]


def test_rule_based_run_has_no_solver_summary():
    inputs = random_inputs(5, seed=1)
    timed = TimedController(LoadFollowing())
    run(PLANT, timed, inputs)
    assert solver_summary(timing_frame(timed, inputs.index)) == {}


def test_percentiles_by_hand():
    out = percentiles(range(1, 101), "x")
    assert out == {"x_p50": 50.5, "x_p95": pytest.approx(95.05), "x_max": 100.0}


def test_code_lines_skip_blank_and_comment_lines(tmp_path):
    path = tmp_path / "example.py"
    path.write_text('"""Docstring."""\n\n# a comment\nx = 1  # counted\n    # indented comment\n')
    assert code_lines(path) == (5, 2)


def test_lines_of_code_table_knows_every_controller_file():
    table = lines_of_code_table()
    names = {f.removeprefix("src/") for f in table["file"]}
    for files in CONTROLLER_FILES.values():
        assert set(files) <= names
    # MPC-F needs the rules (fallback) and more: more lines than the rule-based controller.
    assert controller_code_lines("MPC-F", table) > controller_code_lines("RB-LF", table)


def test_single_thread_settings():
    env = single_thread_env()
    assert env and set(env.values()) == {"1"}
    assert config.MPC["solver"]["threads"] == 1


def test_docker_command_has_the_brief_limits():
    """brief 6.7: --cpus=1 --memory=1g on python:3.13-slim (arm64)."""
    cmd = docker_command()
    docker = config.EDGE_BENCHMARK["docker"]
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "--cpus=1" in cmd and "--memory=1g" in cmd
    assert docker["image"] == "python:3.13-slim" and docker["image"] in cmd
    assert cmd[cmd.index("--platform") + 1] == "linux/arm64"
    assert "scikit-learn==" in cmd[-1]  # same version as the one that saved the models
    assert f"--hours {docker['hours']}" in cmd[-1]


def test_skipped_container_run_is_reported_not_invented():
    row = skipped_docker_row({"ran": False, "message": "daemon not running"})
    assert row["note"].startswith("NOT RUN")
    assert not any(k.endswith(("_ms_p50", "_mb")) for k in row)  # no numbers made up


def test_live_forecasts_equal_the_batch_forecasts_on_real_data():
    """With the real forecaster, the hourly API used by the benchmark gives the same
    horizon values as the batch forecasts used in the main runs (so the same decisions)."""
    from src.forecasting import load_forecaster, model_path
    from src.inputs import load_scenario

    scenario = "lagos_bandA"
    if not (config.PROCESSED_DIR / f"{scenario}.csv").exists():
        pytest.skip("run python -m src.build_inputs first")
    if not model_path("grid", scenario, "final").exists():
        pytest.skip("run python -m src.run_forecasts first")
    all_inputs = load_scenario(scenario)
    period = all_inputs[all_inputs.index.year == config.TEST_YEAR].iloc[:4]
    forecaster = load_forecaster(scenario, "final")
    batch = ForecastHorizon(forecaster, all_inputs, period.index)
    live = LiveForecastHorizon(forecaster, all_inputs, period.index)
    for k in range(len(period)):
        obs = observation(period, k)
        a, b = batch(obs), live(obs)
        for name in ("pv_kw", "load_critical_kw", "load_noncritical_kw", "p_grid_on"):
            np.testing.assert_allclose(getattr(a, name), getattr(b, name), rtol=0, atol=1e-12)
