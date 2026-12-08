"""A simple forecast of free spaces for the next hours.

Start from what is typical for this weekday and hour (the average of the same
weekday in past weeks), then add how far from typical the car park is right
now, fading that difference by half each hour: a car park emptier than usual
at 10:00 is probably still a bit emptier than usual at 11:00, much less so at
13:00. Never below zero, never above the most free spaces ever seen.
"""

import itertools
from dataclasses import dataclass

from .queries import Point

FADE_PER_HOUR = 0.5
HOURS_AHEAD = 3


@dataclass(frozen=True)
class Forecast:
    hour: int  # 0 to 23, Málaga time
    free_spaces: int
    typical: float


def typical_at(typical: list[Point], hour: float) -> float | None:
    """The typical value at any moment, between the hourly points."""
    if not typical:
        return None
    points = sorted(typical, key=lambda p: p.hour)
    if hour <= points[0].hour:
        return points[0].value
    if hour >= points[-1].hour:
        return points[-1].value
    for before, after in itertools.pairwise(points):
        if before.hour <= hour <= after.hour:
            share = (hour - before.hour) / (after.hour - before.hour)
            return before.value + (after.value - before.value) * share
    return None


def forecast(
    typical: list[Point], now_hour: float, now_value: int | None, most: int | None
) -> list[Forecast]:
    if not typical:
        return []
    by_hour = {int(p.hour): p.value for p in typical}
    usual_now = typical_at(typical, now_hour)
    offset = (now_value - usual_now) if now_value is not None and usual_now is not None else 0.0
    ceiling = max(most or 0, now_value or 0) or None
    found = []
    for step in range(1, HOURS_AHEAD + 1):
        hour = (int(now_hour) + step) % 24
        if hour in by_hour and int(now_hour) + step < 24:  # today only
            at = hour + 0.5
            value = by_hour[hour] + offset * FADE_PER_HOUR ** (at - now_hour)
            value = max(0.0, min(value, ceiling)) if ceiling else max(0.0, value)
            found.append(Forecast(hour, round(value), by_hour[hour]))
    return found
