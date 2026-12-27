"""Truck routes from the public Valhalla server run by FOSSGIS (OpenStreetMap)."""

from ..errors import NoRouteFound, ServiceUnavailable
from ..geometry import Point, decode_polyline
from ..route import Route, light_path, truck_section
from .http import Service

LB_PER_METRIC_TON = 2204.62
EMPTY_TRUCK_LB = 35_000  # tractor plus empty 53 ft trailer

# The server allows one call per second for each user.
service = Service("truck routing", "https://valhalla1.openstreetmap.de", seconds_between_calls=1)


def find_routes(start: Point, end: Point, load_lb: float) -> list[Route]:
    """The best truck route plus up to two alternatives."""
    answer = _route([_location(start), _location(end)], load_lb, alternates=2)
    trips = [answer["trip"], *(other["trip"] for other in answer.get("alternates", []))]
    return [_read_trip(trip) for trip in trips]


def find_detour(start: Point, via: Point, end: Point, load_lb: float) -> Route:
    """The best truck route that passes through a main road near the via point."""
    through = _location(via) | {"type": "through"} | _MAIN_ROADS_ONLY
    answer = _route([_location(start), through, _location(end)], load_lb)
    return _read_trip(answer["trip"])


def nearest_main_road(point: Point) -> Point:
    edges = _locate([_location(point) | _MAIN_ROADS_ONLY])[0].get("edges")
    return (edges[0]["correlated_lat"], edges[0]["correlated_lon"]) if edges else point


def roads_at(points: list[Point]) -> list[list[str]]:
    """The names of the road at each point, such as ["I 95 North", "New England Thruway"]."""
    answers = _locate([_location(point) for point in points], verbose=True)
    return [
        answer["edges"][0]["edge_info"].get("names", []) if answer.get("edges") else []
        for answer in answers
    ]


_MAIN_ROADS_ONLY = {"radius": 30_000, "search_filter": {"min_road_class": "primary"}}


def _location(point: Point) -> dict:
    return {"lat": point[0], "lon": point[1]}


def _locate(locations: list[dict], verbose: bool = False) -> list[dict]:
    response = service.request(
        "POST", "/locate", json={"locations": locations, "costing": "truck", "verbose": verbose}
    )
    if not response.is_success:
        raise ServiceUnavailable("The road lookup is not answering.")
    return response.json()


def _route(locations: list[dict], load_lb: float, alternates: int = 0) -> dict:
    truck = {
        "weight": round((EMPTY_TRUCK_LB + load_lb) / LB_PER_METRIC_TON, 1),
        "height": 4.11,  # metres: 13 ft 6 in
        "width": 2.59,  # 8 ft 6 in
        "length": 21.6,  # about 71 ft
        "use_ferry": 0,
        "country_crossing_penalty": 4 * 3600,  # do not cut through Canada or Mexico
    }
    response = service.request(
        "POST",
        "/route",
        json={
            "locations": locations,
            "costing": "truck",
            "costing_options": {"truck": truck},
            "alternates": alternates,
            "units": "miles",
        },
    )
    if not response.is_success:
        raise NoRouteFound(
            "No road open to a truck of this size and weight was found between these places."
        )
    return response.json()


def _read_trip(trip: dict) -> Route:
    path: list[Point] = []
    sections = []
    for leg in trip["legs"]:
        path += decode_polyline(leg["shape"])
        for step in leg["maneuvers"]:
            road = (step.get("street_names") or [""])[0]
            sections.append(truck_section(road, step["length"], step["time"] / 60))
    return Route(light_path(path), sections)
