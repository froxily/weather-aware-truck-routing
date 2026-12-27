from collections import Counter

import httpx

from trips.naming import main_roads, name_routes, road_label, tell_apart
from trips.route import RoadSection, Route

PATH = [(40.0, -90.0), (40.0, -91.0)]


def test_road_label():
    assert road_label(["I 45 South"]) == "I-45"
    assert road_label(["Bypass Road", "US 175 East"]) == "US-175"
    assert road_label(["Lake Shore Drive"]) == "Lake Shore Drive"
    assert road_label([]) == ""


def test_named_after_the_one_or_two_longest_roads():
    assert main_roads(Counter({"I-95": 60, "I-495": 30, "Main St": 10})) == "I-95 and I-495"
    assert main_roads(Counter({"I-95": 90, "Main St": 10})) == "I-95"
    assert main_roads(Counter({"": 100})) == "Local roads"


def test_routes_with_the_same_main_road_get_one_more_road():
    use = [Counter({"I-95": 60, "I-495": 9}), Counter({"I-95": 50, "NH-101": 8}), Counter()]
    assert tell_apart(["I-95", "I-95", "I-91"], use) == [
        "I-95 via I-495",
        "I-95 via NH-101",
        "I-91",
    ]
    assert tell_apart(["I-95", "I-91"], use[:2]) == ["I-95", "I-91"]


def test_names_come_from_the_road_at_each_point_not_from_the_instructions(fake_http):
    route = Route(PATH, [RoadSection("I 278 East", 53, 60)])

    def answer(request):
        road = {"edges": [{"edge_info": {"names": ["I 95 North", "New England Thruway"]}}]}
        return httpx.Response(200, json=[road] * 41)

    requests = fake_http(answer)
    assert name_routes([route]) == ["I-95"]
    assert name_routes([route]) == ["I-95"]
    assert len(requests) == 1  # the second answer came from the cache


def test_falls_back_to_the_instructions_when_the_lookup_fails(fake_http):
    fake_http(lambda request: httpx.Response(503))
    sections = [RoadSection("I 45 South", 60, 60), RoadSection("TX 19", 40, 50)]
    route = Route(PATH, [*sections, RoadSection("I 45", 20, 20)])
    assert name_routes([route]) == ["I-45 and TX-19"]
