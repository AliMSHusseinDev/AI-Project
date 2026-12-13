"""Draw the operator tables and browser convergence figures from recorded runs."""

import argparse
import json
from pathlib import Path
from statistics import mean

from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import black, white
from reportlab.platypus import PageBreak

from report_layout import ROOT, WIDTH, heading as h, label, paragraph as p, save, table


def generation_charts(records):
    drawing = Drawing(WIDTH, 183)
    low = min(r["count"] for r in records) - 2
    high = max(r["history"][0]["cost"] for r in records) + 2
    end = max(r["history"][-1]["generation"] for r in records)
    for panel, record in enumerate(records):
        left = 35 + panel * 237
        bottom = 39
        plot_width = 191
        plot_height = 114

        def pos(point):
            return (
                left + plot_width * point["generation"] / end,
                bottom + plot_height * (point["cost"] - low) / (high - low),
            )

        label(drawing, left + plot_width / 2, 168, record["algorithm"], 11)
        for value in (low, (low + high) // 2, high):
            _, y = pos({"cost": value, "generation": 0})
            drawing.add(Line(left, y, left + plot_width, y, strokeColor=black, strokeWidth=0.35))
            label(drawing, left - 15, y - 3, str(value), 8)
        drawing.add(Line(left, bottom, left, bottom + plot_height, strokeColor=black))
        for generation in range(0, end + 1, max(1, end // 4)):
            x, _ = pos({"cost": low, "generation": generation})
            label(drawing, x, bottom - 13, str(generation), 8)
        for first, last in zip(record["history"], record["history"][1:]):
            x1, y1 = pos(first)
            x2, y2 = pos(last)
            drawing.add(Line(x1, y1, x2, y1, strokeColor=black, strokeWidth=1.35))
            drawing.add(Line(x2, y1, x2, y2, strokeColor=black, strokeWidth=1.35))
        label(drawing, left + plot_width / 2, 8, "Generation checkpoint", 8)
    return drawing


def time_chart(runs):
    drawing = Drawing(WIDTH, 181)
    left, plot_width = 82, 375
    limit = max(r["seconds"] for entry in runs for r in entry["results"]) * 1.04
    for index, entry in enumerate(runs, 1):
        y = 161 - index * 36
        label(drawing, 36, y + 2, entry["case"], 9)
        for result, offset, fill in zip(entry["results"], (4, -5), (black, white), strict=True):
            width = result["seconds"] / limit * plot_width
            drawing.add(Rect(left, y + offset, width, 7, fillColor=fill, strokeColor=black))
    label(drawing, left, 18, "0", 8)
    label(drawing, left + plot_width / 2, 18, f"{limit / 2:.2f}", 8)
    label(drawing, left + plot_width, 18, f"{limit:.2f}", 8)
    label(drawing, left + plot_width / 2, 3, "Seconds | GA filled, MA outlined", 9)
    return drawing


def comparison_table(records, algorithm):
    groups = {}
    for result in records:
        if result["algorithm"] == algorithm:
            groups.setdefault(result["variant"], []).append(result)
    baseline = {(r["case"], r["seed"]): r["count"] for r in groups["Baseline"]}
    cases = tuple(dict.fromkeys(r["case"] for r in groups["Baseline"]))
    rows = [["Change vs. baseline", *cases, "Better / tie / worse", "Mean ms"]]
    for name, runs in groups.items():
        if name == "Baseline":
            deltas = [f"{mean(r['count'] for r in runs if r['case'] == c):.2f}" for c in cases]
            outcomes = "Baseline means"
        else:
            paired = [(r["case"], r["count"] - baseline[r["case"], r["seed"]]) for r in runs]
            deltas = [f"{mean(d for case, d in paired if case == c):+.2f}" for c in cases]
            outcomes = f"{sum(d < 0 for _, d in paired)} / {sum(d == 0 for _, d in paired)} / {sum(d > 0 for _, d in paired)}"
        rows.append([name, *deltas, outcomes, f"{1000 * mean(r['seconds'] for r in runs):.1f}"])
    return table(rows, [156, 54, 54, 54, 110, 62])


def report(out, page_offset):
    evidence = ROOT / "Assessment/evidence"
    data = json.loads((evidence / "operator_trials.json").read_text())
    records = data["records"]
    browser_runs = json.loads((evidence / "assessment_runs.json").read_text())
    plot_run = next(entry["results"] for entry in browser_runs if entry["case"] == "dense40")
    passed = sum(r["audit"]["passed"] for r in records)
    save(out, "Comparison and discussion", [
        h("GA and MA across generations"),
        p("The dense40 browser run uses algorithm seed 100. Each method has up to 160 new scores "
          "and 150 full rounds. The vertical axis shows best cost."),
        generation_charts(plot_run),
        p("The last checkpoint can be part of a round. The two methods can use the same number "
          "of new scores and finish different numbers of rounds.", "small"),
        h("Runtime on the three saved maps"),
        time_chart(browser_runs),
        p("Each bar is one browser run at seed 100. Time includes terrain setup, search and audit.", "small"),
        PageBreak(),
        h("Controlled operator comparisons"),
        p(f"{passed}/{len(records)} audits passed on {data['platform']} with Python {data['python']}. "
          "Each setting uses the same three maps and seeds 100–107. One setting changes at a time."),
        p("Map columns show actual means in the baseline row and mean paired changes below. "
          "A negative value means fewer sensors. Time always shows the mean in milliseconds."),
        h("Genetic algorithm"),
        comparison_table(records, "GA"),
        PageBreak(),
        h("Memetic algorithm"),
        comparison_table(records, "MA"),
        p("Full statistics and conclusions are in Documentation.pdf. Experiment_Results.csv gives the individual runs."),
    ], "Results and discussion", page_offset=page_offset)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--page-offset", type=int, default=0)
    args = parser.parse_args()
    report(args.out, args.page_offset)
