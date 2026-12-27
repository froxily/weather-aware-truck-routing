"""The whole trip plan through the API, with fake routing and weather servers."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from tests.conftest import make_route
from trips import planner
from trips.options import RouteOptions
from trips.providers.open_meteo import Forecast

DENVER = {"label": "Denver, Colorado", "lat": 39.74, "lon": -104.98}
OMAHA = {"label": "Omaha, Nebraska", "lat": 41.26, "lon": -95.93}
NORTH, MIDDLE, SOUTH = 42.5, 40.6, 38.8


def bend(lat, mph):
    return make_route([(39.74, -104.98), (lat, -100.5), (41.26, -95.93)], mph)


@pytest.fixture
def world(monkeypatch):
    """Three routes, and weather that depends on where and when you ask."""
    state = {"wind": lambda place, hour: 5.0, "route_calls": 0}

    def find_options(start, end, load_lb):
        state["route_calls"] += 1
        return RouteOptions([bend(MIDDLE, 65), bend(SOUTH, 60), bend(NORTH, 60)], [])

    def fetch_forecasts(places, start, end):
        first = start.replace(hour=0, minute=0, second=0, microsecond=0)
        hours = range(24 * 6)
        return {
            place: Forecast(
                start=first.timestamp(),
                wind_mph=[state["wind"](place, first + timedelta(hours=h)) for h in hours],
                gust_mph=[0.0] * len(hours),
                rain_in=[0.0] * len(hours),
                snow_in=[0.0] * len(hours),
            )
            for place in places
        }

    monkeypatch.setattr(planner, "find_options", find_options)
    monkeypatch.setattr(planner, "fetch_forecasts", fetch_forecasts)
    monkeypatch.setattr(planner, "name_routes", lambda routes: ["I-80"] * len(routes))
    monkeypatch.setattr("rest_framework.throttling.ScopedRateThrottle.allow_request", _allow)
    return state


def _allow(self, request, view):
    return True


def tomorrow_8am():
    return (datetime.now(ZoneInfo("America/Denver")) + timedelta(days=1)).strftime("%Y-%m-%dT08:00")


def send(**changes):
    trip = {
        "origin": DENVER,
        "destination": OMAHA,
        "departure": tomorrow_8am(),
        "load_lb": 42_000,
        "interval_miles": 25,
        "rest_breaks": True,
    }
    return APIClient().post("/api/plan/", trip | changes, format="json")


def test_calm_weather_recommends_the_fastest_route(world):
    plan = send().json()
    assert [route["id"] for route in plan["routes"]] == ["A", "B", "C"]
    assert plan["recommendation"]["route"] == "A"
    assert "shorter trip wins" in plan["recommendation"]["reason"]


def test_severe_wind_on_the_fast_route_moves_the_recommendation(world):
    world["wind"] = lambda place, hour: 40.0 if 40.4 < place[0] < 40.8 else 5.0
    plan = send().json()
    fast = plan["routes"][0]
    assert fast["miles_by_level"][3] > 0  # 40 mph is Severe with 42,000 lb
    assert plan["recommendation"]["route"] != "A"
    assert "Severe" in plan["recommendation"]["reason"]
    windy = next(c for c in fast["checkpoints"] if c["level"] == 3)
    assert windy["causes"] == ["wind"]
    assert windy["raised_by_load"]


def test_load_weight_changes_the_risk(world):
    world["wind"] = lambda place, hour: 40.0
    assert send(load_lb=40_000).json()["routes"][0]["worst_level"] == 2
    assert send(load_lb=40_001).json()["routes"][0]["worst_level"] == 3


def test_no_route_is_recommended_when_all_are_closed(world):
    world["wind"] = lambda place, hour: 60.0
    plan = send().json()
    assert plan["recommendation"]["route"] is None
    assert len(plan["recommendation"]["order"]) == 3
    assert "Do not leave yet" in plan["recommendation"]["reason"]


def test_weather_is_read_at_the_arrival_time_not_the_departure_time(world):
    departure = datetime.fromisoformat(tomorrow_8am()).replace(tzinfo=ZoneInfo("America/Denver"))
    storm_from = departure + timedelta(hours=4)
    world["wind"] = lambda place, hour: 50.0 if hour >= storm_from else 5.0
    checkpoints = send(load_lb=10_000).json()["routes"][0]["checkpoints"]
    for checkpoint in checkpoints:
        arrival = datetime.fromisoformat(checkpoint["arrival"])
        if arrival >= storm_from:
            assert checkpoint["level"] == 3
        elif arrival <= storm_from - timedelta(hours=1):
            assert checkpoint["level"] == 0
    assert {c["level"] for c in checkpoints} >= {0, 3}


def test_departure_is_read_in_the_time_zone_of_the_origin(world):
    plan = send().json()
    departure = datetime.fromisoformat(plan["departure"])
    assert plan["origin_timezone"] == "America/Denver"
    assert departure.astimezone(ZoneInfo("America/Denver")).hour == 8
    assert plan["routes"][0]["arrival_timezone"] == "America/Chicago"


def test_heatmap_covers_48_hours_and_every_place(world):
    heatmap = send().json()["heatmap"]
    assert heatmap["hours"] == 48
    for layer in ("risk", "wind", "rain", "snow"):
        frames = heatmap["layers"][layer]
        assert len(frames) == 49
        assert all(len(frame) == len(heatmap["sites"]) for frame in frames)


def test_heatmap_shows_the_same_level_as_the_rules(world):
    world["wind"] = lambda place, hour: 40.0
    layers = send(load_lb=45_000).json()["heatmap"]["layers"]
    assert int(layers["risk"][0][0]) == 3  # raised to Severe by the load
    assert int(layers["wind"][0][0]) == 2  # the wind alone is High
    assert layers["rain"][0][0] == 0


def test_truck_track_follows_the_slider(world):
    route = send().json()["routes"][0]
    assert len(route["track"]) == 48 * 4 + 1
    assert route["track"][0] == route["checkpoints"][0]["at"]
    assert route["track"][-1] == route["checkpoints"][-1]["at"]


def test_changing_only_the_interval_reuses_the_routes(world):
    send(interval_miles=10)
    send(interval_miles=50)
    assert world["route_calls"] == 1


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"load_lb": -1}, "load_lb"),
        ({"load_lb": 80_001}, "load_lb"),
        ({"load_lb": None}, "load_lb"),
        ({"interval_miles": 30}, "interval_miles"),
        ({"departure": "tomorrow"}, "departure"),
        ({"departure": "2026-12-28T08:00Z"}, "departure"),
        ({"origin": {"label": "x", "lat": 95, "lon": 0}}, "origin"),
    ],
)
def test_bad_input_names_the_field(world, changes, field):
    response = send(**changes)
    assert response.status_code == 400
    assert field in response.json()["fields"]


def test_past_departure_is_refused(world):
    response = send(departure="2020-01-01T08:00")
    assert response.status_code == 400
    assert "has passed" in response.json()["message"]


def test_departure_beyond_the_forecast_is_refused(world):
    late = (datetime.now(UTC) + timedelta(days=16)).strftime("%Y-%m-%dT08:00")
    response = send(departure=late)
    assert response.status_code == 400
    assert "Forecasts only reach" in response.json()["message"]


def test_slider_is_shorter_near_the_end_of_the_forecast(world):
    late = (datetime.now(UTC) + timedelta(days=14)).strftime("%Y-%m-%dT08:00")
    plan = send(departure=late).json()
    assert 24 <= plan["heatmap"]["hours"] < 48


def test_same_origin_and_destination_is_refused(world):
    assert "same place" in send(destination=DENVER).json()["message"]
