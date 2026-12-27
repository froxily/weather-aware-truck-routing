import pytest

from trips.risk import RiskLevel, Weather, assess, risk_score, wind_level
from trips.risk import RiskLevel as R


def weather(wind=0.0, rain=0.0, snow=0.0):
    return Weather(wind_mph=wind, gust_mph=wind, rain_in_hr=rain, snow_in_hr=snow)


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, R.LOW),
        (24.9, R.LOW),
        (25, R.MODERATE),
        (34, R.MODERATE),
        (34.9, R.MODERATE),  # the table's gap between 34 and 35
        (35, R.HIGH),
        (44.9, R.HIGH),
        (45, R.SEVERE),
        (54.9, R.SEVERE),
        (55, R.NO_TRAVEL),  # ">= 55"
        (90, R.NO_TRAVEL),
    ],
)
def test_wind_edges_with_a_light_load(mph, level):
    assert assess(weather(wind=mph), load_lb=10_000).level == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, R.LOW),
        (0.099, R.LOW),
        (0.10, R.MODERATE),
        (0.249, R.MODERATE),
        (0.25, R.HIGH),  # a shared edge goes to the higher level
        (0.499, R.HIGH),
        (0.50, R.SEVERE),
        (1.00, R.SEVERE),  # No Travel is "> 1.00", so 1.00 itself is still Severe
        (1.001, R.NO_TRAVEL),
    ],
)
def test_rain_edges(inches, level):
    assert assess(weather(rain=inches), load_lb=10_000).level == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, R.LOW),
        (0.49, R.LOW),
        (0.5, R.MODERATE),
        (0.99, R.MODERATE),
        (1.0, R.HIGH),
        (1.99, R.HIGH),
        (2.0, R.SEVERE),
        (3.0, R.SEVERE),
        (3.01, R.NO_TRAVEL),
    ],
)
def test_snow_edges(inches, level):
    assert assess(weather(snow=inches), load_lb=10_000).level == level


@pytest.mark.parametrize(
    ("mph", "load_lb", "level"),
    [
        # 55 mph or more: No Travel for any load
        (55, 0, R.NO_TRAVEL),
        (55, 80_000, R.NO_TRAVEL),
        # 45 to 54 mph: No Travel above 30,000 lb
        (45, 30_000, R.SEVERE),
        (45, 30_001, R.NO_TRAVEL),
        (54.9, 30_001, R.NO_TRAVEL),
        # 35 to 44 mph: Severe above 40,000 lb
        (35, 40_000, R.HIGH),
        (35, 40_001, R.SEVERE),
        (44.9, 40_001, R.SEVERE),
        # No load rule below 35 mph
        (34.9, 80_000, R.MODERATE),
        (24.9, 80_000, R.LOW),
    ],
)
def test_load_rules(mph, load_lb, level):
    assert wind_level(mph, load_lb) == level


def test_load_does_not_change_rain_or_snow():
    assert assess(weather(rain=0.3), load_lb=80_000).level == R.HIGH
    assert assess(weather(snow=1.5), load_lb=80_000).level == R.HIGH


def test_worst_condition_sets_the_level_and_is_named():
    result = assess(weather(wind=30, rain=0.6, snow=0.1), load_lb=10_000)
    assert result.level == R.SEVERE
    assert result.causes == ("rain",)


def test_every_condition_at_the_worst_level_is_named():
    assert assess(weather(wind=36, rain=0.3), load_lb=10_000).causes == ("wind", "rain")


def test_low_risk_has_no_cause():
    assert assess(weather(wind=10), load_lb=10_000).causes == ()


def test_says_when_the_load_raised_the_level():
    assert assess(weather(wind=40), load_lb=45_000).raised_by_load
    assert not assess(weather(wind=40), load_lb=40_000).raised_by_load
    # The rain is what makes this Severe, with or without the load rule.
    assert not assess(weather(wind=30, rain=0.6), load_lb=45_000).raised_by_load


def test_float_noise_does_not_cross_an_edge():
    assert assess(weather(rain=0.1 + 0.2 + 0.7), load_lb=0).level == R.SEVERE
    assert assess(weather(wind=34.99999999), load_lb=0).level == R.HIGH


@pytest.mark.parametrize("load_lb", [0, 30_001, 40_001])
def test_heatmap_score_always_agrees_with_the_level(load_lb):
    for tenth in range(0, 700):
        for conditions in (
            weather(wind=tenth / 10),
            weather(rain=tenth / 500),
            weather(snow=tenth / 200),
        ):
            level = assess(conditions, load_lb).level
            assert RiskLevel(int(risk_score(conditions, load_lb))) == level
