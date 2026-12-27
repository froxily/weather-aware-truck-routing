from datetime import UTC, datetime, timedelta

import httpx
import pytest

from trips.errors import ServiceUnavailable
from trips.providers.open_meteo import Forecast, fetch_forecasts, last_forecast_hour

TODAY = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
NOON = TODAY + timedelta(hours=12)


def answer_with(**overrides):
    """A fake Open-Meteo: calm weather, with some columns replaced."""

    def answer(request):
        query = request.url.params
        first = datetime.fromisoformat(query["start_hour"]).replace(tzinfo=UTC)
        last = datetime.fromisoformat(query["end_hour"]).replace(tzinfo=UTC)
        count = int((last - first) / timedelta(hours=1)) + 1
        hourly = {
            "time": [int(first.timestamp()) + 3600 * i for i in range(count)],
            "wind_speed_10m": [10.0] * count,
            "wind_gusts_10m": [15.0] * count,
            "rain": [0.0] * count,
            "showers": [0.0] * count,
            "snowfall": [0.0] * count,
        }
        hourly |= {name: [value] * count for name, value in overrides.items()}
        places = query["latitude"].split(",")
        body = [{"hourly": hourly} for _ in places]
        return httpx.Response(200, json=body if len(places) > 1 else body[0])

    return answer


def test_wind_is_blended_but_rain_belongs_to_the_hour_it_fell_in():
    forecast = Forecast(
        start=NOON.timestamp(),
        wind_mph=[10, 20, 30],
        gust_mph=[15, 25, 35],
        rain_in=[0.1, 0.2, 0.3],
        snow_in=[0, 1, 2],
    )
    weather = forecast.at(NOON + timedelta(minutes=15))
    assert weather.wind_mph == 12.5
    assert weather.rain_in_hr == 0.2  # the value stamped 13:00 covers 12:00 to 13:00
    assert weather.snow_in_hr == 1
    assert weather.gust_mph == 25

    on_the_hour = forecast.at(NOON + timedelta(hours=1))
    assert (on_the_hour.wind_mph, on_the_hour.rain_in_hr) == (20, 0.2)


def test_a_time_outside_the_forecast_is_an_error_not_calm_weather():
    forecast = Forecast(NOON.timestamp(), [10, 10], [10, 10], [0, 0], [0, 0])
    for moment in (NOON - timedelta(minutes=30), NOON + timedelta(minutes=61)):
        with pytest.raises(ServiceUnavailable):
            forecast.at(moment)


def test_asks_for_the_units_in_the_brief(fake_http):
    requests = fake_http(answer_with())
    fetch_forecasts([(40.0, -90.0)], NOON, NOON)
    query = requests[0].url.params
    assert query["wind_speed_unit"] == "mph"
    assert query["precipitation_unit"] == "inch"
    assert query["timezone"] == "GMT"
    assert query["start_hour"].endswith("T00:00")
    assert query["end_hour"].endswith("T23:00")


def test_showers_count_as_rain(fake_http):
    fake_http(answer_with(rain=0.1, showers=0.2))
    forecasts = fetch_forecasts([(40.0, -90.0)], NOON, NOON)
    assert forecasts[(40.0, -90.0)].at(NOON).rain_in_hr == 0.3


def test_a_gap_in_the_forecast_is_an_error_not_calm_weather(fake_http):
    fake_http(answer_with(wind_speed_10m=None))
    with pytest.raises(ServiceUnavailable, match="gap"):
        fetch_forecasts([(40.0, -90.0)], NOON, NOON)


def test_places_are_sent_in_groups_and_then_cached(fake_http):
    requests = fake_http(answer_with())
    places = [(30 + i / 10, -90.0) for i in range(150)]
    assert set(fetch_forecasts(places, NOON, NOON)) == set(places)
    assert len(requests) == 2
    fetch_forecasts(places[:40], NOON, NOON)
    assert len(requests) == 2


def test_waits_its_turn_when_the_minute_limit_is_reached(fake_http, monkeypatch):
    waits = []
    monkeypatch.setattr("trips.providers.http.time.sleep", waits.append)
    good, busy = answer_with(), httpx.Response(429, headers={"Retry-After": "28"})
    requests = fake_http(lambda r: good(r) if len(requests) > 1 else busy)
    assert fetch_forecasts([(40.0, -90.0)], NOON, NOON)
    assert 28 in waits


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "7200"}])
def test_a_long_limit_becomes_a_clear_message(fake_http, headers):
    requests = fake_http(lambda request: httpx.Response(429, headers=headers))
    with pytest.raises(ServiceUnavailable, match="reached its limit"):
        fetch_forecasts([(40.0, -90.0)], NOON, NOON)
    assert len(requests) == 1


def test_a_dropped_request_is_tried_again(fake_http):
    good = answer_with()
    requests = fake_http(lambda r: good(r) if len(requests) > 1 else httpx.Response(502))
    fetch_forecasts([(40.0, -90.0)], NOON, NOON)
    assert len(requests) == 2


def test_forecast_reach():
    now = datetime(2026, 12, 27, 6, 30, tzinfo=UTC)
    assert last_forecast_hour(now) == datetime(2027, 1, 11, 23, tzinfo=UTC)
