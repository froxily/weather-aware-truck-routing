"""Hourly forecasts from Open-Meteo.

Open-Meteo is free without a key for non-commercial use. It counts every
location as one call and allows 600 calls a minute, so callers should ask for as
few places as they can. Answers are cached for an hour.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from itertools import batched
from math import floor

from django.core.cache import cache

from ..errors import ServiceUnavailable
from ..geometry import Point
from ..risk import Weather
from .http import Service

FORECAST_DAYS = 16  # counting today
PLACES_PER_REQUEST = 100
CACHE_SECONDS = 60 * 60
HOUR = 3600

service = Service("weather", "https://api.open-meteo.com")


@dataclass(frozen=True)
class Forecast:
    """Hour by hour weather for one place. Index 0 is the hour at `start`."""

    start: float  # Unix time
    wind_mph: list[float]
    gust_mph: list[float]
    rain_in: list[float]
    snow_in: list[float]

    def at(self, moment: datetime) -> Weather:
        """Weather at an exact time.

        Wind is a reading taken on the hour, so it is blended between the two
        hours around the moment. Gusts, rain and snow cover the hour that ends at
        their timestamp, so 14:20 belongs to the 15:00 value.
        """
        hours = (moment.timestamp() - self.start) / HOUR
        before = floor(hours)
        share = hours - before
        covering = before + (1 if share > 0 else 0)
        if before < 0 or covering >= len(self.wind_mph):
            raise ServiceUnavailable("The forecast does not cover this whole trip.")
        wind = self.wind_mph[before] * (1 - share) + self.wind_mph[covering] * share
        return Weather(
            wind_mph=wind,
            gust_mph=self.gust_mph[covering],
            rain_in_hr=self.rain_in[covering],
            snow_in_hr=self.snow_in[covering],
        )


def last_forecast_hour(now: datetime) -> datetime:
    last_day = now.astimezone(UTC).date() + timedelta(days=FORECAST_DAYS - 1)
    return datetime.combine(last_day, time(23), UTC)


def fetch_forecasts(places: list[Point], start: datetime, end: datetime) -> dict[Point, Forecast]:
    """Forecasts for every place, covering whole UTC days from start to end."""
    first = datetime.combine(start.astimezone(UTC).date(), time(0), UTC)
    last = min(
        datetime.combine(end.astimezone(UTC).date(), time(23), UTC),
        last_forecast_hour(datetime.now(UTC)),
    )
    keys = {f"forecast:{lat}:{lon}:{first:%Y%m%d}:{last:%Y%m%d}": (lat, lon) for lat, lon in places}
    cached = cache.get_many(keys)
    found = {keys[key]: forecast for key, forecast in cached.items()}
    missing = [place for place in keys.values() if place not in found]
    if missing:
        batches = list(batched(missing, PLACES_PER_REQUEST))
        with ThreadPoolExecutor(4) as pool:
            for answer in pool.map(lambda batch: _fetch(batch, first, last), batches):
                found |= answer
        new = {key: found[place] for key, place in keys.items() if key not in cached}
        cache.set_many(new, CACHE_SECONDS)
    return found


def _fetch(places: tuple[Point, ...], first: datetime, last: datetime) -> dict[Point, Forecast]:
    response = service.request(
        "GET",
        "/v1/forecast",
        params={
            "latitude": ",".join(str(lat) for lat, _ in places),
            "longitude": ",".join(str(lon) for _, lon in places),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_hour": f"{first:%Y-%m-%dT%H:%M}",
            "end_hour": f"{last:%Y-%m-%dT%H:%M}",
        },
    )
    if not response.is_success:
        raise ServiceUnavailable("The weather service could not answer for this trip.")
    answers = response.json()
    if isinstance(answers, dict):  # a single place comes back without a list
        answers = [answers]
    return {
        place: _read_forecast(answer["hourly"])
        for place, answer in zip(places, answers, strict=True)
    }


def _read_forecast(hourly: dict) -> Forecast:
    columns = [
        hourly[name] for name in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
    ]
    if any(value is None for column in columns for value in column):
        # A gap must never look like calm weather, so there is no safe answer to give.
        raise ServiceUnavailable("The weather service has a gap in its forecast for this trip.")
    wind, gust, rain, showers, snow = columns
    return Forecast(
        start=hourly["time"][0],
        wind_mph=wind,
        gust_mph=gust,
        # Open-Meteo splits liquid rain into steady rain and showers.
        rain_in=[round(a + b, 3) for a, b in zip(rain, showers, strict=True)],
        snow_in=snow,
    )
