"""Chooses where to read the weather: along each route, and either side of it.

The heatmap reuses the forecasts already fetched for the checkpoints and adds
two rows of points beside each route. That keeps the shading exact on the road
and keeps the number of weather calls low.
"""

from collections.abc import Iterable
from math import hypot

from .geometry import Point, miles_per_degree_lon, offset
from .route import Route

GRID_STEPS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5)  # degrees; 0.05 is about 3 miles
# Together these stay under the 600 places a minute that the free weather service allows.
MAX_ROUTE_SITES = 400
MAX_SIDE_SITES = 90


def corridor_width_miles(routes: list[Route]) -> float:
    """Distance shown on each side of a route: 4% of the trip, from 12 to 80 miles."""
    longest = max(route.miles for route in routes)
    return min(max(longest * 0.04, 12), 80)


def snap(point: Point, step: float) -> Point:
    return round(round(point[0] / step) * step, 2), round(round(point[1] / step) * step, 2)


def route_grid_step(points: Iterable[Point]) -> float:
    """The finest grid that keeps the number of places within the free limit.

    Checkpoints that share a grid square share one forecast. Weather models use
    squares of 2 to 15 miles, so sharing a small square loses nothing. Only very
    long trips with a 10 mile interval need the coarser steps.
    """
    points = list(points)
    for step in GRID_STEPS:
        if len({snap(point, step) for point in points}) <= MAX_ROUTE_SITES:
            return step
    return GRID_STEPS[-1]


def side_points(routes: list[Route], width_miles: float) -> list[Point]:
    """Points on both sides of every route, for the edges of the heatmap."""
    total = sum(route.miles for route in routes)
    spacing = max(width_miles, 2 * total / MAX_SIDE_SITES)
    points: dict[Point, None] = {}
    for route in routes:
        mile = spacing / 2
        while mile < route.miles:
            for side in (-width_miles, width_miles):
                points[snap(_beside(route, mile, side), GRID_STEPS[1])] = None
            mile += spacing
    return list(points)


def _beside(route: Route, mile: float, side_miles: float) -> Point:
    """The point this far to the right (or left, if negative) of the road's direction."""
    reach = abs(side_miles)
    back = route.point_at(max(0.0, mile - reach))
    ahead = route.point_at(min(route.miles, mile + reach))
    here = route.point_at(mile)
    north = (ahead[0] - back[0]) * 69
    east = (ahead[1] - back[1]) * miles_per_degree_lon(here[0])
    length = hypot(north, east) or 1.0
    return offset(
        here,
        north_miles=-east / length * side_miles,
        east_miles=north / length * side_miles,
    )
