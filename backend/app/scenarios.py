"""Saved assessment maps and their starting search settings."""

from pathlib import Path
from typing import Literal

from .environment import Environment, Model
from .evolution import Settings


SCENARIO_NAMES = ("scale20", "scale40", "dense40")
SCENARIO_FOLDER = Path(__file__).resolve().parents[2] / "Dataset" / "scenarios"
BASELINE_SETTINGS = Settings(seed=100, population=12, generations=150, budget=160)


class ScenarioOptimization(Model):
    mode: Literal["Comparison"]
    settings: Settings


class Scenario(Model):
    environment: Environment
    optimization: ScenarioOptimization


def read_scenario(name):
    return Scenario.model_validate_json(
        (SCENARIO_FOLDER / f"{name}.json").read_text(encoding="utf-8")
    )


def with_baseline(environment):
    return Scenario(
        environment=environment,
        optimization=ScenarioOptimization(mode="Comparison", settings=BASELINE_SETTINGS),
    )
