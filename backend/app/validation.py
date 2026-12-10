"""Independent audit using separating axes and a depth-first graph walk."""

from math import dist
import numpy as np


def clear_paths(start, targets, obstacles):
    """Return which straight paths avoid every obstacle, including its edges."""
    # A path misses a box if they are separated along X, Y, or across the path.
    clear = np.ones(len(targets), dtype=bool)
    for box in obstacles:
        center = np.array([box.x + (box.w - 1) / 2, box.y + (box.h - 1) / 2])
        half = (targets - start) / 2
        middle = start + half - center
        # First check whether their horizontal and vertical ranges overlap.
        box_overlap = (abs(middle[:, 0]) <= box.w / 2 + abs(half[:, 0])) & (
            abs(middle[:, 1]) <= box.h / 2 + abs(half[:, 1])
        )
        # Then test the direction across the line, to catch diagonal near misses.
        cross = abs(middle[:, 0] * half[:, 1] - middle[:, 1] * half[:, 0])
        clear &= ~(
            box_overlap
            & (cross <= box.w / 2 * abs(half[:, 1]) + box.h / 2 * abs(half[:, 0]))
        )
    return clear


def coverage_mask(environment, sensors, points):
    """Mark each target that at least one sensor can see within range."""
    covered = np.zeros(len(points), dtype=bool)
    for position in sensors:
        near = np.flatnonzero(
            ~covered
            & (np.sum((points - position) ** 2, axis=1) <= environment.sensing**2)
        )
        covered[near[clear_paths(position, points[near], environment.obstacles)]] = True
    return covered


def audit_lattice(environment):
    """Rebuild candidate cells for the audit without using the search masks."""
    blocked = set()
    for obstacle in environment.obstacles:
        for y in range(obstacle.y, obstacle.y + obstacle.h):
            for x in range(obstacle.x, obstacle.x + obstacle.w):
                blocked.add((x, y))

    lattice = []
    coordinates = range(0, environment.size, environment.spacing)
    for y in coordinates:
        for x in coordinates:
            if (x, y) not in blocked:
                lattice.append((x, y))
    return lattice


def find_reachable_radios(environment, positions):
    """Walk the radio graph from the base, testing each link independently."""
    pending = [0]
    reached = {0}
    while pending:
        origin = positions[pending.pop()]
        nearby = []
        for index, target in enumerate(positions):
            if index not in reached and dist(origin, target) <= environment.communication:
                nearby.append(index)
        clear = clear_paths(origin, positions[nearby], environment.obstacles)
        for index, visible in zip(nearby, clear, strict=True):
            if visible:
                pending.append(index)
                reached.add(index)
    return reached


def validate(environment, result):
    """Recompute the layout metrics and compare them with the reported result."""
    try:
        type(environment).model_validate(environment.model_dump())
    except ValueError:
        return dict(
            passed=False,
            checks={"Environment integrity": False},
            coverage=0,
            connectivity=0,
        )

    sensors = [tuple(p) for p in result["positions"]]
    lattice = audit_lattice(environment)
    footprint = environment.base_footprint
    allowed = {point for point in lattice if not footprint.contains(point)}
    valid = len(sensors) == len(set(sensors)) and all(p in allowed for p in sensors)

    targets = lattice
    if environment.monitoring_mode == "manual":
        targets = environment.manual_points
    points = np.asarray(targets).reshape(-1, 2)
    mask = coverage_mask(environment, sensors, points)

    # The base is index 0. It helps carry signals but does not count as a sensor.
    positions = np.array([environment.base, *sensors])
    reached = find_reachable_radios(environment, positions)
    connected = len(reached) - 1
    coverage = 100 * int(mask.sum()) / len(points) if len(points) else 0
    connectivity = 100 * connected / len(sensors) if sensors else 0
    holes = {tuple(p) for p in points[~mask].tolist()}
    unreachable = {sensors[i - 1] for i in range(1, len(positions)) if i not in reached}
    same_mode = result.get("monitoring_mode", environment.monitoring_mode) == environment.monitoring_mode
    same_target_count = result.get("monitoring_count", len(points)) == len(points)
    coverage_matches = abs(coverage - result["coverage"]) < 1e-8
    holes_match = holes == set(map(tuple, result["holes"]))
    connectivity_matches = abs(connectivity - result["connectivity"]) < 1e-8
    unreachable_match = unreachable == set(map(tuple, result["unreachable"]))
    feasible = valid and not holes and bool(sensors) and not unreachable

    checks = {
        "Environment integrity": True,
        "Environment identity": environment.identifier() == result["environment_id"],
        "Unique legal coordinates": valid,
        "Active count": result["count"] == len(sensors),
        "Coverage record": coverage_matches and holes_match and same_mode and same_target_count,
        "Connectivity record": connectivity_matches and unreachable_match,
        "All monitoring points covered": bool(len(points)) and not holes,
        "Every sensor can route to base": bool(sensors) and connected == len(sensors),
        "Feasibility record": result["feasible"] == feasible,
    }
    report = dict(
        passed=all(checks.values()),
        checks=checks,
        coverage=coverage,
        connectivity=connectivity,
    )
    return report
