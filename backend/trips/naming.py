"""Names each route after its main roads, such as "I-95 and I-495".

The routing API names a long stretch after the road where it begins, so 70 miles
of I-95 can be reported as I-278. Looking up the road at evenly spaced points
gives the true picture.
"""

import logging
import re
from collections import Counter

from django.core.cache import caches

from .errors import ServiceUnavailable
from .providers import valhalla
from .route import Route

log = logging.getLogger(__name__)

POINTS_PER_ROUTE = 40
MAIN_ROAD_SHARE = 0.15
HIGHWAY = re.compile(r"^(I|US|[A-Z]{2}) (\d+\w*)\b")


def name_routes(routes: list[Route]) -> list[str]:
    groups = [route.sample(route.miles / POINTS_PER_ROUTE) for route in routes]
    points = [point for group in groups for point in group]
    cache, key = caches["routes"], f"names:{hash(tuple(points))}"
    if names := cache.get(key):
        return names
    try:
        roads = iter(valhalla.roads_at(points))
    except ServiceUnavailable:
        log.warning("Road lookup unavailable, using the names from the routing API")
        use = [miles_by_road(route) for route in routes]
        return tell_apart([main_roads(roads) for roads in use], use)
    use = [Counter(road_label(next(roads)) for _ in group) for group in groups]
    names = tell_apart([main_roads(roads) for roads in use], use)
    cache.set(key, names)
    return names


def miles_by_road(route: Route) -> Counter[str]:
    miles: Counter[str] = Counter()
    for section in route.sections:
        miles[road_label([section.road])] += section.miles
    return miles


def tell_apart(names: list[str], use: list[Counter[str]]) -> list[str]:
    """Give routes with the same main roads one more road that sets them apart."""
    clear = list(names)
    for i, name in enumerate(names):
        twins = [use[j] for j, other in enumerate(names) if j != i and other == name]
        own = {
            road: amount - max(twin[road] for twin in twins)
            for road, amount in use[i].items()
            if twins and road and road not in name.split(" and ")
        }
        if own and max(own.values()) > 0:
            clear[i] = f"{name} via {max(own, key=own.__getitem__)}"
    return clear


def main_roads(use: Counter[str]) -> str:
    """The one or two roads that carry most of the trip."""
    total = sum(use.values())
    ranked = [road for road, _ in use.most_common() if road]
    main = [road for road in ranked if use[road] >= MAIN_ROAD_SHARE * total][:2]
    return " and ".join(main or ranked[:1]) or "Local roads"


def road_label(names: list[str]) -> str:
    """The highway number if the road has one: "I 45 South" becomes "I-45"."""
    for name in names:
        if highway := HIGHWAY.match(name):
            return f"{highway[1]}-{highway[2]}"
    return names[0] if names else ""
