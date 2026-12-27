from itertools import pairwise

import httpx
import pytest
from django.core.cache import caches

from trips.geometry import distance_miles
from trips.providers import http, open_meteo, osrm, photon, valhalla
from trips.route import RoadSection, Route


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    """No test may reach the network, wait for a rate limit or see an old cache."""

    def refuse(request):
        raise AssertionError(f"Unexpected call to {request.url}")

    monkeypatch.setattr(http, "_client", httpx.Client(transport=httpx.MockTransport(refuse)))
    for module in (valhalla, osrm, open_meteo, photon):
        monkeypatch.setattr(module.service, "_gap", 0)
    for name in ("default", "routes"):
        caches[name].clear()


@pytest.fixture
def fake_http(monkeypatch):
    """Answer outside requests with a function. Returns the list of requests made."""

    def install(answer):
        requests = []

        def handler(request):
            requests.append(request)
            return answer(request)

        monkeypatch.setattr(http, "_client", httpx.Client(transport=httpx.MockTransport(handler)))
        return requests

    return install


def make_route(path, mph=60, road="I 80"):
    """A route along the given points at one steady speed."""
    miles = sum(distance_miles(a, b) for a, b in pairwise(path))
    return Route(path, [RoadSection(road, miles, miles / mph * 60)])
