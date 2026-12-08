"""How good the forecast is: replay it on past days and compare with what happened.

For each of the last days, at every full hour the car park had a reading, the
forecast is made with only what was known then (the typical day from earlier
weeks and the reading at that moment) and compared with the average free spaces
actually seen in each of the next hours. Two plain guesses are scored the same
way, so the number means something: "it will be as usual" and "it will stay as
it is now".
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean

from django.db.models import Max
from django.utils import timezone

from .forecast import forecast
from .models import CarPark, CarParkReading, ForecastScore
from .queries import Point, _day_bounds, _hour, _typical_by_hour
from .sources import MADRID

DAYS = 14
# The reading used as "now" must be this close before the full hour.
NOW_WINDOW = 0.25  # hours


@dataclass(frozen=True)
class Miss:
    """How far each guess was from what happened, in free spaces."""

    forecast: float
    typical: float
    unchanged: float


def score_day(typical: list[Point], seen: list[Point], most: int | None) -> list[Miss]:
    """Replay one day. `seen` are the readings of that day, in hours since midnight."""
    by_hour: dict[int, list[float]] = defaultdict(list)
    for point in seen:
        by_hour[int(point.hour)].append(point.value)
    actual = {hour: mean(values) for hour, values in by_hour.items()}
    misses = []
    for start in range(24):
        before = [p for p in seen if start - NOW_WINDOW <= p.hour <= start]
        if not before:
            continue
        now = int(before[-1].value)
        for f in forecast(typical, float(start), now, most):
            if f.hour in actual:
                happened = actual[f.hour]
                misses.append(
                    Miss(
                        abs(f.free_spaces - happened),
                        abs(f.typical - happened),
                        abs(now - happened),
                    )
                )
    return misses


def score_car_park(car_park: CarPark, today: date, days: int = DAYS) -> ForecastScore | None:
    readings = CarParkReading.objects.filter(car_park=car_park)
    most = readings.aggregate(most=Max("free_spaces"))["most"]
    misses: list[Miss] = []
    days_scored = 0
    for back in range(1, days + 1):
        day = today - timedelta(days=back)
        typical = _typical_by_hour(readings, "observed_at", "free_spaces", day)
        if not typical:
            continue
        start, end = _day_bounds(day)
        seen = [
            Point(_hour(at), value)
            for at, value in readings.filter(observed_at__gte=start, observed_at__lt=end)
            .order_by("observed_at")
            .values_list("observed_at", "free_spaces")
        ]
        day_misses = score_day(typical, seen, most)
        if day_misses:
            days_scored += 1
            misses.extend(day_misses)
    if not misses:
        ForecastScore.objects.filter(car_park=car_park).delete()
        return None
    score, _ = ForecastScore.objects.update_or_create(
        car_park=car_park,
        defaults={
            "days": days_scored,
            "checks": len(misses),
            "forecast_error": round(mean(m.forecast for m in misses), 1),
            "typical_error": round(mean(m.typical for m in misses), 1),
            "unchanged_error": round(mean(m.unchanged for m in misses), 1),
            "checked_at": timezone.now(),
        },
    )
    return score


def score_all(today: date | None = None) -> int:
    today = today or timezone.now().astimezone(MADRID).date()
    return sum(score_car_park(car_park, today) is not None for car_park in CarPark.objects.all())
