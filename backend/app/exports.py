import csv
import io
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
from reportlab.lib.styles import getSampleStyleSheet

OUTPUT = Path(__file__).resolve().parents[2] / "outputs"
FILES = {
    "csv": ("Comparison_Results.csv", "text/csv"),
    "pdf": ("Comparison_Report.pdf", "application/pdf"),
    "png": ("Comparison_Table.png", "image/png"),
}

OPERATOR_NAMES = {
    "parent_selection": {"tournament": "Tournament Selection", "roulette": "Roulette Wheel Selection", "rank": "Rank Selection"},
    "crossover": {"geographic": "Geographic Crossover", "single_point": "Single-point Crossover",
                  "two_point": "Two-point Crossover", "uniform": "Uniform Crossover"},
    "mutation": {"mixed": "Add / Remove / Move", "add": "Add Sensor", "remove": "Remove Sensor", "move": "Move Sensor"},
    "survivor_selection": {"generational": "Generational Replacement", "fitness": "Fitness-based Selection", "age": "Age-based Selection"},
}


def comparison_rows(results):
    def column(r):
        settings = r["settings"]
        memetic = r["algorithm"] == "MA"
        return [
            "Feasible" if r["feasible"] else "Infeasible",
            r["count"],
            round(r["coverage"], 3),
            r["monitoring_mode"].title(),
            f"{r['monitoring_count'] - len(r['holes'])} / {r['monitoring_count']}",
            round(r["connectivity"], 3),
            len(r["unreachable"]),
            round(r["seconds"], 4),
            r["evaluations"],
            r["settings"]["budget"],
            r["initial_evaluations"],
            r["generations"],
            r["termination"],
            r["cost"],
            r["local"]["evaluations"] if memetic else "—",
            round(100 * r["local"]["share"], 2) if memetic else "—",
            r["local"]["improvements"] if memetic else "—",
            r["environment_id"],
            settings["seed"],
            settings["population"],
            settings["generations"],
            *(names[settings[key]] for key, names in OPERATOR_NAMES.items()),
            "Enabled" if settings["elitism"] else "Disabled",
            settings["elites"] if settings["elitism"] else 0,
            settings["local_fraction"] if memetic else "—",
            settings["local_budget_fraction"] if memetic else "—",
            r["local"]["budget"] if memetic else "—",
        ]

    metrics = [
        "Solution status",
        "Active sensors",
        "Monitoring coverage (%)",
        "Monitoring mode",
        "Covered / required points",
        "Connectivity (%)",
        "Disconnected sensors",
        "Execution time (s)",
        "Unique fitness evaluations",
        "Evaluation budget",
        "Initialization evaluations",
        "Generations completed",
        "Termination reason",
        "Best cost",
        "MA local evaluations",
        "MA local share (%)",
        "MA local improvements",
        "Environment",
        "Algorithm seed",
        "Population",
        "Generation limit",
        "Parent selection",
        "Crossover",
        "Mutation",
        "Survivor selection",
        "Elitism",
        "Elite count",
        "Local fraction",
        "Local search budget fraction",
        "Local search evaluation cap",
    ]
    return [
        ["Metric", "GA", "MA"],
        *map(list, zip(metrics, column(results[0]), column(results[1]))),
    ]


def font(size):
    for filename in ("DejaVuSans.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(filename, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def export(results, format, directory=None):
    rows = comparison_rows(results)
    buffer = io.BytesIO()
    if format == "csv":
        table = io.StringIO(newline="")
        csv.writer(table).writerows(rows)
        buffer.write(table.getvalue().encode("utf-8"))
    elif format == "pdf":
        styles = getSampleStyleSheet()
        table = Table(rows, colWidths=[190, 156, 156], rowHeights=18, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#254d83")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    (
                        "ROWBACKGROUNDS",
                        (0, 1),
                        (-1, -1),
                        [colors.white, colors.HexColor("#eff6f5")],
                    ),
                ]
            )
        )
        SimpleDocTemplate(
            buffer, title="Deployment comparison", topMargin=42, bottomMargin=42,
            leftMargin=48, rightMargin=48,
        ).build(
            [
                Paragraph("GA and MA deployment comparison", styles["Title"]),
                Spacer(1, 12),
                table,
            ]
        )
    else:
        image = Image.new("RGB", (1320, 60 * len(rows)), "white")
        draw = ImageDraw.Draw(image)
        for index, row in enumerate(rows):
            top = index * 60
            color = (
                "#254d83" if index == 0 else ("#edf5f2" if index % 2 == 0 else "white")
            )
            draw.rectangle((0, top, 1320, top + 59), fill=color)
            for left, value in zip((25, 460, 900), row):
                draw.text(
                    (left, top + 14),
                    str(value),
                    font=font(26),
                    fill="white" if index == 0 else "#193c37",
                )
        image.save(buffer, "PNG")
    directory = directory or OUTPUT
    directory.mkdir(exist_ok=True, parents=True)
    filename, media = FILES[format]
    data = buffer.getvalue()
    with NamedTemporaryFile(dir=directory, delete=False) as temp:
        temp.write(data)
    os.replace(temp.name, directory / filename)
    return data, filename, media
