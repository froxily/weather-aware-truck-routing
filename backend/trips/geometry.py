"""Distances and line helpers. Points are (lat, lon) and distances are miles."""

from bisect import bisect_right
from itertools import pairwise
from math import asin, cos, hypot, radians, sin, sqrt

Point = tuple[float, float]

EARTH_RADIUS_MILES = 3958.8
MILES_PER_DEGREE_LAT = 69.0


def distance_miles(a: Point, b: Point) -> float:
    """Straight-line (great circle) distance."""
    lat_a, lat_b = radians(a[0]), radians(b[0])
    half_lat = sin((lat_b - lat_a) / 2)
    half_lon = sin(radians(b[1] - a[1]) / 2)
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(half_lat**2 + cos(lat_a) * cos(lat_b) * half_lon**2))


def miles_per_degree_lon(lat: float) -> float:
    return MILES_PER_DEGREE_LAT * cos(radians(lat))


def offset(point: Point, north_miles: float, east_miles: float) -> Point:
    lat, lon = point
    return (
        lat + north_miles / MILES_PER_DEGREE_LAT,
        lon + east_miles / miles_per_degree_lon(lat),
    )


def cumulative_miles(path: list[Point]) -> list[float]:
    """Distance from the start of the path to each of its points."""
    totals = [0.0]
    for a, b in pairwise(path):
        totals.append(totals[-1] + distance_miles(a, b))
    return totals


def interpolate(x: float, xs: list[float], ys: list[float]) -> float:
    """Read y at x from a rising table, holding the end values outside it."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    right = bisect_right(xs, x)
    left = right - 1
    share = (x - xs[left]) / (xs[right] - xs[left])
    return ys[left] + share * (ys[right] - ys[left])


def simplify(path: list[Point], tolerance_miles: float) -> list[Point]:
    """Douglas-Peucker: drop points that sit closer to the line than the tolerance."""
    if len(path) < 3:
        return list(path)
    keep = [False] * len(path)
    keep[0] = keep[-1] = True
    lon_scale = miles_per_degree_lon(path[len(path) // 2][0])
    flat = [(lon * lon_scale, lat * MILES_PER_DEGREE_LAT) for lat, lon in path]
    stack = [(0, len(path) - 1)]
    while stack:
        first, last = stack.pop()
        farthest, farthest_gap = None, tolerance_miles
        for i in range(first + 1, last):
            gap = _gap_to_segment(flat[i], flat[first], flat[last])
            if gap > farthest_gap:
                farthest, farthest_gap = i, gap
        if farthest is not None:
            keep[farthest] = True
            stack += [(first, farthest), (farthest, last)]
    return [point for point, kept in zip(path, keep, strict=True) if kept]


def _gap_to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return hypot(p[0] - a[0], p[1] - a[1])
    share = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_squared
    share = min(max(share, 0.0), 1.0)
    return hypot(p[0] - a[0] - share * dx, p[1] - a[1] - share * dy)


def decode_polyline(text: str, precision: int = 6) -> list[Point]:
    """Decode the compressed line format that Valhalla and OSRM both return."""
    factor = 10**precision
    path: list[Point] = []
    lat = lon = position = 0
    while position < len(text):
        steps = []
        for _ in range(2):
            shift = value = 0
            while True:
                chunk = ord(text[position]) - 63
                position += 1
                value |= (chunk & 0x1F) << shift
                shift += 5
                if chunk < 0x20:
                    break
            steps.append(~(value >> 1) if value & 1 else value >> 1)
        lat += steps[0]
        lon += steps[1]
        path.append((lat / factor, lon / factor))
    return path
