"""Weather risk rules from the brief: the threshold table plus the load rules.

The table leaves some edges open, so one rule settles all of them:

* A level starts exactly at its lower number. Rain of 0.25 in/hr is High, not
  Moderate, and wind of 34.9 mph is still Moderate because High starts at 35.
* No Travel follows the table's own signs: wind counts from 55 mph (">=55"),
  rain and snow only above 1.00 and 3.0 in/hr (">").
"""

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Thresholds:
    """The value where each level above Low starts."""

    moderate: float
    high: float
    severe: float
    no_travel: float
    no_travel_includes_edge: bool

    @property
    def starts(self) -> tuple[float, float, float, float]:
        return (self.moderate, self.high, self.severe, self.no_travel)

    def level(self, value: float) -> RiskLevel:
        value = _clean(value)
        if value > self.no_travel or (self.no_travel_includes_edge and value == self.no_travel):
            return RiskLevel.NO_TRAVEL
        if value >= self.severe:
            return RiskLevel.SEVERE
        if value >= self.high:
            return RiskLevel.HIGH
        if value >= self.moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW


WIND_MPH = Thresholds(25, 35, 45, 55, no_travel_includes_edge=True)
RAIN_IN_HR = Thresholds(0.10, 0.25, 0.50, 1.00, no_travel_includes_edge=False)
SNOW_IN_HR = Thresholds(0.5, 1.0, 2.0, 3.0, no_travel_includes_edge=False)

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    causes: tuple[str, ...]
    raised_by_load: bool


def wind_level(wind_mph: float, load_lb: float) -> RiskLevel:
    """Wind level after the load rules. Heavier loads can only raise it."""
    level = WIND_MPH.level(wind_mph)
    if level == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_LB:
        return RiskLevel.NO_TRAVEL
    if level == RiskLevel.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return RiskLevel.SEVERE
    return level


def assess(weather: Weather, load_lb: float) -> Assessment:
    """A checkpoint is as risky as its worst single condition."""
    levels = {
        "wind": wind_level(weather.wind_mph, load_lb),
        "rain": RAIN_IN_HR.level(weather.rain_in_hr),
        "snow": SNOW_IN_HR.level(weather.snow_in_hr),
    }
    worst = max(levels.values())
    causes = tuple(name for name, level in levels.items() if level == worst) if worst else ()
    raised_by_load = "wind" in causes and WIND_MPH.level(weather.wind_mph) < worst
    return Assessment(worst, causes, raised_by_load)


def risk_score(weather: Weather, load_lb: float) -> float:
    """A smooth version of the risk level, used only to shade the heatmap."""
    return max(
        score(weather.wind_mph, WIND_MPH, wind_level(weather.wind_mph, load_lb)),
        score(weather.rain_in_hr, RAIN_IN_HR),
        score(weather.snow_in_hr, SNOW_IN_HR),
    )


def score(value: float, thresholds: Thresholds, raised_to: RiskLevel | None = None) -> float:
    """Place a value on a 0 to 4.99 scale.

    The whole number is always the risk level. The fraction says how far the
    value has moved towards the next level.
    """
    band = thresholds.level(value)
    fraction = 0.0
    if band < RiskLevel.NO_TRAVEL:
        edges = (0.0, *thresholds.starts)
        fraction = (_clean(value) - edges[band]) / (edges[band + 1] - edges[band])
    level = band if raised_to is None else raised_to
    return level + min(max(fraction, 0.0), 0.99)


def _clean(value: float) -> float:
    """Drop float noise so 0.1 + 0.2 lands on 0.3 before it meets an edge."""
    return round(value, 4)
