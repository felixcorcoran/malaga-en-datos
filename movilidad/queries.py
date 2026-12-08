"""What the pages show, read from the stored data. Times are grouped in Málaga's time."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.db.models import Avg, Count, Max, QuerySet
from django.db.models.functions import ExtractHour, ExtractIsoWeekDay
from django.utils import timezone

from .models import BusLineHour, BusPosition, CarPark, CarParkReading
from .sources import MADRID

# Data older than this is not "now" any more: the page says so.
STALE_AFTER = timedelta(minutes=30)
# How far back the "typical" day looks.
TYPICAL_WEEKS = 8


@dataclass(frozen=True)
class CarParkNow:
    car_park: CarPark
    free_spaces: int | None


@dataclass(frozen=True)
class Snapshot[T]:
    rows: list[T]
    observed_at: datetime | None

    @property
    def stale(self) -> bool:
        return self.observed_at is None or timezone.now() - self.observed_at > STALE_AFTER


def car_parks_now() -> Snapshot[CarParkNow]:
    latest = CarParkReading.objects.aggregate(at=Max("observed_at"))["at"]
    free = dict(
        CarParkReading.objects.filter(observed_at=latest).values_list("car_park", "free_spaces")
    )
    rows = [
        CarParkNow(cp, free.get(cp.code))
        for cp in CarPark.objects.order_by("-in_catalogue", "name", "code")
    ]
    return Snapshot(rows, latest)


@dataclass(frozen=True)
class Point:
    hour: float  # 0 to 24, in Málaga's time
    value: float


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, datetime.min.time(), tzinfo=MADRID)
    return start, start + timedelta(days=1)


def _typical_by_hour(
    rows: QuerySet[CarParkReading] | QuerySet[BusLineHour],
    time_field: str,
    value: str,
    day: date,
) -> list[Point]:
    """Average of `value` per hour of the day, over the same weekday in past weeks."""
    start, _ = _day_bounds(day)
    since = start - timedelta(weeks=TYPICAL_WEEKS)
    averaged = (
        rows.filter(**{f"{time_field}__gte": since, f"{time_field}__lt": start})
        .annotate(
            weekday=ExtractIsoWeekDay(time_field, tzinfo=MADRID),
            hour_of_day=ExtractHour(time_field, tzinfo=MADRID),
        )
        .filter(weekday=day.isoweekday())
        .values("hour_of_day")
        .annotate(average=Avg(value), days=Count(time_field))
        .order_by("hour_of_day")
    )
    return [Point(r["hour_of_day"] + 0.5, round(r["average"], 1)) for r in averaged]


@dataclass(frozen=True)
class DayCurve:
    today: list[Point]
    typical: list[Point]
    weeks_of_history: int


def car_park_day(car_park: CarPark, day: date) -> DayCurve:
    start, end = _day_bounds(day)
    readings = CarParkReading.objects.filter(car_park=car_park)
    today = [
        Point(_hour(r.observed_at), r.free_spaces)
        for r in readings.filter(observed_at__gte=start, observed_at__lt=end).order_by(
            "observed_at"
        )
    ]
    oldest = readings.order_by("observed_at").values_list("observed_at", flat=True).first()
    return DayCurve(
        today,
        _typical_by_hour(readings, "observed_at", "free_spaces", day),
        _weeks(oldest, day),
    )


def _weeks(oldest: datetime | None, day: date) -> int:
    """How many earlier same weekdays the typical day can draw on."""
    if oldest is None:
        return 0
    return min(max((day - oldest.astimezone(MADRID).date()).days // 7, 0), TYPICAL_WEEKS)


def _hour(moment: datetime) -> float:
    local = moment.astimezone(MADRID)
    return local.hour + local.minute / 60


@dataclass(frozen=True)
class LineNow:
    line: str
    buses: int


@dataclass(frozen=True)
class BusNow:
    bus: str
    line: str
    direction: int
    latitude: float
    longitude: float


def buses_now() -> tuple[Snapshot[BusNow], list[LineNow]]:
    """The latest position of every bus seen in the last snapshot window."""
    latest = BusPosition.objects.aggregate(at=Max("observed_at"))["at"]
    if latest is None:
        return Snapshot([], None), []
    recent = (
        BusPosition.objects.filter(observed_at__gt=latest - timedelta(minutes=10))
        .order_by("bus", "-observed_at")
        .distinct("bus")
    )
    buses = [BusNow(p.bus, p.line, p.direction, p.latitude, p.longitude) for p in recent]
    per_line: dict[str, int] = {}
    for bus in buses:
        per_line[bus.line] = per_line.get(bus.line, 0) + 1
    lines = [LineNow(line, n) for line, n in sorted(per_line.items(), key=_line_order)]
    return Snapshot(buses, latest), lines


def _line_order(item: tuple[str, int]) -> tuple[int, str]:
    # 1, 2, …, 10, then letters: C1, N1…
    line = item[0]
    return (int(line), "") if line.isdigit() else (10_000, line)


def line_day(line: str, day: date) -> DayCurve:
    start, end = _day_bounds(day)
    hours = BusLineHour.objects.filter(line=line)
    today = [
        Point(_hour(h.hour) + 0.5, h.buses)
        for h in hours.filter(hour__gte=start, hour__lt=end).order_by("hour")
    ]
    oldest = hours.order_by("hour").values_list("hour", flat=True).first()
    return DayCurve(today, _typical_by_hour(hours, "hour", "buses", day), _weeks(oldest, day))


def known_lines() -> list[str]:
    seen = set(BusLineHour.objects.values_list("line", flat=True).distinct())
    seen |= set(BusPosition.objects.values_list("line", flat=True).distinct())
    return [line for line, _ in sorted(((x, 0) for x in seen), key=_line_order)]
