"""Checks what comes in and shapes what goes out."""

from datetime import timedelta

from rest_framework import serializers

from ..planner import Heatmap, RouteReport, TripPlan, TripRequest
from ..providers.photon import Place
from ..risk import RAIN_IN_HR, SNOW_IN_HR, WIND_MPH, RiskLevel, risk_score, score

MAX_LOAD_LB = 80_000
INTERVALS = (10, 25, 50)
TRACK_STEP_MINUTES = 15


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class LocalDateTimeField(serializers.DateTimeField):
    """A wall clock time. The server works out the time zone from the origin."""

    def enforce_timezone(self, value):
        if value.tzinfo is not None:
            raise serializers.ValidationError("Send the local time without a time zone.")
        return value


class TripRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = LocalDateTimeField(error_messages={"invalid": "Enter a date and time."})
    load_lb = serializers.FloatField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "invalid": "Enter the load weight in pounds.",
            "min_value": "The load weight cannot be negative.",
            "max_value": f"Enter a load of {MAX_LOAD_LB:,} lb or less.",
        },
    )
    interval_miles = serializers.ChoiceField(choices=INTERVALS, default=25)
    rest_breaks = serializers.BooleanField(default=True)

    def to_trip(self) -> TripRequest:
        data = self.validated_data
        return TripRequest(
            origin=Place(**data["origin"]),
            destination=Place(**data["destination"]),
            departure_local=data["departure"],
            load_lb=data["load_lb"],
            interval_miles=data["interval_miles"],
            rest_breaks=data["rest_breaks"],
        )


def plan_to_json(plan: TripPlan) -> dict:
    result = plan.recommendation
    letters = [route.letter for route in plan.routes]
    return {
        "origin": plan.request.origin.label,
        "destination": plan.request.destination.label,
        "departure": plan.departure.isoformat(),
        "origin_timezone": plan.origin_timezone,
        "load_lb": plan.request.load_lb,
        "recommendation": {
            "route": None if result.route is None else letters[result.route],
            "order": [letters[i] for i in result.order],
            "reason": plan.reason,
        },
        "routes": [_route_to_json(route, plan) for route in plan.routes],
        "heatmap": _heatmap_to_json(plan.heatmap, plan.request.load_lb),
        "rules": {
            "wind": WIND_MPH.starts,
            "rain": RAIN_IN_HR.starts,
            "snow": SNOW_IN_HR.starts,
        },
        "notes": plan.notes,
    }


def _route_to_json(report: RouteReport, plan: TripPlan) -> dict:
    route, schedule, summary = report.route, report.schedule, report.summary
    last = report.checkpoints[-1]
    return {
        "id": report.letter,
        "name": report.name,
        "miles": round(route.miles, 1),
        "drive_minutes": round(route.drive_minutes),
        "rest_minutes": schedule.stopped_minutes,
        "travel_minutes": summary.travel_minutes,
        "arrival": last.checkpoint.arrival.isoformat(),
        "arrival_timezone": last.timezone,
        "average_risk": summary.average_risk,
        "worst_level": max(c.risk.level for c in report.checkpoints),
        "can_travel": summary.can_travel,
        "miles_by_level": [summary.miles_by_level[level] for level in RiskLevel],
        "checkpoints": [_checkpoint_to_json(c) for c in report.checkpoints],
        "stretches": [
            {
                "level": stretch.level,
                "path": [
                    _lon_lat(p) for p in route.path_between(stretch.from_mile, stretch.to_mile)
                ],
            }
            for stretch in report.stretches
        ],
        "stops": [
            {
                "kind": stop.kind,
                "minutes": stop.minutes,
                "mile": round(route.mile_at(stop.after_drive_minutes), 1),
                "at": _lon_lat(route.point_at(route.mile_at(stop.after_drive_minutes))),
                "start": schedule.arrival(stop.after_drive_minutes).isoformat(),
            }
            for stop in schedule.stops
        ],
        "track": _track(report, plan.heatmap, plan),
    }


def _checkpoint_to_json(report) -> dict:
    return {
        "mile": round(report.checkpoint.mile, 1),
        "at": _lon_lat(report.checkpoint.point),
        "arrival": report.checkpoint.arrival.isoformat(),
        "timezone": report.timezone,
        "wind_mph": round(report.weather.wind_mph, 1),
        "gust_mph": round(report.weather.gust_mph, 1),
        "rain_in_hr": round(report.weather.rain_in_hr, 3),
        "snow_in_hr": round(report.weather.snow_in_hr, 2),
        "level": report.risk.level,
        "causes": report.risk.causes,
        "raised_by_load": report.risk.raised_by_load,
    }


def _track(report: RouteReport, heatmap: Heatmap, plan: TripPlan) -> list[list[float]]:
    """Where the truck is at every step of the forecast slider."""
    late_start = (plan.departure - heatmap.start) / timedelta(minutes=1)
    points = []
    for minute in range(0, heatmap.hours * 60 + 1, TRACK_STEP_MINUTES):
        driven = report.schedule.drive_minutes_at(max(0.0, minute - late_start))
        points.append(_lon_lat(report.route.point_at(report.route.mile_at(driven))))
    return points


def _heatmap_to_json(heatmap: Heatmap, load_lb: float) -> dict:
    """Scores from 0 to 4.99 for each layer: one list per hour, in the order of `sites`.

    Scores rather than raw weather keep the risk rules in one place, on the server.
    """
    hours = [heatmap.start + timedelta(hours=h) for h in range(heatmap.hours + 1)]
    frames = [[forecast.at(hour) for forecast in heatmap.forecasts.values()] for hour in hours]
    layers = {
        "risk": lambda w: risk_score(w, load_lb),
        "wind": lambda w: score(w.wind_mph, WIND_MPH),
        "rain": lambda w: score(w.rain_in_hr, RAIN_IN_HR),
        "snow": lambda w: score(w.snow_in_hr, SNOW_IN_HR),
    }
    return {
        "start": heatmap.start.isoformat(),
        "hours": heatmap.hours,
        "width_miles": round(heatmap.width_miles, 1),
        "sites": [_lon_lat(place) for place in heatmap.forecasts],
        "layers": {
            name: [[_two_decimals(to_score(w)) for w in frame] for frame in frames]
            for name, to_score in layers.items()
        },
    }


def _two_decimals(value: float) -> float:
    """Cut, not round, so 0.999 (Low) never becomes 1.0 (Moderate)."""
    return int(value * 100) / 100


def _lon_lat(point) -> list[float]:
    """The map library wants longitude first."""
    return [round(point[1], 5), round(point[0], 5)]
