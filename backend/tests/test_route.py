from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import make_route
from trips.checkpoints import merge_stretches, place_checkpoints
from trips.geometry import decode_polyline, distance_miles, simplify
from trips.risk import RiskLevel as R
from trips.route import RoadSection, Route, truck_section
from trips.schedule import build_schedule

DEPARTURE = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)
WEST = [(40.0, -90.0), (40.0, -95.0)]


def checkpoints_for(route, interval, rest_breaks=False):
    schedule = build_schedule(DEPARTURE, route.drive_minutes, rest_breaks)
    return place_checkpoints(route, schedule, interval)


def test_checkpoints_sit_at_every_interval_and_at_both_ends():
    route = Route(WEST, [RoadSection("I 80", 110, 110)])
    assert [c.mile for c in checkpoints_for(route, 25)] == [0, 25, 50, 75, 100, 110]
    assert [c.mile for c in checkpoints_for(route, 50)] == [0, 50, 100, 110]
    assert len(checkpoints_for(route, 10)) == 12


def test_no_double_checkpoint_when_the_interval_fits_exactly():
    route = Route(WEST, [RoadSection("I 80", 100, 100)])
    assert [c.mile for c in checkpoints_for(route, 50)] == [0, 50, 100]


def test_a_trip_shorter_than_the_interval_has_both_ends():
    route = Route(WEST, [RoadSection("I 80", 12, 15)])
    assert [c.mile for c in checkpoints_for(route, 50)] == [0, 12]


def test_arrival_uses_the_speed_of_each_road():
    slow_then_fast = [RoadSection("Main St", 30, 60), RoadSection("I 80", 60, 60)]
    route = Route(WEST, slow_then_fast)
    arrivals = {c.mile: c.arrival - DEPARTURE for c in checkpoints_for(route, 10)}
    assert arrivals[10] == timedelta(minutes=20)  # at 30 mph
    assert arrivals[30] == timedelta(minutes=60)
    assert arrivals[60] == timedelta(minutes=90)  # at 60 mph
    assert arrivals[90] == timedelta(minutes=120)


def test_a_truck_never_beats_its_speed_limiter():
    assert truck_section("I 80", miles=65, minutes=50).minutes == 60
    assert truck_section("Main St", miles=10, minutes=20).minutes == 20


def test_arrival_after_a_rest_includes_the_rest():
    route = Route(WEST, [RoadSection("I 80", 720, 720)])  # 12 hours at 60 mph
    last = checkpoints_for(route, 50, rest_breaks=True)[-1]
    assert last.arrival - DEPARTURE == timedelta(hours=12 + 10.5)


def test_stretches_cover_the_whole_route_once():
    route = Route(WEST, [RoadSection("I 80", 263, 263)])
    checkpoints = checkpoints_for(route, 25)
    assert checkpoints[0].from_mile == 0
    assert checkpoints[-1].to_mile == 263
    assert sum(c.stretch_miles for c in checkpoints) == pytest.approx(263)


def test_neighbouring_stretches_with_one_level_are_joined():
    route = Route(WEST, [RoadSection("I 80", 100, 100)])
    checkpoints = checkpoints_for(route, 25)
    merged = merge_stretches(checkpoints, [R.LOW, R.LOW, R.HIGH, R.LOW, R.LOW])
    assert [(s.level, s.from_mile, s.to_mile) for s in merged] == [
        (R.LOW, 0, 37.5),
        (R.HIGH, 37.5, 62.5),
        (R.LOW, 62.5, 100),
    ]


def test_points_along_the_route():
    route = make_route(WEST)
    assert route.point_at(0) == WEST[0]
    assert route.point_at(route.miles) == WEST[-1]
    assert route.point_at(route.miles / 2) == pytest.approx((40.0, -92.5))
    assert route.path_between(0, route.miles) == WEST


def test_known_distance():
    chicago, denver = (41.8781, -87.6298), (39.7392, -104.9903)
    assert distance_miles(chicago, denver) == pytest.approx(920, abs=5)


def test_simplify_keeps_corners_and_drops_straight_points():
    path = [(40.0, -90.0), (40.0, -90.5), (40.0, -91.0), (41.0, -91.0)]
    assert simplify(path, 0.1) == [path[0], path[2], path[3]]


def test_decode_polyline():
    # The worked example from Google's description of the format.
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5) == [
        (38.5, -120.2),
        (40.7, -120.95),
        (43.252, -126.453),
    ]
