"""Milestone 8: run the whole study from the raw data to the report pack, in order.

Run: python -m src.run_all                 (everything, about 2.5 hours on the laptop)
     python -m src.run_all --list          (show the steps)
     python -m src.run_all --from run_mpc  (start at a step, e.g. after a change)
     python -m src.run_all --only report_pack
     python -m src.run_all --skip tune_mpc run_edge_benchmark

Each step is the same command a person would type (python -m src.<step>), run in a new
process from the project root with the same Python. The chain stops at the first step
that fails, so later steps never use stale inputs. Steps (brief, sections 4-10):

1. build_inputs        hourly 2021-2025 inputs for the 4 scenarios (step 1)
2. run_baselines       RB-LF, RB-CC, RB-SBU, 2025 (milestones 2, 9)
3. run_forecasts       forecasters and RQ1 table T2 (milestone 3)
4. tune_mpc            MPC weights on 2024; stops if config.MPC_WEIGHTS differs (milestone 4)
5. run_mpc             main 4 x 4 results, T3, F2, F3 (milestone 4)
6. run_sensitivity     RQ3 table T4, F4 (milestone 5)
7. run_edge_benchmark  RQ4 table T5, F5, single thread, one run at a time (milestone 6)
8. dss_screenshot      F6, the decision-support view in a headless browser (milestone 7)
9. report_pack         T1, F1, environment.txt, RESULTS.md (milestone 8)

The edge benchmark measures time: leave the computer otherwise idle while it runs.
"""

import argparse
import subprocess
import sys
import time

from src import config

# (module, rough minutes on the development laptop, what it makes)
STEPS = [
    ("build_inputs", 1, "data/processed/ inputs, results/inputs_summary.csv"),
    ("run_baselines", 1, "results/annual_baselines.csv"),
    ("run_forecasts", 5, "forecasters, T2, T2b"),
    ("tune_mpc", 70, "results/mpc/tuning_2024.csv, check of config.MPC_WEIGHTS"),
    ("run_mpc", 3, "T3, F2, F3"),
    ("run_sensitivity", 35, "T4, F4"),
    ("run_edge_benchmark", 17, "T5, F5"),
    ("dss_screenshot", 1, "F6"),
    ("report_pack", 1, "T1, F1, environment.txt, RESULTS.md"),
]
STEP_NAMES = [name for name, _, _ in STEPS]


def select_steps(start=None, only=None, skip=()):
    """The step names to run, in pipeline order."""
    names = list(STEP_NAMES)
    if start is not None:
        names = names[names.index(start) :]
    if only:
        names = [n for n in names if n in only]
    return [n for n in names if n not in skip]


def run_step(name):
    """Run `python -m src.<name>` from the project root; return the seconds it took."""
    began = time.perf_counter()
    subprocess.run([sys.executable, "-m", f"src.{name}"], cwd=config.ROOT, check=True)
    return time.perf_counter() - began


def main():
    parser = argparse.ArgumentParser(description="Run the whole study (milestone 8).")
    parser.add_argument("--list", action="store_true", help="show the steps and stop")
    parser.add_argument("--from", dest="start", choices=STEP_NAMES, help="first step")
    parser.add_argument("--only", nargs="+", choices=STEP_NAMES, help="run just these")
    parser.add_argument("--skip", nargs="+", default=[], choices=STEP_NAMES)
    args = parser.parse_args()
    if args.list:
        for i, (name, minutes, makes) in enumerate(STEPS, 1):
            print(f"{i}. {name:<20} ~{minutes:>3} min  {makes}")
        return
    todo = select_steps(args.start, args.only, args.skip)
    if not todo:
        sys.exit("No step selected: check --from, --only and --skip (see --list).")
    print(f"Project root: {config.ROOT}\nSteps: {', '.join(todo)}", flush=True)
    print("Tip: on a Mac, start with 'caffeinate -i' so the laptop does not sleep (sleep"
          " can stop a solve at its time limit).", flush=True)  # fmt: skip
    for name in todo:
        print(f"\n=== {name} ===", flush=True)
        try:
            seconds = run_step(name)
        except subprocess.CalledProcessError as error:
            again = f"python -m src.run_all --from {name}"
            sys.exit(f"\nStep {name} failed (exit code {error.returncode}); see the messages"
                     f" above. Fix it, then rerun with: {again}")  # fmt: skip
        print(f"=== {name} done in {seconds / 60:.1f} min ===", flush=True)
    print("\nAll steps finished.")


if __name__ == "__main__":
    main()
