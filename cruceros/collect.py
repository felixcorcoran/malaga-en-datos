"""Read the port's forecast for this month and the next, and keep every call.

The port also answers for past months (back to 2023 at least). Those are read a
few at a time, on each run, until every month since HISTORY_START is stored:
one run asking for four years would not fit in the five-minute job.
"""

import logging
from datetime import date, timedelta

import httpx
from django.db import transaction
from django.utils import timezone

from . import port
from .models import CruiseCall, CruiseFetch

log = logging.getLogger(__name__)
Status = CruiseFetch.Status

# The port answers for past months back to here at least.
HISTORY_START = date(2023, 1, 1)


def next_month(month: date) -> date:
    return (month.replace(day=1) + timedelta(days=32)).replace(day=1)


def months_between(first: date, last: date) -> list[date]:
    """First days of every month from `first` to `last`, both included."""
    found, current = [], first.replace(day=1)
    while current <= last:
        found.append(current)
        current = next_month(current)
    return found


def months_ahead(today: date) -> list[date]:
    """This month and the next: all the port publishes ahead."""
    return months_between(today, next_month(today))


def recently_fetched(hours: float, months: list[date]) -> bool:
    """Whether all of `months` were read, well or not, in the last `hours`.

    Failures count too, so a broken port page is asked once per window, not
    every five minutes.
    """
    since = timezone.now() - timedelta(hours=hours)
    read = set(
        CruiseFetch.objects.filter(fetched_at__gte=since, month__in=months).values_list(
            "month", flat=True
        )
    )
    return set(months) <= read


def missing_history(today: date, limit: int, retry_hours: float = 6) -> list[date]:
    """Past months never stored yet, oldest first, at most `limit`.

    A month that failed is tried again only after `retry_hours`.
    """
    if limit <= 0:
        return []
    past = months_between(HISTORY_START, today.replace(day=1) - timedelta(days=1))
    stored = set(CruiseFetch.objects.filter(status=Status.STORED).values_list("month", flat=True))
    since = timezone.now() - timedelta(hours=retry_hours)
    tried = set(CruiseFetch.objects.filter(fetched_at__gte=since).values_list("month", flat=True))
    return [m for m in past if m not in stored and m not in tried][:limit]


def collect_month(http: httpx.Client, month: date) -> CruiseFetch:
    month = month.replace(day=1)
    record = CruiseFetch(month=month)
    try:
        parsed = port.parse(port.fetch(http, month), month)
    except port.PortError as error:
        record.status, record.error = Status.FAILED, str(error)
        record.save()
        log.warning("cruises %s: failed %s", month, error)
        return record
    store(parsed.calls, month)
    record.status, record.calls, record.skipped = Status.STORED, len(parsed.calls), parsed.skipped
    record.withdrawn = withdraw_missing(parsed.calls, month) if parsed.calls else 0
    record.save()
    log.info("cruises %s: %s calls, %s skipped", month, record.calls, record.skipped)
    return record


def store(calls: list[port.Call], month: date) -> None:
    now = timezone.now()
    with transaction.atomic():
        for call in calls:
            CruiseCall.objects.update_or_create(
                ship=call.ship,
                arrival_day=call.arrival.date(),
                defaults={
                    "flag": call.flag,
                    "cruise_line": call.cruise_line,
                    "gross_tonnage": call.gross_tonnage,
                    "length_m": call.length_m,
                    "passengers": call.passengers,
                    "agent": call.agent,
                    "arrival": call.arrival,
                    "departure": call.departure,
                    "origin": call.origin,
                    "destination": call.destination,
                    "last_seen": now,
                    "withdrawn_at": None,
                },
            )


def withdraw_missing(calls: list[port.Call], month: date) -> int:
    """Mark future calls in `month` that the port no longer lists.

    Only calls that have not started yet: the port drops past ones on its own.
    An empty answer withdraws nothing, since it more likely means the month is
    not published (or the page broke) than that every ship cancelled.
    """
    now = timezone.now()
    seen = {(c.ship, c.arrival.date()) for c in calls}
    gone = [
        c.pk
        for c in CruiseCall.objects.filter(
            arrival_day__gte=month,
            arrival_day__lt=next_month(month),
            arrival__gt=now,
            withdrawn_at__isnull=True,
        )
        if (c.ship, c.arrival_day) not in seen
    ]
    return CruiseCall.objects.filter(pk__in=gone).update(withdrawn_at=now)


def collect(
    http: httpx.Client | None = None,
    today: date | None = None,
    since: date | None = None,
    every: float = 0,
    history: int = 0,
) -> list[CruiseFetch]:
    """This month and the next, plus up to `history` past months not stored yet.

    With `every`, this month and the next are skipped if read in the last that
    many hours. With `since`, every month from then on is read, whatever is stored.
    """
    today = today or timezone.localdate()
    if since:
        months = months_between(since, next_month(today))
    else:
        ahead = months_ahead(today)
        months = [] if every and recently_fetched(every, ahead) else ahead
        months += missing_history(today, history, retry_hours=every or 6)
    if not months:
        return []
    with http or port.client() as client:
        return [collect_month(client, month) for month in months]
