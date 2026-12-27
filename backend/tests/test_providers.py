import json

import httpx
import pytest
from rest_framework.test import APIClient

from trips.errors import NoRouteFound, ServiceUnavailable
from trips.providers import osrm, photon, valhalla

A, B = (38.5, -120.2), (43.252, -126.453)
SHAPE_5 = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


def valhalla_trip(miles, seconds):
    step = {"length": miles, "time": seconds, "street_names": ["Bypass Road", "I 80 West"]}
    return {"legs": [{"shape": SHAPE_5, "maneuvers": [step]}]}


def test_valhalla_sends_the_truck_and_reads_every_alternative(fake_http):
    requests = fake_http(
        lambda request: httpx.Response(
            200,
            json={
                "trip": valhalla_trip(100, 6000),
                "alternates": [{"trip": valhalla_trip(120, 7200)}],
            },
        )
    )
    routes = valhalla.find_routes(A, B, load_lb=45_000)
    assert [(r.miles, r.drive_minutes) for r in routes] == [(100, 100), (120, 120)]
    sent = json.loads(requests[0].content)
    assert sent["costing"] == "truck"
    assert sent["alternates"] == 2
    # 35,000 lb of truck plus a 45,000 lb load is 80,000 lb, or 36.3 metric tons.
    assert sent["costing_options"]["truck"]["weight"] == 36.3


def test_valhalla_detour_passes_through_a_main_road(fake_http):
    requests = fake_http(
        lambda request: httpx.Response(200, json={"trip": valhalla_trip(100, 6000)})
    )
    valhalla.find_detour(A, (41, -122), B, load_lb=0)
    middle = json.loads(requests[0].content)["locations"][1]
    assert middle["type"] == "through"
    assert middle["search_filter"] == {"min_road_class": "primary"}


def test_osrm_reads_miles_and_minutes(fake_http):
    step = {"distance": 160934.4, "duration": 6000, "ref": "I 80; US 6", "name": "Bypass"}
    fake_http(
        lambda request: httpx.Response(
            200, json={"routes": [{"geometry": SHAPE_5, "legs": [{"steps": [step]}]}]}
        )
    )
    route = osrm.find_routes(A, B, load_lb=0)[0]
    assert route.miles == pytest.approx(100)
    assert route.drive_minutes == 100
    assert route.sections[0].road == "I 80"


@pytest.mark.parametrize("engine", [valhalla, osrm])
def test_no_route_and_no_answer_are_different_errors(fake_http, engine):
    fake_http(lambda request: httpx.Response(400, json={"error": "No path"}))
    with pytest.raises(NoRouteFound):
        engine.find_routes(A, B, load_lb=0)
    fake_http(lambda request: httpx.Response(503))
    with pytest.raises(ServiceUnavailable):
        engine.find_routes(A, B, load_lb=0)


def place(name, country="US", **details):
    return {
        "properties": {"name": name, "countrycode": country, **details},
        "geometry": {"coordinates": [-104.984862, 39.7392364]},
    }


def test_place_search_labels_filters_and_caches(fake_http):
    features = [
        place("Denver", state="Colorado"),
        place("Denver", state="Colorado"),
        place("Denver", country="GB", state="England"),
        place(None, housenumber="10", street="Main St", city="Omaha", state="Nebraska"),
        place("Toronto", country="CA", state="Ontario", city="Toronto"),
    ]
    requests = fake_http(lambda request: httpx.Response(200, json={"features": features}))
    response = APIClient().get("/api/places/", {"q": "denver"})
    assert [p["label"] for p in response.json()] == [
        "Denver, Colorado",
        "10 Main St, Omaha, Nebraska",
        "Toronto, Ontario",
    ]
    assert response.json()[0]["timezone"] == "America/Denver"
    photon.search_places(" DENVER ")
    assert len(requests) == 1


def test_place_search_waits_for_two_letters():
    assert APIClient().get("/api/places/", {"q": "d"}).json() == []
