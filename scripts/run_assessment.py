"""Load, run and validate each saved assessment scenario in Chromium."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.app.scenarios import SCENARIO_FOLDER, SCENARIO_NAMES, read_scenario

NUMBERS = {
    "Algorithm seed": "seed",
    "Evaluation budget": "budget",
    "Population": "population",
    "Generations": "generations",
    "Local fraction": "local_fraction",
    "Local Search Budget Fraction": "local_budget_fraction",
    "Elite Count": "elites",
}
OPERATORS = {
    "Parent Selection": ("Tournament Selection", "Rank Selection"),
    "Crossover": ("Geographic Crossover", "Uniform Crossover"),
    "Mutation": ("Add / Remove / Move", "Move Sensor"),
    "Survivor Selection": ("Generational Replacement", "Age-based Selection"),
}
VARIANT_CHECKS = {
    "scale20": ("Remove only", "mutation", "remove"),
    "scale40": ("Population 6", "population", 6),
    "dense40": ("Local budget 0.60", "local_budget_fraction", 0.60),
}


def same_result(first, second):
    """Compare deterministic fields. Runtime is measured on each execution."""
    return {k: v for k, v in first.items() if k != "seconds"} == {
        k: v for k, v in second.items() if k != "seconds"
    }


def exercise(page, url):
    page.goto(url)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def field(name):
        return page.get_by_label(name, exact=True)

    def edit(label, value):
        control = field(label)
        control.fill(str(value))
        control.press("Enter")
        expect(control).to_have_value(str(value))

    def load(name, scenario):
        with page.expect_response(lambda r: r.url.endswith("/api/scenario")) as reply:
            with page.expect_file_chooser() as chooser:
                button("Load").click()
            chooser.value.set_files(SCENARIO_FOLDER / f"{name}.json")
        assert reply.value.ok
        assert reply.value.json() == scenario
        expect(page.locator(".notice")).to_contain_text("Environment loaded.")
        expect(button("Comparison")).to_have_class("active")
        operators = page.locator("details.genetic-operators")
        if operators.get_attribute("open") is None:
            operators.locator("summary").click()
        settings = scenario["optimization"]["settings"]
        for label, key in NUMBERS.items():
            expect(field(label)).to_have_value(str(settings[key]))
        for label, (baseline, _) in OPERATORS.items():
            expect(field(label)).to_have_value(baseline)
        expect(field("Enable Elitism")).to_be_checked()
        env = scenario["environment"]
        for label, value in (
            ("Grid size value", env["size"]),
            ("Base station X", env["base"][0]),
            ("Base station Y", env["base"][1]),
            ("Environment seed", env["seed"]),
            ("Site spacing", env["spacing"]),
            ("Sensing radius", env["sensing"]),
            ("Communication radius", env["communication"]),
        ):
            expect(field(label)).to_have_value(f"{value:g}")
        expect(button("Automatic monitoring points")).to_have_class("active")

    def run(method, scenario):
        label = "Run comparison" if method == "Comparison" else f"Run {method}"
        with page.expect_response(
            lambda r: r.url.endswith("/api/jobs") and r.request.method == "POST"
        ) as job:
            button(label).click()
        assert job.value.ok
        request = job.value.request.post_data_json
        assert request["environment"] == scenario["environment"]
        assert request["settings"] == scenario["optimization"]["settings"]
        assert request["mode"] == method
        job_url = job.value.url + "/" + job.value.json()["id"]
        expect(button("Validate Solution")).to_be_enabled(timeout=120000)
        with page.expect_response(lambda r: r.url == job_url + "/validate") as audit:
            button("Validate Solution").click()
        response = page.request.get(job_url).json()
        assert response["state"] == "complete"
        results = response["result"]
        audits = audit.value.json()
        assert audits == [result["audit"] for result in results]
        assert all(a["passed"] for a in audits)
        return results, audits

    expect(button("Generate obstacles")).to_be_enabled()
    records = []
    for name in SCENARIO_NAMES:
        scenario = read_scenario(name).model_dump(mode="json")
        load(name, scenario)

        # Change the fields and mode, then reload the same map to check the reset.
        for label, value in zip(NUMBERS, (101, 190, 16, 100, 0.8, 0.2, 3), strict=True):
            edit(label, value)
        for label, (_, different_value) in OPERATORS.items():
            field(label).click()
            page.get_by_role("option", name=different_value, exact=True).click()
        field("Enable Elitism").uncheck()
        edit("Sensing radius", 6)
        button("Manual monitoring points").click()
        button("GA").click()
        load(name, scenario)

        results, audits = run("Comparison", scenario)
        assert len({r["initial_population_id"] for r in results}) == 1
        assert results[1]["local"]["budget"] == 48
        button("Results").click()
        for label in (
            "Convergence by evaluation",
            "GA performance by generation",
            "MA performance by generation",
        ):
            expect(page.get_by_role("heading", name=label, exact=True)).to_be_visible()
        for label, key in (
            ("Active sensors", "count"),
            ("Unique fitness evaluations", "evaluations"),
            ("Generations completed", "generations"),
            ("Termination reason", "termination"),
        ):
            cells = page.get_by_role("row").filter(
                has=page.get_by_role("cell", name=label, exact=True)
            ).locator("td")
            for index, result in enumerate(results, 1):
                expect(cells.nth(index)).to_have_text(str(result[key]))
        button("Environment").click()

        individual = []
        for result in results:
            method = result["algorithm"]
            button(method).click()
            solo, _ = run(method, scenario)
            assert len(solo) == 1 and same_result(result, solo[0]), (name, method)
            individual.append(solo[0])

        load(name, scenario)
        variant, setting, value = VARIANT_CHECKS[name]
        edit("Algorithm seed", 103)
        if setting == "mutation":
            field("Mutation").click()
            page.get_by_role("option", name="Remove Sensor", exact=True).click()
        else:
            number_label = next(label for label, key in NUMBERS.items() if key == setting)
            edit(number_label, value)
        changed_settings = scenario["optimization"]["settings"] | {"seed": 103, setting: value}
        changed_scenario = scenario | {"optimization": {"settings": changed_settings}}
        method = "MA" if setting == "local_budget_fraction" else "Comparison"
        button(method).click()
        changed, _ = run(method, changed_scenario)
        records.append(
            dict(case=name, environment=scenario["environment"], results=results,
                 validation=audits, individual=individual,
                 variant_check={"name": variant, "results": changed})
        )
        print(name, [(r["algorithm"], r["count"], r["evaluations"]) for r in results], flush=True)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    parser.add_argument("--url", default="http://127.0.0.1:5173")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        data = exercise(browser.new_page(viewport={"width": 1440, "height": 1000}), args.url)
        browser.close()
    args.out.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
