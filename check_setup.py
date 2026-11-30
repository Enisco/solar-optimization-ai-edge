"""Quick check that everything needed for the seminar simulation is installed.

Run from the project folder (with the virtual environment active):
    python check_setup.py
"""

import importlib
import platform
import sys

print(f"Python {platform.python_version()} at {sys.executable}\n")

packages = [
    "numpy",
    "pandas",
    "matplotlib",
    "sklearn",
    "pvlib",
    "pyomo",
    "highspy",
    "requests",
    "openpyxl",
    "psutil",
]
missing = []
for name in packages:
    try:
        mod = importlib.import_module(name)
        print(f"  OK       {name:<11} {getattr(mod, '__version__', '')}")
    except ImportError:
        print(f"  MISSING  {name}")
        missing.append(name)

if missing:
    sys.exit("\nInstall the missing packages with:  pip install -r requirements.txt")

# Solve a tiny battery-charging problem with Pyomo + HiGHS to confirm the solver works.
import pyomo.environ as pyo  # noqa: E402  (imported only after the package check)

m = pyo.ConcreteModel()
m.charge = pyo.Var(bounds=(0, 5))  # kWh drawn from the grid to charge the battery
m.gen_on = pyo.Var(within=pyo.Binary)  # whether the generator runs
m.need = pyo.Constraint(expr=m.charge + 3 * m.gen_on >= 4)  # energy needed tonight
m.cost = pyo.Objective(expr=209.5 * m.charge + 1500 * m.gen_on)  # naira

result = pyo.SolverFactory("appsi_highs").solve(m)
ok = result.solver.termination_condition == pyo.TerminationCondition.optimal
print(
    f"\nHiGHS solver: {'OK' if ok else 'PROBLEM'} "
    f"(charge {pyo.value(m.charge):.1f} kWh from grid, "
    f"generator on = {round(pyo.value(m.gen_on))})"
)
print(
    "\nSetup complete."
    if ok
    else "\nSolver did not return an optimal answer; send me the output above."
)
