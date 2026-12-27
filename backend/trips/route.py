"""One drivable route, and where the truck is along it."""

from dataclasses import dataclass
from functools import cached_property

from .geometry import Point, cumulative_miles, interpolate, simplify

TRUCK_TOP_SPEED_MPH = 65  # a common speed limiter setting
PATH_TOLERANCE_MILES = 0.015  # about 25 metres, too small to see on the map


@dataclass(frozen=True)
class RoadSection:
    """One instruction from the routing API: stay on this road for a while."""

    road: str
    miles: float
    minutes: float


def truck_section(road: str, miles: float, minutes: float) -> RoadSection:
    """A section driven at no more than the truck's own top speed.

    The routing APIs are left to choose roads at normal traffic speeds. Capping
    the speed inside the API instead makes a two-lane road look as fast as an
    interstate, and it then sends the truck down the two-lane road.
    """
    return RoadSection(road, miles, max(minutes, miles / TRUCK_TOP_SPEED_MPH * 60))


@dataclass(frozen=True)
class Route:
    path: list[Point]
    sections: list[RoadSection]

    @cached_property
    def miles(self) -> float:
        return self._section_ends[0][-1]

    @cached_property
    def drive_minutes(self) -> float:
        return self._section_ends[1][-1]

    def drive_minutes_at(self, mile: float) -> float:
        """Driving time to a mile mark, using the speed of each road section."""
        return interpolate(mile, *self._section_ends)

    def mile_at(self, drive_minutes: float) -> float:
        miles, minutes = self._section_ends
        return interpolate(drive_minutes, minutes, miles)

    def point_at(self, mile: float) -> Point:
        lats, lons = self._path_columns
        return interpolate(mile, self._path_miles, lats), interpolate(mile, self._path_miles, lons)

    def path_between(self, start_mile: float, end_mile: float) -> list[Point]:
        inside = [
            point
            for point, mile in zip(self.path, self._path_miles, strict=True)
            if start_mile < mile < end_mile
        ]
        return [self.point_at(start_mile), *inside, self.point_at(end_mile)]

    def sample(self, every_miles: float) -> list[Point]:
        steps = max(1, round(self.miles / every_miles))
        return [self.point_at(self.miles * i / steps) for i in range(steps + 1)]

    @cached_property
    def _section_ends(self) -> tuple[list[float], list[float]]:
        """Miles and minutes from the start to the end of each section."""
        miles, minutes = [0.0], [0.0]
        for section in self.sections:
            miles.append(miles[-1] + section.miles)
            minutes.append(minutes[-1] + section.minutes)
        return miles, minutes

    @cached_property
    def _path_columns(self) -> tuple[list[float], list[float]]:
        return [lat for lat, _ in self.path], [lon for _, lon in self.path]

    @cached_property
    def _path_miles(self) -> list[float]:
        """Miles to each point, scaled so the line ends at the API's own distance."""
        measured = cumulative_miles(self.path)
        scale = self.miles / measured[-1] if measured[-1] else 1.0
        return [mile * scale for mile in measured]


def light_path(path: list[Point]) -> list[Point]:
    """Routing APIs send a point every few metres. Keep only those that shape the line."""
    return simplify(path, PATH_TOLERANCE_MILES)
