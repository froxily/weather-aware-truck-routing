"""Places checkpoints along a route and colours the road between them."""

from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise

from .geometry import Point
from .risk import RiskLevel
from .route import Route
from .schedule import Schedule


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: Point
    arrival: datetime
    # The stretch of road this checkpoint speaks for: halfway to each neighbour.
    from_mile: float
    to_mile: float

    @property
    def stretch_miles(self) -> float:
        return self.to_mile - self.from_mile


def place_checkpoints(route: Route, schedule: Schedule, interval_miles: float) -> list[Checkpoint]:
    """One checkpoint at the start, one every interval, and one at the destination."""
    miles = [0.0]
    while miles[-1] + interval_miles < route.miles:
        miles.append(miles[-1] + interval_miles)
    miles.append(route.miles)

    halfway = [(a + b) / 2 for a, b in pairwise(miles)]
    edges = [0.0, *halfway, route.miles]
    return [
        Checkpoint(
            mile=mile,
            point=route.point_at(mile),
            arrival=schedule.arrival(route.drive_minutes_at(mile)),
            from_mile=edges[i],
            to_mile=edges[i + 1],
        )
        for i, mile in enumerate(miles)
    ]


@dataclass(frozen=True)
class Stretch:
    level: RiskLevel
    from_mile: float
    to_mile: float


def merge_stretches(checkpoints: list[Checkpoint], levels: list[RiskLevel]) -> list[Stretch]:
    """Join neighbouring stretches of the same level into one line for the map."""
    merged: list[Stretch] = []
    for checkpoint, level in zip(checkpoints, levels, strict=True):
        if merged and merged[-1].level == level:
            merged[-1] = Stretch(level, merged[-1].from_mile, checkpoint.to_mile)
        else:
            merged.append(Stretch(level, checkpoint.from_mile, checkpoint.to_mile))
    return merged
