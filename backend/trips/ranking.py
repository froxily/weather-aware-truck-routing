"""Picks the route to recommend, in the order the brief gives.

The brief ranks Severe miles first but does not say what to do with No Travel
miles. The safe reading: a route with any No Travel stretch is never
recommended, and if every route has one the answer is "do not leave yet".
"""

from dataclasses import dataclass

from .risk import RiskLevel


@dataclass(frozen=True)
class RouteSummary:
    miles_by_level: dict[RiskLevel, float]
    average_risk: float
    travel_minutes: int
    can_travel: bool


# Averages this close count as equal, so time decides. Without this, a route 16 hours longer
# could win on 0.01 against 0.02. A gap of 0.05 is one risk level on 5% of the trip.
CLOSE_AVERAGE_RISK = 0.05


@dataclass(frozen=True)
class Recommendation:
    route: int | None  # None when no route is safe to drive
    order: tuple[int, ...]  # best first


def summarize(stretches: list[tuple[RiskLevel, float]], travel_minutes: float) -> RouteSummary:
    """Add up (level, miles) pairs, one per checkpoint.

    Numbers are rounded here, once, so the ranking compares exactly what the
    driver sees on screen.
    """
    miles = dict.fromkeys(RiskLevel, 0.0)
    for level, length in stretches:
        miles[level] += length
    total = sum(miles.values())
    average = sum(level * length for level, length in miles.items()) / total if total else 0.0
    return RouteSummary(
        miles_by_level={level: round(length, 1) for level, length in miles.items()},
        average_risk=round(average, 2),
        travel_minutes=round(travel_minutes),
        can_travel=all(level != RiskLevel.NO_TRAVEL for level, _ in stretches),
    )


def recommend(summaries: list[RouteSummary]) -> Recommendation:
    left = list(range(len(summaries)))
    order = []
    while left:
        best = _best(left, summaries)
        order.append(best)
        left.remove(best)
    return Recommendation(order[0] if summaries[order[0]].can_travel else None, tuple(order))


def _best(routes: list[int], summaries: list[RouteSummary]) -> int:
    """The fastest of the routes that are as safe as the safest one."""

    def dangerous_miles(i: int) -> tuple:
        miles = summaries[i].miles_by_level
        return (
            not summaries[i].can_travel,
            miles[RiskLevel.NO_TRAVEL],
            miles[RiskLevel.SEVERE],
            miles[RiskLevel.HIGH],
        )

    fewest = min(map(dangerous_miles, routes))
    safest = [i for i in routes if dangerous_miles(i) == fewest]
    lowest = min(summaries[i].average_risk for i in safest)
    close = [i for i in safest if _same_risk(summaries[i].average_risk, lowest)]
    return min(close, key=lambda i: (summaries[i].travel_minutes, summaries[i].average_risk))


def _same_risk(a: float, b: float) -> bool:
    return round(abs(a - b), 2) <= CLOSE_AVERAGE_RISK


def deciding_criterion(winner: RouteSummary, other: RouteSummary) -> str | None:
    """The first criterion where two routes differ, or None if they are equal."""
    for name, level in (
        ("no_travel_miles", RiskLevel.NO_TRAVEL),
        ("severe_miles", RiskLevel.SEVERE),
        ("high_miles", RiskLevel.HIGH),
    ):
        if winner.miles_by_level[level] != other.miles_by_level[level]:
            return name
    if not _same_risk(winner.average_risk, other.average_risk):
        return "average_risk"
    return "travel_minutes" if winner.travel_minutes != other.travel_minutes else None


def explain(names: list[str], summaries: list[RouteSummary], result: Recommendation) -> str:
    """Say in plain words why this route won.

    The driver's first question is "why not the fastest one?", so that is the
    route we compare with. If the winner is the fastest, we use the runner-up.
    """
    if result.route is None:
        return "Every route meets No Travel weather. Do not leave yet. Try a later departure."
    if len(result.order) == 1:
        return "This is the only route that could be found."

    fastest = min(result.order, key=lambda i: summaries[i].travel_minutes)
    rival = fastest if fastest != result.route else result.order[1]
    winner, other, name = summaries[result.route], summaries[rival], names[rival]
    saved = winner.travel_minutes - other.travel_minutes
    cost = f" {name} would be {_hours(saved)} faster." if saved > 0 else ""

    if not other.can_travel:
        return f"{name} meets No Travel weather, and this route does not.{cost}"

    severe, high = RiskLevel.SEVERE, RiskLevel.HIGH
    match deciding_criterion(winner, other):
        case "severe_miles":
            return (
                f"It has fewer Severe miles than {name}: {_against(winner, other, severe)}.{cost}"
            )
        case "high_miles":
            tie = f"Severe miles are equal ({winner.miles_by_level[severe]:g})."
            fewer = f"It has fewer High miles than {name}: {_against(winner, other, high)}."
            return f"{tie} {fewer}{cost}"
        case "average_risk":
            return (
                "Severe and High miles are equal, so the lower average risk wins: "
                f"{winner.average_risk} against {other.average_risk} on {name}.{cost}"
            )
        case "travel_minutes":
            mine, theirs = _hours(winner.travel_minutes), _hours(other.travel_minutes)
            same = "equal" if winner.average_risk == other.average_risk else "about the same"
            return f"The weather risk is {same}, so the shorter trip wins: {mine} against {theirs}."
    return f"It scores the same as {name} on every measure."


def _against(winner: RouteSummary, other: RouteSummary, level: RiskLevel) -> str:
    return f"{winner.miles_by_level[level]:g} against {other.miles_by_level[level]:g}"


def _hours(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if hours == 0:
        return f"{rest} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"
