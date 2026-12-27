from datetime import UTC, datetime, timedelta

import pytest

from trips.schedule import build_schedule

DEPARTURE = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)


def hours_until(schedule, drive_hours):
    return (schedule.arrival(drive_hours * 60) - DEPARTURE) / timedelta(hours=1)


def test_without_rests_the_clock_follows_the_driving():
    schedule = build_schedule(DEPARTURE, 30 * 60, rest_breaks=False)
    assert schedule.stops == ()
    assert hours_until(schedule, 30) == 30


@pytest.mark.parametrize(
    ("drive_hours", "clock_hours"),
    [
        (8, 8),  # the break comes after this point, not before it
        (8.1, 8.6),
        (11, 11.5),
        (11.1, 21.6),  # 30 min break plus 10 h sleep
        (19, 29.5),
        (19.1, 30.1),  # second day, second break
        (22, 33),
        (22.1, 43.1),  # second sleep
    ],
)
def test_rests_push_back_later_arrivals(drive_hours, clock_hours):
    schedule = build_schedule(DEPARTURE, 30 * 60, rest_breaks=True)
    assert hours_until(schedule, drive_hours) == pytest.approx(clock_hours)


@pytest.mark.parametrize(
    ("drive_hours", "kinds"),
    [
        (7, []),
        (8, []),  # arriving exactly at the limit needs no stop
        (9, ["break"]),
        (11, ["break"]),
        (12, ["break", "sleep"]),
        (20, ["break", "sleep", "break"]),
    ],
)
def test_only_stops_that_are_needed_are_planned(drive_hours, kinds):
    schedule = build_schedule(DEPARTURE, drive_hours * 60, rest_breaks=True)
    assert [stop.kind for stop in schedule.stops] == kinds


def test_clock_to_driving_is_the_reverse_of_arrival():
    schedule = build_schedule(DEPARTURE, 30 * 60, rest_breaks=True)
    for drive in range(0, 30 * 60, 7):
        clock = (schedule.arrival(drive) - DEPARTURE) / timedelta(minutes=1)
        assert schedule.drive_minutes_at(clock) == pytest.approx(drive)


def test_the_truck_stands_still_during_a_rest():
    schedule = build_schedule(DEPARTURE, 30 * 60, rest_breaks=True)
    assert schedule.drive_minutes_at(12 * 60) == 11 * 60
    assert schedule.drive_minutes_at(21 * 60) == 11 * 60
