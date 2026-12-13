"""Build a short assessment appendix from saved Chromium and test evidence."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from report_layout import ROOT, heading as h, paragraph as p, save, table


def report(out, page_offset):
    evidence = ROOT / "Assessment/evidence"
    runs = json.loads((evidence / "assessment_runs.json").read_text())
    suite = ET.parse(evidence / "tests.xml").find(".//testsuite")
    browser = json.loads((evidence / "browser.json").read_text())
    settings = runs[0]["results"][0]["settings"]
    maps = [["Scenario", "Grid side", "Obstacles", "Base X, Y", "Targets"]]
    results = [["Scenario", "Method", "Sensors", "Coverage %", "Connected %",
                "Scores", "Full rounds", "Local scores", "Passed"]]
    for entry in runs:
        env = entry["environment"]
        maps.append([entry["case"], env["size"], len(env["obstacles"]),
                     ", ".join(map(str, env["base"])), entry["results"][0]["monitoring_count"]])
        for result, audit in zip(entry["results"], entry["validation"], strict=True):
            results.append([entry["case"], result["algorithm"], result["count"],
                            result["coverage"], result["connectivity"], result["evaluations"],
                            result["generations"], result["local"]["evaluations"],
                            "Yes" if audit["passed"] else "No"])

    save(out, "Browser assessment", [
        h("Load the saved map"),
        p("Click Load on the Environment page. Pick the scenario JSON. Click Run comparison, "
          "then Validate Solution. Reload the file to restore the map and settings."),
        table(maps, [118, 87, 90, 95, 100]),
        p(f"Comparison uses seed {settings['seed']}, population {settings['population']}, "
          f"up to {settings['budget']} new scores and {settings['generations']} full rounds."),
        h("Measured baseline results"),
        table(results, [66, 47, 47, 61, 65, 43, 59, 57, 45]),
        p("Chromium also ran each method on its own. The measured solutions matched Comparison. "
          "One changed setting per map also matched the script."),
        h("Regression tests"),
        p(f"Python tests: {suite.attrib['tests']}. Failures: {suite.attrib['failures']}. "
          f"Errors: {suite.attrib['errors']}. Skips: {suite.attrib['skipped']}."),
        *[p(line, "small") for line in browser],
    ], "Browser assessment", page_offset=page_offset)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "Assessment/dist/Assessment.pdf")
    parser.add_argument("--page-offset", type=int, default=0)
    args = parser.parse_args()
    report(args.out, args.page_offset)
