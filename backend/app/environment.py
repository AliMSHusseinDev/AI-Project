"""Cartesian cell centers increase right and up from (0, 0).

Each rectangle starts at its lower-left cell and occupies whole cells in
positive X and Y. Canvas pixel conversion belongs to the frontend.
"""

import hashlib
import random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Point = tuple[int, int]
AREA_PER_OBSTACLE = 150
MAX_BLOCKED_PERCENT = 15
MAX_SIDE = 12
MAX_SEED = 2**31 - 1


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Obstacle(Model):
    id: str = Field(min_length=1, max_length=80)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1, le=MAX_SIDE)
    h: int = Field(ge=1, le=MAX_SIDE)

    def contains(self, point):
        x, y = point
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h

    def overlaps(self, other):
        return (
            self.x < other.x + other.w
            and other.x < self.x + self.w
            and self.y < other.y + other.h
            and other.y < self.y + self.h
        )


class Environment(Model):
    size: int = Field(default=30, ge=20, le=100)
    base: Point = (15, 15)
    base_margin: int = Field(default=0, ge=0, le=5)
    sensing: float = Field(default=5.5, gt=0, le=30)
    communication: float = Field(default=8, gt=0, le=30)
    spacing: int = Field(default=2, ge=2, le=6)
    seed: int = Field(default=42, ge=0, le=MAX_SEED)
    obstacles: list[Obstacle] = Field(default_factory=list)

    monitoring_mode: Literal["automatic", "manual"] = "automatic"
    manual_points: list[Point] = Field(default_factory=list, max_length=10000)

    @property
    def obstacle_limit(self):
        return max(1, self.size**2 // AREA_PER_OBSTACLE)

    @property
    def base_footprint(self):
        margin = self.base_margin
        return Obstacle(
            id="station",
            x=self.base[0] - margin,
            y=self.base[1] - margin,
            w=2 * margin + 1,
            h=2 * margin + 1,
        )

    @property
    def additional_capacity(self):
        used = sum(r.w * r.h for r in self.obstacles)
        # Every free cell outside the footprint fits one minimum-size (1 x 1) block.
        free_cells = self.size**2 - used - (2 * self.base_margin + 1) ** 2
        station = self.base_footprint
        free_cells -= sum(not station.contains(p) for p in self.manual_points)
        return min(
            self.obstacle_limit - len(self.obstacles),
            MAX_BLOCKED_PERCENT * self.size**2 // 100 - used,
            free_cells,
        )

    @model_validator(mode="after")
    def validate_layout(self):
        if not all(
            self.base_margin <= value < self.size - self.base_margin
            for value in self.base
        ):
            raise ValueError("Base station lies outside the grid.")
        if len(self.obstacles) > self.obstacle_limit:
            raise ValueError("Too many obstacles for this grid.")
        if (
            sum(r.w * r.h for r in self.obstacles) * 100
            > MAX_BLOCKED_PERCENT * self.size**2
        ):
            raise ValueError("Obstacles exceed the blocked-area limit.")
        if len({r.id for r in self.obstacles}) != len(self.obstacles):
            raise ValueError("Obstacle IDs must be unique.")
        for index, rect in enumerate(self.obstacles):
            if (
                rect.x + rect.w > self.size
                or rect.y + rect.h > self.size
                or rect.overlaps(self.base_footprint)
            ):
                raise ValueError("Obstacle crosses the grid edge or covers the base.")
            if any(rect.overlaps(other) for other in self.obstacles[:index]):
                raise ValueError("Obstacles overlap.")
        if len(set(self.manual_points)) != len(self.manual_points):
            raise ValueError("Monitoring points must be unique.")
        if any(
            not (0 <= x < self.size and 0 <= y < self.size)
            for x, y in self.manual_points
        ):
            raise ValueError("A monitoring point is outside the grid.")
        if any(r.contains(p) for r in self.obstacles for p in self.manual_points):
            raise ValueError("An obstacle covers a saved monitoring point.")
        return self

    def identifier(self):
        unchanged_schema = (
            self.monitoring_mode == "automatic" and not self.manual_points
        )
        data = self.model_dump_json(
            exclude={"monitoring_mode", "manual_points"} if unchanged_schema else set()
        )
        return hashlib.sha256(data.encode()).hexdigest()[:16]

    # Environment and candidate sites

    def lattice(self):
        """List unblocked sample cells in Y-then-X order, starting at the origin."""
        return [
            (x, y)
            for y in range(0, self.size, self.spacing)
            for x in range(0, self.size, self.spacing)
            if not any(rect.contains((x, y)) for rect in self.obstacles)
        ]

    def monitoring_points(self):
        return (
            list(self.manual_points)
            if self.monitoring_mode == "manual"
            else self.lattice()
        )

    def candidate_positions(self):
        """Reserve the station footprint while keeping the same stable site order."""
        station = self.base_footprint
        return [p for p in self.lattice() if not station.contains(p)]


def generate(environment, count, append=False):
    """Place seeded rectangles without covering the base or saved targets."""
    if not 0 <= count <= environment.obstacle_limit:
        raise ValueError("Requested count exceeds the grid limit.")
    if append and count - len(environment.obstacles) > environment.additional_capacity:
        raise ValueError("Not enough free obstacle capacity on this terrain.")
    rectangles = list(environment.obstacles) if append else []
    rng = random.Random(environment.seed + (len(rectangles) * 7919 if append else 0))
    remaining_area = MAX_BLOCKED_PERCENT * environment.size**2 // 100 - sum(
        r.w * r.h for r in rectangles
    )
    if count < len(rectangles) or remaining_area < count - len(rectangles):
        raise ValueError("The requested obstacles do not fit in the remaining area.")
    reserved = set(environment.manual_points)
    station = environment.base_footprint
    free_cells = (
        environment.size**2
        - station.w**2
        - sum(not station.contains(p) for p in reserved)
    )
    free_cells -= sum(r.w * r.h for r in rectangles)
    if count - len(rectangles) > free_cells:
        raise ValueError("Too few free cells for the requested obstacles.")
    remaining_area = min(remaining_area, free_cells)
    for attempt in range(256 if reserved else 5000):
        if len(rectangles) == count:
            return Environment(**(environment.model_dump() | {"obstacles": rectangles}))
        side = min(MAX_SIDE, max(2, environment.size // 7))
        width, height = rng.randint(1, side), rng.randint(1, side)
        # Reserve one free cell of area budget for each later obstacle.
        available = remaining_area - (count - len(rectangles) - 1)
        width = min(width, available)
        height = min(height, available // width)
        rect = Obstacle(
            id=f"block-{attempt}",
            x=rng.randrange(environment.size - width + 1),
            y=rng.randrange(environment.size - height + 1),
            w=width,
            h=height,
        )
        if (
            any(rect.id == r.id or rect.overlaps(r) for r in rectangles)
            or rect.overlaps(station)
            or any(
                (x, y) in reserved
                for x in range(rect.x, rect.x + width)
                for y in range(rect.y, rect.y + height)
            )
        ):
            continue
        rectangles.append(rect)
        remaining_area -= width * height
    ids = {r.id for r in rectangles}
    free = [
        (x, y)
        for y in range(environment.size)
        for x in range(environment.size)
        if (x, y) not in reserved
        and not station.contains((x, y))
        and not any(r.contains((x, y)) for r in rectangles)
    ]
    for x, y in rng.sample(free, count - len(rectangles)):
        name = f"cell-{x}-{y}"
        while name in ids:
            name += "_"
        ids.add(name)
        rectangles.append(Obstacle(id=name, x=x, y=y, w=1, h=1))
    if len(rectangles) == count:
        return Environment(**(environment.model_dump() | {"obstacles": rectangles}))
    raise ValueError("Too few free cells for these obstacles and monitoring points.")


def generate_fresh(environment, count):
    """Use the entered seed unless it reproduces the layout already on the map."""

    def geometry(layout):
        return {(r.x, r.y, r.w, r.h) for r in layout.obstacles}

    result = generate(environment, count)
    if count and count == len(environment.obstacles):
        previous = geometry(environment)
        for _ in range(32):
            if geometry(result) != previous:
                return result
            seed = (result.seed + 1) % (MAX_SEED + 1)
            result = generate(environment.model_copy(update={"seed": seed}), count)
        if geometry(result) == previous:
            raise ValueError(
                "Could not find a different layout. Change the obstacle count or free more cells."
            )
    return result
