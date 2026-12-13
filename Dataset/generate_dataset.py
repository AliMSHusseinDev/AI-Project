from pathlib import Path
from backend.app.benchmarks import CASES, scenario
from backend.app.scenarios import SCENARIO_NAMES, with_baseline

if __name__ == "__main__":
    folder = Path(__file__).parent / "scenarios"
    folder.mkdir(exist_ok=True)
    for name in CASES:
        data = scenario(name)
        if name in SCENARIO_NAMES:
            data = with_baseline(data)
        (folder / f"{name}.json").write_text(
            data.model_dump_json(indent=2) + "\n", encoding="utf8"
        )
