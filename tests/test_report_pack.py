"""Tests for the report pack, the single entry point and the rerun check (milestone 8).

Run: python -m pytest -q. The test of the real RESULTS template reads the pack tables,
which are in git.
"""

import json
from importlib.util import find_spec

import matplotlib.image as mpimg
import pandas as pd
import pytest

from src import check_rerun, config, figures, report_pack, run_all
from src.report_pack import (
    parse_placeholder,
    render,
    resolve,
    show,
    t1_table,
    t2c_table,
    typed_numbers,
)
from src.tune_mpc import config_mismatches

TOY = {
    "T9": pd.DataFrame(
        {"scenario": ["a", "a", "b"], "strategy": ["X", "Y", "X"], "cost": ["10", "20", "30"]}
    )
}


# ---------------------------------------------------------------------------
# T1 and T2c
# ---------------------------------------------------------------------------
def test_show_formats_config_values():
    assert show(2.0) == "2"
    assert show(0.95) == "0.95"
    assert show([1.1, 2.2, 3.3]) == "1.1 / 2.2 / 3.3"
    assert show("Deye") == "Deye"


def test_t1_reads_config_and_every_row_has_a_source():
    t1 = t1_table()
    assert (t1["source"].str.len() > 0).all()
    assert (t1["value"].str.len() > 0).all()
    value = t1.set_index("parameter")["value"]
    assert value["Petrol"] == show(config.PETROL["price_ngn_per_l"])
    assert value["Capacity"] == show(config.BATTERY["capacity_kwh"])
    assert value["Rated power"] == show(config.GENERATOR["rated_kw"])
    assert value["Wear cost per kWh discharged"] == show(config.battery_wear_cost_ngn_per_kwh())
    for scenario, w in config.MPC_WEIGHTS.items():
        row = f"{scenario}: MPC-F reserve penalty / N / terminal factor"
        assert value[row] == show(list(w["MPC-F"].values()))


def test_t1_marks_assumptions():
    """Values that config.py labels ASSUMPTION carry the word in T1 too."""
    source = t1_table().set_index("parameter")["source"]
    for name in ["Ground albedo", "Import limit", "Minimum load", "Start cost (penalty)",
                 "Value of lost load, critical", "Charge / discharge efficiency"]:  # fmt: skip
        assert "ASSUMPTION" in source[name]


def test_t2c_skill_against_climatology():
    by_lead = pd.DataFrame(
        {
            "target": ["pv", "pv", "pv", "pv", "load_total"],
            "scope": ["lagos"] * 5,
            "model": ["HGB", "climatology", "HGB", "climatology", "HGB"],
            "lead_h": [1, 1, 2, 2, 1],
            "rmse_kw": [0.1, 0.2, 0.15, 0.2, 0.05],
        }
    )
    t2c = t2c_table(by_lead)
    assert set(t2c["lead_h"]) == {1}  # lead 2 is not one of T2C_LEADS
    pv_hgb = t2c[(t2c["target"] == "pv") & (t2c["model"] == "HGB")]
    assert pv_hgb["skill_vs_climatology_pct"].iloc[0] == pytest.approx(50.0)
    assert t2c[t2c["target"] == "load_total"]["skill_vs_climatology_pct"].isna().all()


# ---------------------------------------------------------------------------
# RESULTS.md placeholders
# ---------------------------------------------------------------------------
def test_parse_placeholder():
    table, filters, column, fmt = parse_placeholder(" T9 | scenario=a; strategy=X | cost | .1f ")
    assert (table, filters, column, fmt) == (
        "T9",
        {"scenario": "a", "strategy": "X"},
        "cost",
        ".1f",
    )
    assert parse_placeholder("T9 | | max(cost)")[1:] == ({}, "max(cost)", "")


def test_resolve_one_cell_and_aggregates():
    assert resolve(TOY, "T9 | scenario=a; strategy=Y | cost | .1f")[0] == "20.0"
    assert resolve(TOY, "T9 | scenario=a; strategy=Y | cost")[0] == "20"
    assert resolve(TOY, "T9 | strategy=X | max(cost) | .0f")[0] == "30"
    assert resolve(TOY, "T9 | | sum(cost) | ,.0f")[0] == "60"
    assert resolve(TOY, "T9 | | count(cost) | .0f")[0] == "3"
    _, source = resolve(TOY, "T9 | scenario=b | cost | .0f")
    assert source == {"table": "T9", "rows": "scenario=b", "column": "cost", "n_rows": 1}


def test_resolve_names_the_placeholder_when_table_or_column_is_wrong():
    with pytest.raises(ValueError, match="no table T7"):
        resolve(TOY, "T7 | | cost | .0f")
    with pytest.raises(ValueError, match="no column"):
        resolve(TOY, "T9 | site=a | cost | .0f")
    with pytest.raises(ValueError, match="no column"):
        resolve(TOY, "T9 | | max(price) | .0f")


def test_render_refuses_a_placeholder_split_over_two_lines():
    with pytest.raises(ValueError, match="not filled"):
        render("cost {{T9 | scenario=b |\n cost | .0f}}", TOY)


def test_results_md_is_up_to_date_with_the_tables():
    """The committed RESULTS.md must equal a fresh render of the template."""
    tables = report_pack.pack_tables()
    if not report_pack.RESULTS.exists() or not {"T1", "T2c"} <= tables.keys():
        pytest.skip("run python -m src.report_pack first")
    md, _ = render(report_pack.TEMPLATE.read_text(), tables)
    assert md == report_pack.RESULTS.read_text(), "run python -m src.report_pack"


def test_t1_has_rule_thresholds_and_scenario_bands():
    value = t1_table().set_index("parameter")["value"]
    assert value["Generator start (all rules, grid off)"] == show(config.RULES["gen_start_soc"])
    sbu = [config.SBU["back_to_grid_soc"], config.SBU["back_to_battery_soc"]]
    assert value["RB-SBU: back to grid / back to battery"] == show(sbu)
    survey = value["abuja_survey: grid hours per day / mean outage / tariff band"]
    assert survey.endswith(f"/ {config.SCENARIOS['abuja_survey']['band']}")


def test_resolve_refuses_ambiguous_or_missing_rows():
    with pytest.raises(ValueError, match="2 rows"):
        resolve(TOY, "T9 | scenario=a | cost | .0f")
    with pytest.raises(ValueError, match="0 rows"):
        resolve(TOY, "T9 | scenario=c | cost | .0f")


def test_typed_numbers_are_found_outside_placeholders_only():
    assert typed_numbers("saves 22.62 % and NGN 1,000") == ["22.62", "1,000"]
    assert typed_numbers("in 2025, 24 h ahead, METHODS section 7.7") == []
    assert typed_numbers("saves {{T9 | | max(cost) | .2f}} %") == []


def test_render_fills_placeholders_and_lists_sources():
    md, sources = render("# Costs\nmax {{T9 | | max(cost) | .0f}}, a/X {{T9 | scenario=a; "
                         "strategy=X | cost | .0f}}", TOY)  # fmt: skip
    assert md == "# Costs\nmax 30, a/X 10\n"
    assert list(sources["section"]) == ["Costs", "Costs"]
    assert list(sources["value"]) == ["30", "10"]
    with pytest.raises(ValueError, match="typed by hand"):
        render("costs 12.5 % less", TOY)


def test_real_results_template_resolves_against_the_pack_tables():
    template = report_pack.TEMPLATE.read_text()
    assert typed_numbers(template) == []
    tables = report_pack.pack_tables()
    if not {"T1", "T2c"} <= tables.keys():
        pytest.skip("run python -m src.report_pack first")
    md, sources = render(template, tables)
    assert "{{" not in md
    assert set(sources["table"]) <= set(tables)
    assert len(sources) > 100


def test_architecture_figure_is_report_width(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORT_DIR", tmp_path)
    path = figures.architecture_figure()
    height, width = mpimg.imread(path).shape[:2]
    assert width == round(config.REPORT_FIGURE["width_in"] * config.REPORT_FIGURE["dpi"])
    assert height > 0


# ---------------------------------------------------------------------------
# Single entry point and weight check
# ---------------------------------------------------------------------------
def test_run_all_steps_exist_and_are_ordered():
    for name in run_all.STEP_NAMES:
        assert find_spec(f"src.{name}") is not None, name
    assert run_all.STEP_NAMES[0] == "build_inputs"
    assert run_all.STEP_NAMES[-1] == "report_pack"


def test_run_all_select_steps():
    assert run_all.select_steps() == run_all.STEP_NAMES
    assert run_all.select_steps(start="run_mpc")[0] == "run_mpc"
    assert run_all.select_steps(only=["report_pack", "run_mpc"]) == ["run_mpc", "report_pack"]
    assert "tune_mpc" not in run_all.select_steps(skip=["tune_mpc"])


def test_config_mismatches_finds_changed_weights():
    rows = []
    for scenario, by_strategy in config.MPC_WEIGHTS.items():
        for strategy, w in by_strategy.items():
            rows.append({"scenario": scenario, "strategy": strategy, **w,
                         "cost_plus_penalties_ngn": 1.0})  # fmt: skip
    table = pd.DataFrame(rows)
    assert config_mismatches(table) == []
    table.loc[0, "terminal_factor"] = 99.0
    assert len(config_mismatches(table)) == 1


# ---------------------------------------------------------------------------
# Rerun check
# ---------------------------------------------------------------------------
def write_csv(root, rel, frame):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def test_check_rerun_statuses(tmp_path):
    here, other = tmp_path / "here", tmp_path / "other"
    base = pd.DataFrame({"cost_total_ngn": [1.0, 2.0], "solve_ms_p50": [3.0, 4.0]})
    write_csv(here, "results/same.csv", base)
    write_csv(other, "results/same.csv", base)
    write_csv(here, "results/timing.csv", base)
    write_csv(other, "results/timing.csv", base.assign(solve_ms_p50=[5.0, 6.0]))
    write_csv(here, "results/cost.csv", base)
    write_csv(other, "results/cost.csv", base.assign(cost_total_ngn=[1.0, 2.5]))
    write_csv(here, "results/only_here.csv", base)
    for root, cpus in [(here, 1), (other, 1)]:
        command = {"ran": False, "command": f"docker run --cpus={cpus} -v {root.resolve()}:/w"}
        (root / "results" / "status.json").write_text(json.dumps(command))
        changed = {"ran": False, "command": f"docker run --cpus={cpus + (root == other)} -v "
                   f"{root.resolve()}:/w"}  # fmt: skip
        (root / "results" / "changed.json").write_text(json.dumps(changed))
        (root / "results" / "fig.png").write_bytes(b"png")
    status = check_rerun.check(here, other).set_index("file")["status"]
    assert status["results/same.csv"] == "identical"
    assert status["results/timing.csv"] == "same apart from timing"
    assert status["results/cost.csv"] == "differs"
    assert status["results/only_here.csv"] == "missing in rerun"
    assert status["results/status.json"] == "same apart from folder path"
    assert status["results/changed.json"] == "differs"  # --cpus changed, not just the folder
    assert status["results/fig.png"] == "identical"


def test_timing_columns_are_only_times_and_memory():
    timing = ["decide_ms_p50", "solve_ms_max", "setup_ms", "wall_s", "solve_s", "fit_seconds",
              "rss_peak_mb", "max_rss_os_mb"]  # fmt: skip
    results = ["cost_total_ngn", "gen_starts", "n_pairs", "solves", "model_files_kb",
               "mip_gap_max", "battery_efc", "fallbacks"]  # fmt: skip
    assert all(check_rerun.TIMING_COLUMN.search(c) for c in timing)
    assert not any(check_rerun.TIMING_COLUMN.search(c) for c in results)


def test_every_worded_claim_of_results_holds():
    tables = report_pack.pack_tables()
    if not {"T3", "T3b", "T4", "T5"} <= tables.keys():
        pytest.skip("pack tables missing")
    broken = [claim for claim, holds in report_pack.claims(tables) if not holds]
    assert broken == []
