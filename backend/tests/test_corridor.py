import pytest

from tests.conftest import make_route
from trips.corridor import (
    MAX_ROUTE_SITES,
    MAX_SIDE_SITES,
    corridor_width_miles,
    route_grid_step,
    side_points,
    snap,
)
from trips.geometry import distance_miles

CROSS_COUNTRY = [
    make_route([(40.7, -74.0), (lat, -96.0), (34.0, -118.2)]) for lat in (36.0, 40.0, 44.0)
]


def test_short_trips_read_weather_at_the_checkpoint_itself():
    route = make_route([(32.8, -96.8), (29.8, -95.4)])
    points = route.sample(10)
    step = route_grid_step(points)
    assert step == 0.05
    assert all(distance_miles(point, snap(point, step)) < 2.5 for point in points)


def test_long_trips_stay_within_the_free_weather_limit():
    points = [point for route in CROSS_COUNTRY for point in route.sample(10)]
    step = route_grid_step(points)
    assert step > 0.05
    assert len({snap(point, step) for point in points}) <= MAX_ROUTE_SITES

    sides = side_points(CROSS_COUNTRY, corridor_width_miles(CROSS_COUNTRY))
    assert len(sides) <= MAX_SIDE_SITES + 2 * len(CROSS_COUNTRY)
    assert len(sides) + MAX_ROUTE_SITES < 600


def test_side_points_sit_on_both_sides_at_the_corridor_width():
    route = make_route([(40.0, -90.0), (40.0, -95.0)])
    lats = {lat for lat, _ in side_points([route], 20)}
    assert max(lats) == pytest.approx(40 + 20 / 69, abs=0.06)
    assert min(lats) == pytest.approx(40 - 20 / 69, abs=0.06)


def test_corridor_width_has_limits():
    assert corridor_width_miles([make_route([(40.0, -90.0), (40.0, -90.5)])]) == 12
    assert corridor_width_miles(CROSS_COUNTRY) == 80
