"""Compare one operator or parameter at a time on matched terrain/seed pairs."""

import argparse
import json
import platform
from dataclasses import replace
from pathlib import Path

from backend.app.benchmarks import scenario
from backend.app.evolution import SearchOperators, Settings, optimize


CASES = ("scale20", "clear40", "dense40")
SEEDS = range(100, 108)
SETTINGS = Settings(population=12, generations=150, budget=160)
OPERATORS = SearchOperators()


def uniform_crossover(first, second, _terrain, rng):
    shared = first & second
    return shared | {site for site in sorted(first ^ second) if rng.random() < 0.5}


def configurations(algorithm, settings):
    yield "Baseline", settings, OPERATORS
    yield "Uniform parent selection", settings, replace(OPERATORS, tournament_size=1)
    yield "Uniform crossover", settings, replace(OPERATORS, crossover=uniform_crossover)
    yield "Move-only mutation", settings, replace(OPERATORS, mutation_operations=("move",))
    yield "Population 6", settings.model_copy(update={"population": 6}), OPERATORS
    yield "Population 24", settings.model_copy(update={"population": 24}), OPERATORS
    yield "No elite survivors", settings, replace(OPERATORS, elites=0)
    if algorithm == "MA":
        yield "Local search off", settings.model_copy(update={"local_fraction": 0}), OPERATORS
        yield "Local search every child", settings.model_copy(update={"local_fraction": 1}), OPERATORS


def compare():
    rows = []
    for name in CASES:
        environment = scenario(name)
        for seed in SEEDS:
            settings = SETTINGS.model_copy(update={"seed": seed})
            for algorithm in ("GA", "MA"):
                for variant, config, operators in configurations(algorithm, settings):
                    result = optimize(environment, config, algorithm, operators=operators)
                    if not result["audit"]["passed"] or not result["feasible"]:
                        raise RuntimeError(f"Invalid result: {name}, {seed}, {algorithm}, {variant}")
                    rows.append(dict(case=name, variant=variant, **{
                        key: result[key] for key in (
                            "algorithm", "seed", "settings", "environment_id", "count", "positions",
                            "coverage", "connectivity", "seconds", "cost", "evaluations",
                            "generations", "termination", "local", "history",
                        )
                    }))
    return {"platform": platform.system(), "python": platform.python_version(), "records": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = compare()
    args.out.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Audited {len(data['records'])} feasible runs.")
