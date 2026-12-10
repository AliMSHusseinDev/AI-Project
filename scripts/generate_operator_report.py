"""Draw the operator tables and browser convergence figures from recorded runs."""

import argparse
import json
from pathlib import Path
from statistics import mean
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect
from reportlab.lib.colors import black, white
from reportlab.platypus import PageBreak

from literature import PAPERS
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
        for generation in range(0, end + 1, 10):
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
        y = 161 - index * 25
        label(drawing, 36, y + 2, f"Case {index}", 9)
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
    cases = ("scale20", "clear40", "dense40")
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
    plot_run = browser_runs[3]["results"]
    references = [
        p(f'{index}. {escape(authors)} ({year}). <i>{escape(title)}</i>. Journal of Open Source Software. '
          f'<link href="https://doi.org/10.21105/joss.{identifier}"><u>doi:10.21105/joss.{identifier}</u></link>', "small")
        for index, (identifier, title, authors, year, *_) in enumerate(PAPERS, 1)
    ]
    save(out, "Comparison and discussion", [
        h("GA and MA across generations"),
        p("Browser case 4 uses a 40 by 40 grid with eight obstacles. Both runs use algorithm seed 7, population 18, a 40-generation cap and a 600-score cap per method. The vertical axis shows best fitness cost. Both curves stay feasible, so their cost equals active sensor count."),
        generation_charts(plot_run),
        p("The panels share their axes. MA ends early at its score cap. Its last checkpoint can reflect a partial generation, and no line is extrapolated past that checkpoint. GA ends at the generation cap. Compare search effort using the distinct-score totals in the preceding table.", "small"),
        h("Runtime across the five browser cases"),
        time_chart(browser_runs),
        p("Elapsed time includes terrain setup, scoring and the final audit. Case 5 was the largest and slowest for both methods. These single browser timings describe the recorded machine and run.", "small"),
        PageBreak(),
        h("Controlled operator comparisons"),
        p(f"{len(records)} independently audited runs on {data['platform']} with Python {data['python']}. Each variant uses the same three terrains and eight seeds (100 to 107) as its corresponding baseline. All runs reached the 160-distinct-score cap within 150 generations and produced feasible deployments. One setting changes at a time."),
        p("Baseline: three-way tournament, geographic crossover (85%), mixed add/remove/move mutation (80%), population 12, and two elite survivors. MA also applies local search to 45% of children. Uniform crossover keeps shared sites and samples each differing site with probability one half. With zero elites, offspring replace every parent while the engine records the best result seen.", "small"),
        p("Baseline rows give mean feasible sensor counts. Other rows show the mean paired change in that count, with negative values indicating fewer sensors. Better, tie and worse count pairs across all 24 terrain/seed combinations. Times include precomputation and audit.", "small"),
        h("Genetic algorithm"),
        comparison_table(records, "GA"),
        h("Memetic algorithm"),
        comparison_table(records, "MA"),
        PageBreak(),
        h("What the operator comparisons show"),
        p("<b>Parent selection and crossover.</b> Uniform parent selection generally left more sensors than tournament selection, especially on the larger GA cases. Uniform crossover had mixed results by terrain. Geographic splits preserve spatial groups that can supply coverage or act as relay chains. The experiment measured counts and timings, so this explanation is a hypothesis about the mechanism."),
        p("<b>Mutation and population.</b> Move-only mutation usually increased counts. Combined mutation can directly remove redundancy or add a useful relay. With a fixed score budget, population 6 generally improved counts relative to 12, while population 24 generally increased counts. A smaller population can complete more generations on the same budget. The experiment did not isolate diversity from generation count."),
        p("<b>Survivors and local search.</b> Replacing every parent generally worsened counts, especially in GA. The best seen layout was retained for output in every variant, so the comparison concerns which parents can produce offspring. Disabling MA local search gave fewer sensors in 17 of 24 paired runs. Applying it to every child was worse in 12 of 24. An intensive local search can spend many distinct scores on nearby candidates before the population explores further."),
        h("Conclusion and future work"),
        p("Both methods produced deployments with full discrete coverage and base connectivity in the five browser cases. MA used fewer sensors on the two 20-cell grids, and GA used fewer in the three larger cases. The independent validator checks each solution, while the synthetic terrain assumes opaque rectangles and fixed ranges. The larger terrain raises visibility and routing costs, and the observed counts do not certify the global optimum. Future work should test larger budgets and more seeds, tune local-search intensity, and compare static links with measured radio propagation."),
        h("References"),
        p("Literature.pdf contains the six full reviews and links to the original articles. The related-tools section earlier in this report cites Cooja and ns-3.", "small"),
        *references,
    ], "Results and discussion", page_offset=page_offset)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--page-offset", type=int, default=0)
    args = parser.parse_args()
    report(args.out, args.page_offset)
