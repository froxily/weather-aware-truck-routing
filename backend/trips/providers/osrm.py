"""Backup routes from the public OSRM server.

OSRM knows car roads only, so it cannot check truck limits such as low bridges.
It has no distance limit, which makes it the answer for coast-to-coast trips and
for times when the truck server is down.
"""

from ..errors import NoRouteFound, ServiceUnavailable
from ..geometry import Point, decode_polyline
from ..route import Route, light_path, truck_section
from . import valhalla
from .http import Service

METERS_PER_MILE = 1609.344

service = Service("backup routing", "https://router.project-osrm.org", seconds_between_calls=1)


def find_routes(start: Point, end: Point, load_lb: float) -> list[Route]:
    return _route([start, end], {"alternatives": "3"})


def find_detour(start: Point, via: Point, end: Point, load_lb: float) -> Route:
    try:
        road = valhalla.nearest_main_road(via)
    except ServiceUnavailable:
        road = via
    return _route([start, road, end], {"waypoints": "0;2", "continue_straight": "true"})[0]


def _route(points: list[Point], options: dict) -> list[Route]:
    stops = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in points)
    response = service.request(
        "GET",
        f"/route/v1/driving/{stops}",
        params={"overview": "full", "geometries": "polyline6", "steps": "true", **options},
    )
    if not response.is_success:
        raise NoRouteFound("No route was found between these places.")
    return [_read_route(route) for route in response.json()["routes"]]


def _read_route(route: dict) -> Route:
    steps = [step for leg in route["legs"] for step in leg["steps"]]
    sections = [
        truck_section(_road_name(step), step["distance"] / METERS_PER_MILE, step["duration"] / 60)
        for step in steps
    ]
    return Route(light_path(decode_polyline(route["geometry"])), sections)


def _road_name(step: dict) -> str:
    return step.get("ref", "").split(";")[0].strip() or step.get("name", "")
