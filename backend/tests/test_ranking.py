import pytest

from trips.ranking import RouteSummary, deciding_criterion, explain, recommend, summarize
from trips.risk import RiskLevel as R


def route(no_travel=0.0, severe=0.0, high=0.0, average=0.0, minutes=600):
    return RouteSummary(
        miles_by_level={
            R.LOW: 100.0,
            R.MODERATE: 0.0,
            R.HIGH: high,
            R.SEVERE: severe,
            R.NO_TRAVEL: no_travel,
        },
        average_risk=average,
        travel_minutes=minutes,
        can_travel=no_travel == 0,
    )


@pytest.mark.parametrize(
    ("winner", "loser", "decided_by"),
    [
        # Each winner is worse on everything that comes later in the order.
        (route(severe=1, high=90, average=3, minutes=900), route(severe=2), "severe_miles"),
        (route(high=1, average=3, minutes=900), route(high=2), "high_miles"),
        (route(average=0.1, minutes=900), route(average=0.2), "average_risk"),
        (route(minutes=599), route(minutes=600), "travel_minutes"),
    ],
)
def test_order_from_the_brief(winner, loser, decided_by):
    result = recommend([loser, winner])
    assert result.route == 1
    assert result.order == (1, 0)
    assert deciding_criterion(winner, loser) == decided_by


def test_a_tiny_gap_in_average_risk_does_not_add_hours_to_the_trip():
    """Real case: New York to Los Angeles, where the "safest" route took 16 hours longer."""
    fast, slow = route(average=0.02, minutes=5505), route(average=0.01, minutes=6504)
    assert recommend([slow, fast]).order == (1, 0)


@pytest.mark.parametrize(("gap", "winner"), [(0.05, 0), (0.06, 1)])
def test_where_the_average_risk_starts_to_count(gap, winner):
    fast, safe = route(average=0.10 + gap, minutes=600), route(average=0.10, minutes=700)
    assert recommend([fast, safe]).route == winner


def test_time_never_outweighs_severe_or_high_miles():
    slow = route(minutes=9000)
    assert recommend([route(severe=0.1, minutes=60), slow]).route == 1
    assert recommend([route(high=0.1, minutes=60), slow]).route == 1


def test_equal_risk_goes_to_the_fastest_of_three():
    result = recommend([route(minutes=700), route(minutes=650), route(minutes=720)])
    assert result.order == (1, 0, 2)


def test_no_travel_loses_to_any_route_that_is_open():
    blocked = route(no_travel=0.1, minutes=300)
    open_but_severe = route(severe=80, high=80, average=3, minutes=900)
    assert recommend([blocked, open_but_severe]).route == 1


def test_nothing_is_recommended_when_every_route_is_blocked():
    routes = [route(no_travel=50), route(no_travel=20, severe=90), route(no_travel=30)]
    result = recommend(routes)
    assert result.route is None
    assert result.order == (1, 2, 0)  # still listed from least to most blocked


def test_a_tiny_no_travel_stretch_still_blocks_the_route():
    summary = summarize([(R.LOW, 200), (R.NO_TRAVEL, 0.01)], travel_minutes=200)
    assert summary.miles_by_level[R.NO_TRAVEL] == 0  # rounds away in the table
    assert not summary.can_travel
    assert recommend([summary, route(severe=5)]).route == 1


def test_average_risk_is_weighted_by_miles():
    summary = summarize([(R.LOW, 75), (R.HIGH, 25)], travel_minutes=100)
    assert summary.average_risk == 0.5
    assert summary.miles_by_level[R.LOW] == 75
    assert summary.miles_by_level[R.HIGH] == 25


def test_full_tie_keeps_the_first_route():
    assert recommend([route(), route()]).route == 0
    assert deciding_criterion(route(), route()) is None


@pytest.mark.parametrize(
    ("routes", "text"),
    [
        ([route(severe=1), route(severe=5)], "fewer Severe miles than Route B: 1 against 5"),
        ([route(high=1.5), route(high=9)], "Severe miles are equal (0). It has fewer High miles"),
        ([route(average=0.1), route(average=0.4)], "average risk wins: 0.1 against 0.4 on Route B"),
        ([route(average=0.02, minutes=61), route(minutes=125)], "risk is about the same, so"),
        ([route(minutes=61), route(minutes=125)], "shorter trip wins: 1 h 1 min against 2 h 5 min"),
        ([route(severe=5), route(no_travel=5)], "Route B meets No Travel weather"),
        ([route(no_travel=1), route(no_travel=5)], "Do not leave yet"),
        ([route(), route()], "scores the same as Route B"),
        ([route()], "only route"),
    ],
)
def test_reason_is_in_plain_words(routes, text):
    assert text in explain(["Route A", "Route B"], routes, recommend(routes))


def test_reason_compares_with_the_fastest_route_and_says_what_safety_costs():
    fastest = route(severe=25, minutes=600)
    winner = route(average=0.19, minutes=690)
    runner_up = route(average=0.29, minutes=720)
    routes = [fastest, winner, runner_up]
    assert explain(["Route A", "Route B", "Route C"], routes, recommend(routes)) == (
        "It has fewer Severe miles than Route A: 0 against 25. Route A would be 1 h 30 min faster."
    )
