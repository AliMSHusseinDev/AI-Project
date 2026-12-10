"""Compare one operator or parameter at a time on matched terrain/seed pairs."""

import argparse
import json
import platform
from pathlib import Path

from backend.app.benchmarks import scenario
from backend.app.evolution import Settings, optimize


CASES = ("scale20", "clear40", "dense40")
SEEDS = range(100, 108)
SETTINGS = Settings(population=12, generations=150, budget=160)
VARIANTS = (
    ("Parent selection", "Roulette wheel", {"parent_selection": "roulette"}),
    ("Parent selection", "Rank", {"parent_selection": "rank"}),
    ("Crossover", "Single point", {"crossover": "single_point"}),
    ("Crossover", "Two point", {"crossover": "two_point"}),
    ("Crossover", "Uniform crossover", {"crossover": "uniform"}),
    ("Mutation", "Add only", {"mutation": "add"}),
    ("Mutation", "Remove only", {"mutation": "remove"}),
    ("Mutation", "Move only", {"mutation": "move"}),
    ("Population", "Population 6", {"population": 6}),
    ("Population", "Population 24", {"population": 24}),
    ("Survivor selection", "Fitness-based", {"survivor_selection": "fitness"}),
    ("Survivor selection", "Age-based", {"survivor_selection": "age"}),
    ("Elitism", "Elitism off", {"elitism": False}),
    ("Elitism", "One elite", {"elites": 1}),
    ("Elitism", "Four elites", {"elites": 4}),
)
MA_VARIANTS = (
    ("Local search", "Local fraction 0", {"local_fraction": 0}),
    ("Local search", "Local fraction 1", {"local_fraction": 1}),
    ("Local search", "Local budget 0.10", {"local_budget_fraction": 0.10}),
    ("Local search", "Local budget 0.60", {"local_budget_fraction": 0.60}),
)
RECORDED_FIELDS = (
    "algorithm", "seed", "settings", "environment_id", "count", "positions",
    "coverage", "connectivity", "seconds", "cost", "evaluations",
    "generations", "termination", "local", "history", "feasible", "audit",
    "holes", "unreachable", "initial_population_id", "initial_evaluations",
    "evaluation_history",
)


def configurations(algorithm, settings):
    yield "Baseline", "Baseline", settings
    variants = VARIANTS + MA_VARIANTS if algorithm == "MA" else VARIANTS
    for category, name, patch in variants:
        yield category, name, Settings.model_validate(settings.model_dump() | patch)


def compare():
    rows = []
    for name in CASES:
        environment = scenario(name)
        for seed in SEEDS:
            settings = SETTINGS.model_copy(update={"seed": seed})
            for algorithm in ("GA", "MA"):
                for category, variant, config in configurations(algorithm, settings):
                    result = optimize(environment, config, algorithm)
                    row = dict(case=name, category=category, variant=variant)
                    for field in RECORDED_FIELDS:
                        row[field] = result[field]
                    rows.append(row)
    return {"platform": platform.system(), "python": platform.python_version(), "records": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = compare()
    args.out.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    passed = sum(r["audit"]["passed"] for r in data["records"])
    print(f"Executed {len(data['records'])} runs. Independent audit passed in {passed}.")
