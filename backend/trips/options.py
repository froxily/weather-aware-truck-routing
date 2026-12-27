"""Builds the three route options.

Routing APIs often return only one or two routes for a long trip, and their
alternatives can differ by a few streets. So when needed we also ask for detours:
routes that must pass a main road well to the left or right of the first route.
Those are real routes from the same API, and they are far enough apart to meet
different weather.
"""

import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from types import ModuleType

from .errors import NoRouteFound, ServiceUnavailable
from .geometry import Point, distance_miles, miles_per_degree_lon, offset
from .providers import osrm, valhalla
from .route import Route

log = logging.getLogger(__name__)

WANTED = 3
DETOUR_SHARES = (0.12, 0.22)  # how far aside, as a share of the trip length
SAME_ROAD_MILES = 1.5  # less on short trips, where roads sit closer together
MAX_OVERLAP = 0.8
MAX_TIME_RATIO = 1.6

# The truck server refuses trips over 1,500 km (932 miles). The margin leaves room for detours.
TRUCK_SERVER_MAX_MILES = 850

TOO_LONG = (
    "This trip is longer than the free truck router allows, so the routes use the general "
    "road network. Check truck limits such as low bridges before you drive."
)
TRUCK_SERVER_DOWN = (
    "The truck router is not answering, so the routes use the general road network. "
    "Check truck limits such as low bridges before you drive."
)
TOO_FEW = "Only {count} different route{s} could be found between these places."


@dataclass(frozen=True)
class RouteOptions:
    routes: list[Route]  # fastest first
    notes: list[str]


def find_options(start: Point, end: Point, load_lb: float) -> RouteOptions:
    if distance_miles(start, end) > TRUCK_SERVER_MAX_MILES:
        return _find_with(osrm, start, end, load_lb, [TOO_LONG])
    try:
        return _find_with(valhalla, start, end, load_lb, [])
    except ServiceUnavailable:
        log.warning("Truck router unavailable, using the backup")
        return _find_with(osrm, start, end, load_lb, [TRUCK_SERVER_DOWN])


def _find_with(
    engine: ModuleType, start: Point, end: Point, load_lb: float, notes: list[str]
) -> RouteOptions:
    """Use one engine for all three routes, so their travel times can be compared."""
    found = engine.find_routes(start, end, load_lb)
    chosen = choose_different(found)
    for vias in _detour_points(found[0], start, end):
        if len(chosen) == WANTED:
            break
        found += _find_detours(engine, start, vias, end, load_lb)
        chosen = choose_different(found)
    if len(chosen) < WANTED:
        chosen = choose_different(found, max_overlap=0.97, max_time_ratio=3)
    if len(chosen) < WANTED:
        notes = [*notes, TOO_FEW.format(count=len(chosen), s="" if len(chosen) == 1 else "s")]
    return RouteOptions(chosen, notes)


def _detour_points(route: Route, start: Point, end: Point) -> Iterator[tuple[Point, Point]]:
    """Pairs of points either side of the route's middle, at a right angle to the trip."""
    middle = route.point_at(route.miles / 2)
    north = (end[0] - start[0]) * 69
    east = (end[1] - start[1]) * miles_per_degree_lon(middle[0])
    for share in DETOUR_SHARES:
        yield (
            offset(middle, north_miles=east * share, east_miles=-north * share),
            offset(middle, north_miles=-east * share, east_miles=north * share),
        )


def _find_detours(
    engine: ModuleType, start: Point, vias: tuple[Point, ...], end: Point, load_lb: float
) -> list[Route]:
    def find(via: Point) -> Route | None:
        try:
            return engine.find_detour(start, via, end, load_lb)
        except (NoRouteFound, ServiceUnavailable):
            return None  # for example, the point fell in the sea

    with ThreadPoolExecutor(len(vias)) as pool:
        return [route for route in pool.map(find, vias) if route]


def choose_different(
    routes: list[Route],
    max_overlap: float = MAX_OVERLAP,
    max_time_ratio: float = MAX_TIME_RATIO,
) -> list[Route]:
    """Pick the fastest route, then the best mix of short time and new road.

    Near copies and very slow detours are left out. The result is fastest first.
    """
    fastest = min(routes, key=lambda route: route.drive_minutes)
    chosen = [fastest]
    left = [
        route
        for route in routes
        if route is not fastest and route.drive_minutes <= max_time_ratio * fastest.drive_minutes
    ]
    while left and len(chosen) < WANTED:
        shared = {id(route): max(overlap(route, other) for other in chosen) for route in left}
        left = [route for route in left if shared[id(route)] <= max_overlap]
        if left:
            best = min(left, key=lambda route: route.drive_minutes * (1 + shared[id(route)]))
            chosen.append(best)
            left.remove(best)
    return sorted(chosen, key=lambda route: route.drive_minutes)


def overlap(a: Route, b: Route) -> float:
    """Share of route a that runs on, or right next to, route b."""
    same_road = min(SAME_ROAD_MILES, a.miles / 60)
    near: dict[tuple[int, int], list[Point]] = {}
    for point in b.sample(same_road):
        near.setdefault(_cell(point), []).append(point)

    def is_shared(point: Point) -> bool:
        row, column = _cell(point)
        return any(
            distance_miles(point, other) <= same_road
            for r in (row - 1, row, row + 1)
            for c in (column - 1, column, column + 1)
            for other in near.get((r, c), [])
        )

    a_points = a.sample(same_road)
    return sum(map(is_shared, a_points)) / len(a_points)


def _cell(point: Point) -> tuple[int, int]:
    """A 0.05 degree square, wider than SAME_ROAD_MILES anywhere in North America."""
    return round(point[0] * 20), round(point[1] * 20)
