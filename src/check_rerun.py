"""Milestone 8: compare the outputs of a fresh rerun with the outputs of this project.

Run: python -m src.check_rerun <other project root>
     e.g. after `git clone` into a temporary folder and `python -m src.run_all` there.

Every output file under data/processed/ and results/ that exists in either project is
compared:
- CSV files cell by cell, as written (text). Columns that hold measured times or memory
  (TIMING_COLUMN) may differ between runs and are reported separately;
- JSON files key by key, with the same rule for timing keys;
- everything else (PNG figures, joblib models, text) byte by byte.

Writes results/report_pack/rerun_check.csv (one row per file) and prints a summary.
Status per file: identical; same apart from timing (only timing columns differ);
same apart from folder path; differs; missing here; missing in rerun.
"""

import argparse
import json
import re
from pathlib import Path

import pandas as pd

from src import config

OUTPUT = config.REPORT_DIR / "rerun_check.csv"
COMPARED_DIRS = ["data/processed", "results"]
# Folders not compared: per-hour timing logs only hold measured times.
SKIPPED = ["results/edge/timing"]
# Column / key names that hold measured wall-clock times or memory (not results).
TIMING_COLUMN = re.compile(r"(_ms(_|$)|^setup_ms$|_s$|^fit_seconds$|rss|_mb$)")
# The rerun check itself is not compared.
NOT_COMPARED = {"results/report_pack/rerun_check.csv"}
# Keys that hold the project's folder path, which differs between two copies.
PATH_KEYS = {"command"}  # results/edge/docker_status.json: the docker -v mount


def output_files(root):
    """Relative paths of every output file of a project root."""
    files = set()
    for folder in COMPARED_DIRS:
        for path in (root / folder).rglob("*"):
            rel = path.relative_to(root).as_posix()
            if (
                path.is_file()
                and not path.name.startswith(".")
                and not any(rel.startswith(s) for s in SKIPPED)
            ):
                files.add(rel)
    return files - NOT_COMPARED


def compare_columns(a, b):
    """(differing non-timing columns, differing timing columns) of two text tables."""
    if list(a.columns) != list(b.columns) or a.shape != b.shape:
        return ["<shape or columns>"], []
    changed = [c for c in a.columns if not a[c].equals(b[c])]
    timing = [c for c in changed if TIMING_COLUMN.search(c)]
    return [c for c in changed if c not in timing], timing


def compare_csv(path_a, path_b):
    read = {"dtype": str, "keep_default_na": False}
    return compare_columns(pd.read_csv(path_a, **read), pd.read_csv(path_b, **read))


def flatten(obj, prefix=""):
    """Nested JSON as {"a.b": value}."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}{k}."))
        return out
    return {prefix.rstrip("."): obj}


def compare_json(path_a, path_b):
    a, b = flatten(json.loads(path_a.read_text())), flatten(json.loads(path_b.read_text()))
    changed = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    timing = [k for k in changed if TIMING_COLUMN.search(k.split(".")[-1])]
    return [k for k in changed if k not in timing], timing


def same_apart_from_root(path_a, path_b, root_a, root_b):
    """Do the PATH_KEYS values of two JSON files match once each copy's own project
    folder is replaced by the same placeholder? (A changed --cpus would still differ.)"""
    a, b = flatten(json.loads(path_a.read_text())), flatten(json.loads(path_b.read_text()))
    for key in PATH_KEYS:
        va = str(a.get(key, "")).replace(str(root_a.resolve()), "<root>")
        vb = str(b.get(key, "")).replace(str(root_b.resolve()), "<root>")
        if va != vb:
            return False
    return True


def compare_file(rel, here, other):
    """One row of the check table for the file `rel`."""
    a, b = here / rel, other / rel
    if not a.exists() or not b.exists():
        status = "missing here" if not a.exists() else "missing in rerun"
        return {"file": rel, "status": status, "differing": "", "timing_differing": ""}
    if a.suffix == ".csv":
        differing, timing = compare_csv(a, b)
    elif a.suffix == ".json":
        differing, timing = compare_json(a, b)
    else:
        differing, timing = ([] if a.read_bytes() == b.read_bytes() else ["<bytes>"]), []
    if differing and set(differing) <= PATH_KEYS and same_apart_from_root(a, b, here, other):
        status = "same apart from folder path"
    elif differing:
        status = "differs"
    elif timing:
        status = "same apart from timing"
    else:
        status = "identical"
    return {"file": rel, "status": status, "differing": "; ".join(differing),
            "timing_differing": "; ".join(timing)}  # fmt: skip


def check(here, other):
    files = sorted(output_files(here) | output_files(other))
    return pd.DataFrame([compare_file(rel, here, other) for rel in files])


def main():
    parser = argparse.ArgumentParser(description="Compare a rerun with this project.")
    parser.add_argument("other", type=Path, help="root folder of the rerun (e.g. a clone)")
    args = parser.parse_args()
    table = check(config.ROOT, args.other.resolve())
    table.to_csv(OUTPUT, index=False)
    print(table["status"].value_counts().to_string())
    expected = ["identical", "same apart from timing", "same apart from folder path"]
    problems = table[~table["status"].isin(expected)]
    with pd.option_context("display.width", 200, "display.max_colwidth", 80):
        print(problems.to_string(index=False) if len(problems) else "No other differences.")
    print(f"Written: {OUTPUT}")


if __name__ == "__main__":
    main()
