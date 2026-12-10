from math import dist
import numpy as np


def visible_endpoints(origin, endpoints, obstacles):
    """Test a batch of lines against rectangular walls.

    Think of t=0 as the starting point and t=1 as the end. Each wall narrows
    the part of the line that can lie inside it. Touching counts as blocked.
    """
    visible = np.ones(len(endpoints), dtype=bool)
    delta = endpoints - origin
    for rect in obstacles:
        low = np.array([rect.x - 0.5, rect.y - 0.5])
        high = low + [rect.w, rect.h]
        if np.any(np.maximum(endpoints.max(axis=0), origin) < low) or np.any(
            np.minimum(endpoints.min(axis=0), origin) > high
        ):
            continue
        # Start with the entire line, then narrow it on both axes.
        enter = np.zeros(len(endpoints))
        leave = np.ones(len(endpoints))
        for axis in (0, 1):
            step = delta[:, axis]
            parallel = step == 0
            # Avoid dividing by zero for lines parallel to this axis.
            divisor = np.where(parallel, 1, step)
            first = (low[axis] - origin[axis]) / divisor
            last = (high[axis] - origin[axis]) / divisor
            outside = not low[axis] <= origin[axis] <= high[axis]
            enter = np.maximum(
                enter,
                np.where(
                    parallel, np.inf if outside else -np.inf, np.minimum(first, last)
                ),
            )
            leave = np.minimum(
                leave, np.where(parallel, np.inf, np.maximum(first, last))
            )
        # A line with entry after exit never touches the box.
        visible &= enter > leave
    return visible


def has_line_of_sight(start, end, obstacles):
    return bool(visible_endpoints(start, np.asarray([end]), obstacles)[0])


def calculate_euclidean_distance(start, end):
    return dist(start, end)
