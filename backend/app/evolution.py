"""Run GA and MA on the same set-based model of a sensor layout."""

from decimal import Decimal
from hashlib import sha256
import json
from math import dist
import random
from time import perf_counter
from typing import Literal
from pydantic import Field, model_validator
from .environment import Model
from .fitness import Terrain, Evaluator
from .validation import validate


class Settings(Model):
    population: int = Field(default=18, ge=4, le=80)
    generations: int = Field(default=40, ge=1, le=300)
    budget: int = Field(default=600, ge=80, le=5000)
    seed: int = Field(default=7, ge=0, le=2147483647)
    local_fraction: float = Field(default=0.45, ge=0, le=1)
    local_budget_fraction: float = Field(default=0.30, ge=0, le=1)
    parent_selection: Literal["tournament", "roulette", "rank"] = "tournament"
    crossover: Literal["geographic", "single_point", "two_point", "uniform"] = "geographic"
    mutation: Literal["mixed", "add", "remove", "move"] = "mixed"
    survivor_selection: Literal["generational", "fitness", "age"] = "generational"
    elitism: bool = True
    elites: int = Field(default=2, ge=0, le=79)

    @model_validator(mode="after")
    def validate_survivors(self):
        if self.elitism and self.elites >= self.population:
            raise ValueError("Elite count must leave room for at least one child.")
        return self

    @property
    def local_evaluation_limit(self):
        # Round down to whole scores. Decimal keeps values such as 0.29 exact.
        return int(Decimal(str(self.local_budget_fraction)) * self.budget)


# Greedy seeding and population initialization

def connected_seed(terrain):
    """Return a starter layout and whether the candidate graph can cover all targets."""
    missing = terrain.full  # The set of targets still needing coverage, stored as bits.
    selected = set()
    while missing and terrain.parent:
        # Pick the reachable site that sees the most still-missing targets.
        site = max(
            terrain.parent, key=lambda i: (terrain.masks[i] & missing).bit_count()
        )
        if not terrain.masks[site] & missing:
            break
        # Add relays on the stored path so this site can reach the base.
        while site != terrain.base and site not in selected:
            selected.add(site)
            missing &= ~terrain.masks[site]
            site = terrain.parent[site]
    return frozenset(selected), not missing


def initial_population(seed_layout, population_size, terrain, rng):
    """Start with the greedy layout and fill the group with changed copies."""
    population = [seed_layout]
    for _ in range(population_size - 1):
        layout = seed_layout
        for _ in range(rng.randint(1, 5)):
            layout = mutate(layout, terrain, rng)
        population.append(layout)
    return population


# Parent selection

def select_parent(population, evaluator, rng, tournament_size=3):
    """Draw a small group of layouts and return the one with the lowest cost."""
    return min(
        rng.sample(population, tournament_size),
        key=lambda child: evaluator.evaluate(child).cost,
    )


def selection_weights(population, evaluator, method):
    """Give cheaper layouts a larger chance of being picked."""
    costs = [evaluator.cache[layout].cost for layout in population]
    if method == "roulette":
        return [1 / (1 + cost) for cost in costs]
    # Ties get equal weights. The cheapest distinct cost gets the highest rank.
    ranks = {cost: rank for rank, cost in enumerate(sorted(set(costs), reverse=True), 1)}
    return [ranks[cost] for cost in costs]


# Crossover mixes two layouts. Both parents and the child use site IDs.

def geographic_crossover(first, second, terrain, rng):
    axis = rng.randrange(2)
    split = rng.randrange(1, terrain.env.size)
    return frozenset(
        [i for i in first if terrain.sites[i][axis] < split]
        + [i for i in second if terrain.sites[i][axis] >= split]
    )


def uniform_crossover(first, second, _terrain, rng):
    child = set(first & second)
    different_sites = sorted(first ^ second)
    for site in different_sites:
        if rng.random() < 0.5:
            child.add(site)
    return frozenset(child)


def point_crossover(first, second, terrain, rng, *, cuts):
    """Cut the sorted site-ID list at one or two boundaries.

    With one cut, copy the suffix from the second parent. With two cuts,
    copy only the middle from the second parent.
    """
    # IDs index the existing deterministic list of valid sites.
    boundaries = range(1, len(terrain.sites))
    if not boundaries:
        return first
    points = sorted(rng.sample(boundaries, min(cuts, len(boundaries))))
    if len(points) == 1:
        cut = points[0]
        return frozenset(i for i in first if i < cut) | {
            i for i in second if i >= cut
        }
    low, high = points
    return frozenset(i for i in first if not low <= i < high) | {
        i for i in second if low <= i < high
    }


def cross_layouts(first, second, terrain, rng, method):
    if method == "geographic":
        return geographic_crossover(first, second, terrain, rng)
    if method == "uniform":
        return uniform_crossover(first, second, terrain, rng)
    cuts = 1 if method == "single_point" else 2
    return point_crossover(first, second, terrain, rng, cuts=cuts)


# Mutation adds, removes or moves one sensor at a time.

MUTATION_OPERATIONS = ("move", "add", "remove")


def mutate(child, terrain, rng, operation=None, *, operations=MUTATION_OPERATIONS):
    """Return a changed layout, with no repeated sites."""
    operation = operation or rng.choice(operations)
    sites = set(child)
    if operation in ("move", "remove") and sites:
        old = rng.choice(sorted(sites))
        sites.remove(old)
    if operation in ("move", "add"):
        available = sorted(set(range(len(terrain.sites))) - child)
        if available:
            sites.add(rng.choice(available))
        elif operation == "move":
            # A full layout has no spare site to move to.
            return child
    return frozenset(sites)


# MA local search tries to fix holes and disconnected groups.

def repair_targets(child, terrain, rng):
    """Choose which sensor should move and which point it should move toward."""
    connected, islands = terrain.components(child)
    targets = []
    for island in islands:
        shortest_distance = float("inf")
        for island_site in island:
            for connected_site in connected:
                gap = dist(terrain.positions[island_site], terrain.positions[connected_site])
                if gap < shortest_distance:
                    source, anchor = island_site, connected_site
                    shortest_distance = gap
        targets.append((source, terrain.positions[anchor]))
        # The base itself cannot move.
        if anchor != terrain.base:
            targets.append((anchor, terrain.positions[source]))
    missing = terrain.full ^ terrain.covered(child)
    if missing and child:
        holes = [
            point for index, point in enumerate(terrain.points) if missing >> index & 1
        ]
        for point in rng.sample(holes, min(3, len(holes))):
            source = min(child, key=lambda site: dist(terrain.sites[site], point))
            targets.append((source, point))
    return targets


def directed_moves(child, terrain, rng):
    """Try legal sites a single grid step away, starting toward the target."""
    step = terrain.env.spacing
    for source, target in repair_targets(child, terrain, rng):
        x, y = terrain.sites[source]
        nearby = [
            (x + dx, y + dy) for dx in (-step, 0, step) for dy in (-step, 0, step)
        ]
        for point in sorted(nearby, key=lambda p: dist(p, target)):
            site = terrain.index.get(point)
            if site is not None and site not in child:
                yield (child - {source}) | {site}


def improve_deployment_with_local_search(child, evaluator, rng, stats, *, allowance):
    """Take the first better neighbor, for at most two rounds."""
    stats["attempts"] += 1
    before = len(evaluator.cache)
    seen = set()
    for _ in range(2):
        start = child
        score = evaluator.evaluate(child)
        if score.holes or score.disconnected:
            neighbors = directed_moves(child, evaluator.terrain, rng)
        else:
            order = sorted(child)
            rng.shuffle(order)
            neighbors = (child - {site} for site in order)
        checked = 0
        for neighbor in neighbors:
            if neighbor in seen:
                continue
            seen.add(neighbor)
            cached = evaluator.cache.get(neighbor)
            if cached is None and (
                len(evaluator.cache) - before >= allowance
                or len(evaluator.cache) >= evaluator.budget
            ):
                break
            checked += 1
            # Reading an old score costs no evaluation.
            neighbor_score = cached
            if neighbor_score is None:
                neighbor_score = evaluator.evaluate(neighbor)
            if neighbor_score.cost < score.cost:
                stats["improvements"] += 1
                child = neighbor
                break
            if checked >= 8:
                break
        if child == start:
            break
    stats["evaluations"] += len(evaluator.cache) - before
    return child


# Survivor selection and elitism

def next_population(parents, offspring, elites, method, cost, births, generation):
    """Reserve elites, then fill the other slots using the selected rule."""
    if method == "generational":
        return parents[:elites] + offspring
    candidates = parents[elites:] + offspring
    if method == "fitness":
        ranked = sorted(candidates, key=cost)
    else:
        # An unchanged copy of a resident layout inherits its tenure.
        ranked = sorted(candidates, key=lambda p: (-births.get(p, generation), cost(p)))
    return parents[:elites] + ranked[: len(parents) - elites]


def choose_parent(population, evaluator, rng, weights):
    """Use tournament selection when no roulette or rank weights were prepared."""
    if weights is None:
        return select_parent(population, evaluator, rng)
    return rng.choices(population, weights=weights, k=1)[0]


def make_child(population, evaluator, rng, weights, settings):
    """Apply the same genetic steps in GA and MA."""
    terrain = evaluator.terrain
    child = choose_parent(population, evaluator, rng, weights)
    if rng.random() < 0.85:
        other = choose_parent(population, evaluator, rng, weights)
        child = cross_layouts(child, other, terrain, rng, settings.crossover)
    if rng.random() < 0.8:
        if settings.mutation == "mixed":
            child = mutate(child, terrain, rng)
        else:
            child = mutate(child, terrain, rng, operations=(settings.mutation,))
    return child


def refine_child(child, evaluator, rng, settings, local_limit, stats, refined):
    """Use the smaller of the per-child, global and local allowances."""
    if child in refined or stats["evaluations"] >= local_limit:
        return child
    allowance = min(
        4,
        evaluator.budget - len(evaluator.cache),
        local_limit - stats["evaluations"],
    )
    if allowance <= 0 or rng.random() >= settings.local_fraction:
        return child
    refined.add(child)
    return improve_deployment_with_local_search(
        child, evaluator, rng, stats, allowance=allowance,
    )


def score_population(population, evaluator):
    """Score the start in its original order so both methods have the same first history."""
    for layout in population:
        evaluator.evaluate(layout)
    return min(population, key=lambda layout: evaluator.cache[layout].cost)


def evolve(population, best, evaluator, settings, algorithm, rng, possible, progress):
    """Run generations and return the best layout, history and stop reason."""
    elites = settings.elites if settings.elitism else 0
    child_slots = settings.population - elites
    local_limit = settings.local_evaluation_limit if algorithm == "MA" else 0
    # Local random choices must not change the stream used by both genetic searches.
    local_rng = random.Random(f"local:{settings.seed}")
    local = dict(attempts=0, improvements=0, evaluations=0)
    refined = set()
    births = dict.fromkeys(population, 0)
    history = []
    partial = False

    def cost(layout):
        return evaluator.cache[layout].cost

    # Generations. Generation 0 is the scored start; a partial last round is recorded too.
    for generation in range(settings.generations + 1):
        evaluations = len(evaluator.cache)
        history.append(dict(
            generation=generation,
            evaluations=evaluations,
            cost=cost(best),
            sensors=len(best),
            partial=partial,
        ))
        progress(generation, evaluations, cost(best))

        # Termination conditions: a proven impossibility, the score cap or the round cap.
        if not possible:
            termination = "Infeasible terrain"
        elif evaluations >= evaluator.budget:
            termination = "Evaluation budget"
        elif generation == settings.generations:
            termination = "Generation limit"
        else:
            termination = None
        if termination:
            break

        parents = sorted(population, key=cost) if elites else population
        weights = None
        if settings.parent_selection != "tournament":
            weights = selection_weights(population, evaluator, settings.parent_selection)
        children = []
        while len(children) < child_slots and len(evaluator.cache) < evaluator.budget:
            child = make_child(population, evaluator, rng, weights, settings)
            evaluator.evaluate(child)
            if algorithm == "MA":
                child = refine_child(
                    child, evaluator, local_rng, settings, local_limit, local, refined,
                )
            children.append(child)
            # Track the best answer even if the survivor rule drops this layout.
            if cost(child) < cost(best):
                best = child
        partial = len(children) < child_slots
        if not partial:
            population = next_population(
                parents, children, elites, settings.survivor_selection,
                cost, births, generation + 1,
            )
            births = {layout: births.get(layout, generation + 1) for layout in population}

    completed = generation - int(partial)
    local["budget"] = local_limit
    local["share"] = local["evaluations"] / len(evaluator.cache)
    return best, history, completed, termination, local


# GA and MA execution. The result carries the data used for performance analysis.

def optimize(environment, settings, algorithm: Literal["GA", "MA"], progress=lambda *args: None):
    """Prepare terrain, start the search, then decode and audit the best layout."""
    started = perf_counter()
    terrain = Terrain(environment)
    evaluator = Evaluator(terrain, settings.budget)
    rng = random.Random(settings.seed)
    seed_layout, possible = connected_seed(terrain)
    population = initial_population(seed_layout, settings.population, terrain, rng)
    best = score_population(population, evaluator)
    initial_evaluations = len(evaluator.cache)
    # This ID proves that a pair started with the same layouts in the same order.
    initial_population_id = sha256(
        json.dumps([sorted(layout) for layout in population]).encode()
    ).hexdigest()[:16]
    best, history, completed, termination, local = evolve(
        population, best, evaluator, settings, algorithm, rng, possible, progress,
    )
    result = decode_layout(terrain, evaluator, best)
    result.update(
        algorithm=algorithm,
        possible=possible,
        initial_count=len(seed_layout),
        initial_evaluations=initial_evaluations,
        initial_population_id=initial_population_id,
        generations=completed,
        termination=termination,
        evaluations=len(evaluator.cache),
        evaluation_history=evaluator.best_costs,
        history=history,
        local=local,
        seed=settings.seed,
        settings=settings.model_dump(),
        environment_id=environment.identifier(),
    )
    result["audit"] = validate(environment, result)
    result["seconds"] = perf_counter() - started
    return result


# Encoding and decoding. A layout stores site IDs, so no grid is copied during search.

def decode_layout(terrain, evaluator, layout):
    """Turn the best layout into coordinates, links and measured coverage."""
    score = evaluator.evaluate(layout)
    connected, _ = terrain.components(layout)
    covered_mask = terrain.covered(layout)
    sensor_ids = sorted(layout)
    sensor_count = len(sensor_ids)
    target_count = len(terrain.points)

    # Draw each two-way radio link once.
    links = []
    active_radios = layout | {terrain.base}
    for site in sensor_ids:
        for other in sorted(terrain.neighbors[site] & active_radios):
            if other > site:
                links.append([terrain.positions[site], terrain.positions[other]])

    holes = []
    for index, point in enumerate(terrain.points):
        if not (covered_mask >> index) & 1:
            holes.append(point)

    return dict(
        positions=[terrain.sites[site] for site in sensor_ids],
        count=sensor_count,
        coverage=100 * (target_count - score.holes) / target_count,
        connectivity=100 * (sensor_count - score.disconnected) / sensor_count
        if sensor_count else 0,
        holes=holes,
        unreachable=[terrain.sites[site] for site in sensor_ids if site not in connected],
        links=links,
        feasible=not score.holes and not score.disconnected and bool(layout),
        monitoring_count=target_count,
        monitoring_mode=terrain.env.monitoring_mode,
        cost=score.cost,
    )
