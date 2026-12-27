"""Place search from Photon (OpenStreetMap data), which is made for search-as-you-type."""

from dataclasses import dataclass

from django.core.cache import cache

from ..errors import ServiceUnavailable
from .http import Service

NORTH_AMERICA = "-168,14,-52,72"  # west, south, east, north
COUNTRIES = {"US", "CA", "MX"}
CACHE_SECONDS = 24 * 3600

service = Service("place search", "https://photon.komoot.io")


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float


def search_places(text: str, limit: int = 6) -> list[Place]:
    text = " ".join(text.lower().split())
    key = "places:" + text.encode().hex()
    places = cache.get(key)
    if places is None:
        response = service.request(
            "GET", "/api/", params={"q": text, "limit": 15, "lang": "en", "bbox": NORTH_AMERICA}
        )
        if not response.is_success:
            raise ServiceUnavailable("The place search is not answering. Please try again.")
        places = _read_places(response.json()["features"])
        cache.set(key, places, CACHE_SECONDS)
    return places[:limit]


def _read_places(features: list[dict]) -> list[Place]:
    places: dict[str, Place] = {}
    for feature in features:
        details = feature["properties"]
        if details.get("countrycode") in COUNTRIES:
            lon, lat = feature["geometry"]["coordinates"]
            label = _label(details)
            places.setdefault(label, Place(label, round(lat, 5), round(lon, 5)))
    return list(places.values())


def _label(details: dict) -> str:
    """For example "Denver, Colorado" or "1600 Main St, Kansas City, Missouri"."""
    street = " ".join(filter(None, [details.get("housenumber"), details.get("street")]))
    parts = [details.get("name"), street, details.get("city"), details.get("state")]
    if details.get("countrycode") != "US":
        parts.append(details.get("country"))
    return ", ".join(dict.fromkeys(part for part in parts if part))
