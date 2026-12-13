"""Check the delivery, or replay the recorded algorithms without overwriting evidence."""

import argparse
import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from backend.app.evolution import Settings, optimize
from backend.app.scenarios import BASELINE_SETTINGS, SCENARIO_NAMES, read_scenario
from backend.app.validation import validate
from scripts.compare_operators import RECORDED_FIELDS, SEEDS, configurations, csv_row

ROOT = Path(__file__).resolve().parents[1]


def check_accounting(record):
    total = record["evaluations"]
    local = record["local"]["evaluations"]
    history = record["history"]
    costs = record["evaluation_history"]
    assert 0 < record["initial_evaluations"] == history[0]["evaluations"] <= total
    assert total == len(costs) == history[-1]["evaluations"] <= record["settings"]["budget"]
    assert costs[-1] == history[-1]["cost"] == record["cost"]
    assert all(a >= b for a, b in zip(costs, costs[1:]))
    assert all(costs[h["evaluations"] - 1] == h["cost"] for h in history)
    assert record["generations"] == history[-1]["generation"] - int(history[-1]["partial"])
    config = Settings.model_validate(record["settings"])
    expected_cap = config.local_evaluation_limit if record["algorithm"] == "MA" else 0
    assert local <= record["local"]["budget"] == expected_cap
    assert record["local"]["share"] == local / total
    if record["termination"] == "Evaluation budget":
        assert total == config.budget
    elif record["termination"] == "Generation limit":
        assert record["generations"] == config.generations and total < config.budget
    else:
        assert record["termination"] == "Infeasible terrain" and not record["possible"]


def check_pairs(records, key):
    seen = {}
    for record in records:
        shared = (record["environment_id"], record["settings"], record["initial_population_id"],
                  record["initial_evaluations"], record["history"][0])
        assert seen.setdefault(key(record), shared) == shared


def check_operator_trials(records, replay):
    index = {(r["case"], r["seed"], r["algorithm"], r["variant"]): r for r in records}
    expected = 0
    check_pairs(records, lambda r: (r["case"], r["seed"], r["variant"]))
    for name in SCENARIO_NAMES:
        scenario = read_scenario(name)
        env = scenario.environment
        assert scenario.optimization.settings == BASELINE_SETTINGS
        for seed in SEEDS:
            settings = scenario.optimization.settings.model_copy(update={"seed": seed})
            for method in ("GA", "MA"):
                for category, variant, config in configurations(method, settings):
                    record = index[name, seed, method, variant]
                    assert record["category"] == category
                    assert record["environment_id"] == env.identifier()
                    assert record["settings"] == config.model_dump()
                    assert record["monitoring_count"] == len(env.monitoring_points())
                    check_accounting(record)
                    assert validate(env, record) == record["audit"]
                    assert record["audit"]["passed"] and record["feasible"]
                    if replay:
                        result = json.loads(json.dumps(optimize(env, config, method)))
                        for field in RECORDED_FIELDS:
                            if field != "seconds":
                                assert result[field] == record[field], (name, seed, method, variant, field)
                    expected += 1
    assert expected == len(index) == len(records)
    return index


def check_gui_runs(entries, index):
    assert {entry["case"] for entry in entries} == set(SCENARIO_NAMES)
    assert len(entries) == len(SCENARIO_NAMES)
    for entry in entries:
        name = entry["case"]
        env = read_scenario(name).environment
        assert entry["environment"] == env.model_dump(mode="json")
        results = entry["results"]
        assert [r["algorithm"] for r in results] == ["GA", "MA"]
        check_pairs(results, lambda r: r["seed"])
        for result, solo, audit in zip(results, entry["individual"], entry["validation"], strict=True):
            assert validate(env, result) == audit == result["audit"]
            check_accounting(result)
            cli = index[name, BASELINE_SETTINGS.seed, result["algorithm"], "Baseline"]
            for field, value in result.items():
                if field != "seconds":
                    assert solo[field] == cli[field] == value, (name, result["algorithm"], field)
        variant = entry["variant_check"]
        for result in variant["results"]:
            cli = index[name, result["seed"], result["algorithm"], variant["name"]]
            for field, value in result.items():
                if field != "seconds":
                    assert cli[field] == value, (name, variant["name"], field)


def check(replay=False):
    evidence = ROOT / "Assessment/evidence"
    records = json.loads((evidence / "operator_trials.json").read_text())["records"]
    index = check_operator_trials(records, replay)
    gui_runs = json.loads((evidence / "assessment_runs.json").read_text())
    check_gui_runs(gui_runs, index)
    with (ROOT / "Experiment_Results.csv").open(encoding="utf-8", newline="") as stream:
        for exported, record in zip(csv.DictReader(stream), records, strict=True):
            assert exported == {key: str(value) for key, value in csv_row(record).items()}
    suite = ET.parse(evidence / "tests.xml").find(".//testsuite")
    assert len(suite.findall("testcase")) == int(suite.attrib["tests"]) > 0
    assert all(int(suite.attrib[k]) == 0 for k in ("failures", "skipped", "errors"))
    assert len(json.loads((evidence / "browser.json").read_text())) >= 5
    for filename in ("Documentation.pdf", "Literature.pdf", "Our Cover Sheet.pdf"):
        assert (ROOT / "Documentation" / filename).read_bytes().startswith(b"%PDF"), filename
    print(f"Verified {len(records)} trials and CSV rows, {len(gui_runs)} GUI scenarios, "
          f"individual runs, {suite.attrib['tests']} test records, browser evidence and three PDFs.")
    if replay:
        print(f"Replayed all {len(records)} trials. Every recorded result matched apart from runtime.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    check(parser.parse_args().replay)
