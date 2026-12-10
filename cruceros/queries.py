"""Cruise calls arranged by day, for the calendar page."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db.models import Min
from django.utils import timezone

from .models import CruiseCall, CruiseFetch

DAYS_AHEAD = 35


@dataclass
class Day:
    day: date
    calls: list[CruiseCall] = field(default_factory=list)

    @property
    def passengers(self) -> int:
        return sum(c.passengers or 0 for c in self.calls)

    @property
    def unknown(self) -> int:
        """Ships without a published capacity, left out of the total."""
        return sum(1 for c in self.calls if c.passengers is None)

    @property
    def arriving(self) -> int:
        """Capacity of the ships that arrive this day: the new people in town."""
        return sum(c.passengers or 0 for c in self.calls if c.arrival_day == self.day)


def _local_day(moment: datetime) -> date:
    return timezone.localtime(moment).date()


def upcoming(today: date | None = None, days: int = DAYS_AHEAD) -> list[Day]:
    """Days from today with a ship in port, each with the ships there that day."""
    today = today or timezone.localdate()
    start = timezone.make_aware(datetime.combine(today, time.min))
    end = start + timedelta(days=days)
    calls = CruiseCall.objects.filter(
        withdrawn_at__isnull=True, departure__gte=start, arrival__lt=end
    ).order_by("arrival", "ship")
    by_day: dict[date, Day] = {}
    for call in calls:
        first = max(_local_day(call.arrival), today)
        last = min(_local_day(call.departure), today + timedelta(days=days - 1))
        current = first
        while current <= last:
            by_day.setdefault(current, Day(current)).calls.append(call)
            current += timedelta(days=1)
    return [by_day[d] for d in sorted(by_day)]


@dataclass(frozen=True)
class Summary:
    calls: int
    since: date | None
    last_read: CruiseFetch | None


def summary() -> Summary:
    kept = CruiseCall.objects.aggregate(since=Min("arrival_day"))
    return Summary(
        calls=CruiseCall.objects.filter(withdrawn_at__isnull=True).count(),
        since=kept["since"],
        last_read=CruiseFetch.objects.filter(status=CruiseFetch.Status.STORED)
        .order_by("-fetched_at")
        .first(),
    )
