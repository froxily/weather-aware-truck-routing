"""Plans a trip from start to finish. Every other module does one step of this."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.cache import caches
from tzfpy import get_tz

from .checkpoints import Checkpoint, Stretch, merge_stretches, place_checkpoints
from .corridor import corridor_width_miles, route_grid_step, side_points, snap
from .errors import InvalidTrip
from .geometry import Point, distance_miles
from .naming import name_routes
from .options import RouteOptions, find_options
from .providers.open_meteo import Forecast, fetch_forecasts, last_forecast_hour
from .providers.photon import Place
from .ranking import Recommendation, RouteSummary, explain, recommend, summarize
from .risk import Assessment, Weather, assess
from .route import Route
from .schedule import Schedule, build_schedule

SLIDER_HOURS = 48
LATE_DEPARTURE_GRACE = timedelta(hours=1)
ROUTE_LETTERS = "ABC"


@dataclass(frozen=True)
class TripRequest:
    origin: Place
    destination: Place
    departure_local: datetime  # wall clock time at the origin, without a time zone
    load_lb: float
    interval_miles: int
    rest_breaks: bool


@dataclass(frozen=True)
class CheckpointReport:
    checkpoint: Checkpoint
    timezone: str
    weather: Weather
    risk: Assessment


@dataclass(frozen=True)
class RouteReport:
    letter: str
    name: str
    route: Route
    schedule: Schedule
    checkpoints: list[CheckpointReport]
    stretches: list[Stretch]
    summary: RouteSummary


@dataclass(frozen=True)
class Heatmap:
    start: datetime  # the full hour at, or just before, departure
    hours: int
    width_miles: float
    forecasts: dict[Point, Forecast]


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    departure: datetime
    origin_timezone: str
    routes: list[RouteReport]
    recommendation: Recommendation
    reason: str
    heatmap: Heatmap
    notes: list[str]


def plan_trip(request: TripRequest) -> TripPlan:
    now = datetime.now(UTC)
    origin_timezone = timezone_at((request.origin.lat, request.origin.lon))
    departure = _departure_in_utc(request.departure_local, origin_timezone, now)

    options = _find_options(request)
    schedules = [
        build_schedule(departure, route.drive_minutes, request.rest_breaks)
        for route in options.routes
    ]
    checkpoints = [
        place_checkpoints(route, schedule, request.interval_miles)
        for route, schedule in zip(options.routes, schedules, strict=True)
    ]
    last_arrival = max(points[-1].arrival for points in checkpoints)
    _check_forecast_reaches(last_arrival, now)

    slider_end = min(departure + timedelta(hours=SLIDER_HOURS), last_forecast_hour(now))
    grid = route_grid_step(point.point for points in checkpoints for point in points)
    width = corridor_width_miles(options.routes)
    on_route = {snap(point.point, grid) for points in checkpoints for point in points}
    # One weather download serves both the checkpoints and the heatmap.
    places = sorted(on_route | set(side_points(options.routes, width)))
    with ThreadPoolExecutor(1) as pool:
        names = pool.submit(name_routes, options.routes)
        forecasts = fetch_forecasts(
            places,
            start=departure,
            end=max(last_arrival, slider_end) + timedelta(hours=1),
        )

    routes = [
        _report(letter, name, route, schedule, points, forecasts, grid, request.load_lb)
        for letter, name, route, schedule, points in zip(
            ROUTE_LETTERS, names.result(), options.routes, schedules, checkpoints, strict=False
        )
    ]
    summaries = [route.summary for route in routes]
    recommendation = recommend(summaries)
    slider_start = departure.replace(minute=0, second=0, microsecond=0)
    return TripPlan(
        request=request,
        departure=departure,
        origin_timezone=origin_timezone,
        routes=routes,
        recommendation=recommendation,
        reason=explain([f"Route {route.letter}" for route in routes], summaries, recommendation),
        heatmap=Heatmap(
            start=slider_start,
            hours=int((slider_end - slider_start) / timedelta(hours=1)),
            width_miles=width,
            forecasts=forecasts,
        ),
        notes=options.notes,
    )


def timezone_at(point: Point) -> str:
    return get_tz(point[1], point[0]) or "UTC"


def _departure_in_utc(local: datetime, timezone: str, now: datetime) -> datetime:
    departure = local.replace(tzinfo=ZoneInfo(timezone)).astimezone(UTC)
    if departure < now - LATE_DEPARTURE_GRACE:
        raise InvalidTrip("That departure time has passed. Choose a time from now on.")
    return departure


def _check_forecast_reaches(last_arrival: datetime, now: datetime) -> None:
    """Refuse the trip rather than guess: weather we cannot see is not safe weather."""
    limit = last_forecast_hour(now)
    if last_arrival > limit:
        raise InvalidTrip(
            f"Forecasts only reach {limit:%B} {limit.day}, and this trip would end after that. "
            "Choose an earlier departure."
        )


def _find_options(request: TripRequest) -> RouteOptions:
    start = (request.origin.lat, request.origin.lon)
    end = (request.destination.lat, request.destination.lon)
    if distance_miles(start, end) < 1:
        raise InvalidTrip("The origin and destination are the same place.")
    routes_cache = caches["routes"]
    key = f"options:{start}:{end}:{request.load_lb}".replace(" ", "")
    options = routes_cache.get(key)
    if options is None:
        options = find_options(start, end, request.load_lb)
        routes_cache.set(key, options)
    return options


def _report(
    letter: str,
    name: str,
    route: Route,
    schedule: Schedule,
    checkpoints: list[Checkpoint],
    forecasts: dict[Point, Forecast],
    grid: float,
    load_lb: float,
) -> RouteReport:
    reports = []
    for checkpoint in checkpoints:
        weather = forecasts[snap(checkpoint.point, grid)].at(checkpoint.arrival)
        reports.append(
            CheckpointReport(
                checkpoint, timezone_at(checkpoint.point), weather, assess(weather, load_lb)
            )
        )
    levels = [report.risk.level for report in reports]
    miles = [checkpoint.stretch_miles for checkpoint in checkpoints]
    return RouteReport(
        letter=letter,
        name=name,
        route=route,
        schedule=schedule,
        checkpoints=reports,
        stretches=merge_stretches(checkpoints, levels),
        summary=summarize(
            list(zip(levels, miles, strict=True)), route.drive_minutes + schedule.stopped_minutes
        ),
    )
