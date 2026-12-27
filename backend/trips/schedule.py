"""Turns hours of driving into a clock time, including the legal rest stops.

US hours-of-service rules for property-carrying drivers: a 30 minute break
after 8 hours of driving, and 10 hours off after 11 hours of driving. The driver
is assumed to start the trip fully rested.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

BREAK_AFTER_MINUTES = 8 * 60
SHIFT_MINUTES = 11 * 60
BREAK_MINUTES = 30
SLEEP_MINUTES = 10 * 60


@dataclass(frozen=True)
class Stop:
    kind: str  # "break" or "sleep"
    after_drive_minutes: float
    minutes: int


@dataclass(frozen=True)
class Schedule:
    departure: datetime
    stops: tuple[Stop, ...]

    def arrival(self, drive_minutes: float) -> datetime:
        """Clock time after this much driving.

        A stop delays everything after it, but not the place where it is taken.
        """
        stopped = sum(s.minutes for s in self.stops if s.after_drive_minutes < drive_minutes)
        return self.departure + timedelta(minutes=drive_minutes + stopped)

    def drive_minutes_at(self, minutes_after_departure: float) -> float:
        """Driving done by a clock time: the reverse of `arrival`."""
        stopped = 0.0
        for stop in self.stops:
            waited = minutes_after_departure - stopped - stop.after_drive_minutes
            if waited <= 0:
                break
            stopped += min(waited, stop.minutes)
        return minutes_after_departure - stopped

    @property
    def stopped_minutes(self) -> int:
        return sum(stop.minutes for stop in self.stops)


def build_schedule(departure: datetime, drive_minutes: float, rest_breaks: bool) -> Schedule:
    stops: list[Stop] = []
    shift_start = 0
    while rest_breaks:
        if shift_start + BREAK_AFTER_MINUTES < drive_minutes:
            stops.append(Stop("break", shift_start + BREAK_AFTER_MINUTES, BREAK_MINUTES))
        shift_start += SHIFT_MINUTES
        if shift_start >= drive_minutes:
            break
        stops.append(Stop("sleep", shift_start, SLEEP_MINUTES))
    return Schedule(departure, tuple(stops))
