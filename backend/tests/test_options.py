from types import SimpleNamespace

import pytest

from tests.conftest import make_route
from trips import options
from trips.errors import NoRouteFound, ServiceUnavailable
from trips.options import choose_different, find_options, overlap

START, END = (40.0, -90.0), (40.0, -95.0)


def through(lat, mph=60):
    """A route from START to END that bends through the given latitude halfway."""
    return make_route([START, (lat, -92.5), END], mph)


DIRECT = through(40.0)


def engine(first, detour):
    calls = []

    def find_detour(start, via, end, load_lb):
        calls.append(via)
        return detour(via)

    return SimpleNamespace(
        find_routes=lambda start, end, load_lb: first(), find_detour=find_detour, calls=calls
    )


def use(monkeypatch, truck, backup=None):
    monkeypatch.setattr(options, "valhalla", truck)
    monkeypatch.setattr(options, "osrm", backup)


def test_three_different_alternatives_need_no_detour(monkeypatch):
    truck = engine(lambda: [DIRECT, through(41), through(39)], detour=None)
    use(monkeypatch, truck)
    found = find_options(START, END, 40_000)
    assert len(found.routes) == 3
    assert truck.calls == []


def test_one_route_is_filled_up_to_three_with_a_detour_on_each_side(monkeypatch):
    truck = engine(lambda: [DIRECT], detour=lambda via: through(via[0]))
    use(monkeypatch, truck)
    found = find_options(START, END, 40_000)
    assert len(found.routes) == 3
    assert found.notes == []
    south, north = sorted(truck.calls)
    assert north[0] > 40 > south[0]
    assert north[1] == pytest.approx(-92.5, abs=0.01)


def test_near_copies_do_not_count_as_options(monkeypatch):
    copies = [DIRECT, through(40.001), through(40.002)]
    use(monkeypatch, engine(lambda: copies, detour=lambda via: through(via[0])))
    routes = find_options(START, END, 40_000).routes
    assert len(routes) == 3
    assert all(overlap(a, b) < 0.8 for a in routes for b in routes if a is not b)


def test_routes_come_back_fastest_first():
    slow, fast = through(41, mph=50), through(39, mph=70)
    assert choose_different([slow, DIRECT, fast])[0] is fast


def test_a_route_on_new_roads_beats_a_slightly_faster_near_copy():
    mostly_the_same = through(40.03, mph=59)
    new_road = through(41, mph=58)
    chosen = choose_different([DIRECT, mostly_the_same, new_road, through(39, mph=57)])
    assert mostly_the_same not in chosen
    assert new_road in chosen


def test_a_very_slow_detour_is_left_out():
    assert choose_different([DIRECT, through(41, mph=30)]) == [DIRECT]


def test_a_failed_detour_tries_farther_out(monkeypatch):
    def only_far_ones(via):
        if abs(via[0] - 40) < 0.6:
            raise NoRouteFound("in the sea")
        return through(via[0], mph=70)

    truck = engine(lambda: [DIRECT], detour=only_far_ones)
    use(monkeypatch, truck)
    assert len(find_options(START, END, 40_000).routes) == 3
    assert len(truck.calls) == 4


def test_says_so_when_there_really_are_not_three_roads(monkeypatch):
    use(monkeypatch, engine(lambda: [DIRECT], detour=lambda via: DIRECT))
    found = find_options(START, END, 40_000)
    assert len(found.routes) == 1
    assert "Only 1 different route could be found" in found.notes[0]


def test_backup_router_is_used_when_the_truck_router_is_down(monkeypatch):
    def down():
        raise ServiceUnavailable("down")

    backup = engine(lambda: [DIRECT, through(41), through(39)], detour=None)
    use(monkeypatch, engine(down, detour=None), backup)
    found = find_options(START, END, 40_000)
    assert len(found.routes) == 3
    assert "not answering" in found.notes[0]


def test_backup_router_is_used_for_very_long_trips(monkeypatch):
    backup = engine(lambda: [DIRECT, through(41), through(39)], detour=None)
    use(monkeypatch, None, backup)
    found = find_options((40.7, -74.0), (34.0, -118.2), 40_000)
    assert "longer than" in found.notes[0]


def test_overlap():
    assert overlap(DIRECT, DIRECT) == 1
    assert overlap(DIRECT, through(41)) < 0.1
