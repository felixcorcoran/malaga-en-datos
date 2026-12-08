"""Collect a source once: download, store what is new, and record the run.

Safe to run as often as wanted, from Celery beat or from a scheduled job: a
snapshot the city has not changed is stored once (unique per timestamp).
"""

import logging
from datetime import timedelta

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import sources
from .models import BusPosition, CarPark, CarParkReading, CollectionRun

log = logging.getLogger(__name__)
Source = CollectionRun.Source
Status = CollectionRun.Status


def _record(run: CollectionRun) -> CollectionRun:
    run.save()
    log.info(
        "collect %s: %s rows=%s skipped=%s observed_at=%s %s",
        run.source,
        run.status,
        run.rows,
        run.skipped,
        run.observed_at,
        run.error,
    )
    return run


def collect_car_parks(http: httpx.Client | None = None) -> CollectionRun:
    run = CollectionRun(source=Source.CAR_PARKS)
    with http or sources.client() as client:
        try:
            download = sources.download(client, sources.CAR_PARKS)
            parsed = sources.parse_car_parks(download.text)
            run.skipped = parsed.skipped
            if not parsed.rows:
                raise sources.SourceError("no car parks in the file")
            # The file has no time of its own: Last-Modified is when the city
            # changed it. Without it, the time we read it is the best we have.
            run.observed_at = download.last_modified or timezone.now()
            codes = {row.code for row in parsed.rows}
            known = set(CarPark.objects.filter(code__in=codes).values_list("code", flat=True))
            if codes - known:
                _refresh_catalogue(client, codes)
        except sources.SourceError as error:
            run.status, run.error = Status.FAILED, str(error)
            return _record(run)

    with transaction.atomic():
        if CarParkReading.objects.filter(observed_at=run.observed_at).exists():
            run.status = Status.UNCHANGED
            return _record(run)
        CarParkReading.objects.bulk_create(
            [
                CarParkReading(
                    car_park_id=row.code, observed_at=run.observed_at, free_spaces=row.free_spaces
                )
                for row in parsed.rows
            ],
            ignore_conflicts=True,
        )
        run.status, run.rows = Status.STORED, len(parsed.rows)
        return _record(run)


def _refresh_catalogue(client: httpx.Client, codes: set[str]) -> None:
    """Add car parks seen for the first time, with names when the catalogue has them."""
    try:
        listed = {
            c.code: c
            for c in sources.parse_catalogue(
                sources.download(client, sources.CAR_PARK_CATALOGUE).text
            )
        }
    except sources.SourceError as error:
        log.warning("car park catalogue unavailable: %s", error)
        listed = {}
    for code in sorted(codes | set(listed)):
        info = listed.get(code)
        defaults: dict[str, object] = {"in_catalogue": info is not None}
        if info:
            defaults |= {
                "name": info.name,
                "address": info.address,
                "latitude": info.latitude,
                "longitude": info.longitude,
            }
        CarPark.objects.update_or_create(code=code, defaults=defaults)


def collect_buses(http: httpx.Client | None = None) -> CollectionRun:
    run = CollectionRun(source=Source.BUSES)
    with http or sources.client() as client:
        try:
            parsed = sources.parse_buses(sources.download(client, sources.BUSES).text)
            run.skipped = parsed.skipped
            if not parsed.rows:
                raise sources.SourceError("no buses in the file")
        except sources.SourceError as error:
            run.status, run.error = Status.FAILED, str(error)
            return _record(run)

    run.observed_at = max(row.observed_at for row in parsed.rows)
    with transaction.atomic():
        before = BusPosition.objects.filter(observed_at=run.observed_at).count()
        BusPosition.objects.bulk_create(
            [
                BusPosition(
                    bus=row.bus,
                    line=row.line,
                    direction=row.direction,
                    latitude=row.latitude,
                    longitude=row.longitude,
                    last_stop=row.last_stop,
                    observed_at=row.observed_at,
                )
                for row in parsed.rows
            ],
            ignore_conflicts=True,
        )
        added = BusPosition.objects.filter(observed_at=run.observed_at).count() - before
    run.status = Status.STORED if added else Status.UNCHANGED
    run.rows = max(added, 0)
    return _record(run)


def prune_bus_positions() -> int:
    """Delete raw bus positions older than BUS_POSITIONS_KEEP_DAYS."""
    cutoff = timezone.now() - timedelta(days=settings.BUS_POSITIONS_KEEP_DAYS)
    deleted, _ = BusPosition.objects.filter(observed_at__lt=cutoff).delete()
    log.info("pruned %s bus positions older than %s", deleted, cutoff)
    return deleted
