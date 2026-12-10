"""Build the radio graph and score each distinct sensor layout once."""

from collections import deque
from dataclasses import dataclass
import numpy as np
from .geometry import visible_endpoints

HOLE_WEIGHT = 1
DISCONNECTED_WEIGHT = 5


def flood(start, remaining, neighbors):
    """Find all allowed radios reachable from start, one hop at a time."""
    reached = {start}
    queue = deque([start])
    while queue:
        for node in neighbors[queue.popleft()] & remaining:
            remaining.remove(node)
            reached.add(node)
            queue.append(node)
    return reached


@dataclass(frozen=True)
class Score:
    cost: int
    holes: int
    disconnected: int


class Terrain:
    """Store geometry shared by every candidate layout in one run."""

    def __init__(self, environment):
        # Environment and candidate sites. The base is a radio, never a sensor site.
        self.env = environment
        self.points = environment.monitoring_points()
        if not self.points:
            raise ValueError(
                "Add at least one required monitoring point before running."
            )
        self.sites = environment.candidate_positions()
        self.base = len(self.sites)
        self.positions = self.sites + [environment.base]
        # A site ID is the position of a coordinate in this stable list.
        self.index = {point: i for i, point in enumerate(self.sites)}
        self.full = (1 << len(self.points)) - 1  # All target bits are set.
        self.masks = []
        self.neighbors = []
        self.build_masks_and_links()
        self.parent = self.build_base_tree()

    def build_masks_and_links(self):
        """Precompute target masks and radio links so scoring can reuse them."""
        targets = np.asarray(self.points)
        nodes = np.asarray(self.positions)
        for site, position in enumerate(self.positions):
            if site != self.base:
                hits = self.visible_indices(position, targets, self.env.sensing)
                mask = np.zeros(len(targets), dtype=np.uint8)
                mask[hits] = 1
                # One bit per target lets coverage combine many sensors with OR.
                packed = np.packbits(mask, bitorder="little")
                self.masks.append(int.from_bytes(packed.tobytes(), "little"))
            links = self.visible_indices(position, nodes, self.env.communication)
            self.neighbors.append(set(links.tolist()) - {site})

    def build_base_tree(self):
        """Store one shortest-hop route to the base for each reachable site."""
        # Only the base component of the full candidate graph can supply relays.
        parents = {}
        queue = deque([self.base])
        while queue:
            parent = queue.popleft()
            for site in sorted(self.neighbors[parent]):
                if site != self.base and site not in parents:
                    parents[site] = parent
                    queue.append(site)
        return parents

    def visible_indices(self, position, targets, radius):
        """Test range first, then check the remaining lines for obstacles."""
        delta = targets - position
        # Squared Euclidean distance gives the same range test without square roots.
        squared_distances = np.einsum("ij,ij->i", delta, delta)
        near = np.flatnonzero(squared_distances <= radius**2)
        if len(near) and self.env.obstacles:
            near = near[visible_endpoints(position, targets[near], self.env.obstacles)]
        return near

    # Coverage and connectivity for one encoded layout.
    def covered(self, deployment):
        """Combine the targets seen by all active sensors."""
        mask = 0
        for site in deployment:
            mask |= self.masks[site]
        return mask

    def components(self, deployment):
        """Separate connected sensors from groups with no route to the base."""
        remaining = set(deployment)
        connected = flood(self.base, remaining, self.neighbors)
        islands = []
        while remaining:
            start = min(remaining)
            remaining.remove(start)
            islands.append(flood(start, remaining, self.neighbors))
        return connected, islands


class Evaluator:
    """Integer cost preserves the order (feasibility, weighted violations, count)."""

    def __init__(self, terrain, budget):
        self.terrain = terrain
        self.cache = {}
        self.budget = budget
        self.best_costs = []

    def evaluate(self, deployment):
        """Return a score. Only the first score for a layout uses the budget."""
        cached = self.cache.get(deployment)
        if cached is not None:
            return cached
        if len(self.cache) >= self.budget:
            raise ValueError("Evaluation budget exhausted")

        terrain = self.terrain
        # Coverage and connectivity are separate requirements.
        covered_count = terrain.covered(deployment).bit_count()
        holes = len(terrain.points) - covered_count
        reached = flood(terrain.base, set(deployment), terrain.neighbors)
        connected_sensors = len(reached) - 1  # Exclude the base.
        disconnected = len(deployment) - connected_sensors

        # Fitness function: even one violation costs more than a full legal layout.
        violations = HOLE_WEIGHT * holes + DISCONNECTED_WEIGHT * disconnected
        cost = violations * (len(terrain.sites) + 1) + len(deployment)
        score = Score(cost, holes, disconnected)
        self.cache[deployment] = score

        # Performance history records the best cost after each new score.
        best = min(self.best_costs[-1], cost) if self.best_costs else cost
        self.best_costs.append(best)
        return score
