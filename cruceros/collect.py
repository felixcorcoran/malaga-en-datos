"""Read the port's forecast for this month and the next, and keep every call.

The port also answers for past months (back to 2023 at least), which is how the
history is filled the first time: `collect_cruises --since 2023-01`.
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


def recently_fetched(hours: float) -> bool:
    """Whether the forecast was read, well or not, in the last `hours`.

    Failures count too, so a broken port page is asked once per window, not
    every five minutes.
    """
    since = timezone.now() - timedelta(hours=hours)
    return CruiseFetch.objects.filter(fetched_at__gte=since).exists()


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
    http: httpx.Client | None = None, today: date | None = None, since: date | None = None
) -> list[CruiseFetch]:
    """This month and the next; from `since` on if given, to fill the history."""
    today = today or timezone.localdate()
    months = months_between(since, next_month(today)) if since else months_ahead(today)
    with http or port.client() as client:
        return [collect_month(client, month) for month in months]
