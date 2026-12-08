"""Import the whole GTFS feed, replacing what was stored, in one transaction."""

import io
import logging
import zipfile
from dataclasses import dataclass
from datetime import date

import httpx
from django.db import transaction

from . import gtfs, renfe
from .models import Area, FeedImport, Route, RouteStop, Station, Stop, TrainLine

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Result:
    ok: bool
    routes: int = 0
    stops: int = 0
    error: str = ""


def client() -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(30, read=120),
        headers={"User-Agent": "malaga-en-datos (open data collector)"},
        follow_redirects=True,
    )


def area_of(item_id: str, numbers: dict[str, str]) -> str | None:
    """ "4_149" -> "CTMAM"."""
    return numbers.get(item_id.split("_", 1)[0])


def store(feed: gtfs.Feed) -> Result:
    if not feed.areas or not feed.routes or not feed.stops:
        raise ValueError("the feed has no areas, routes or stops")
    numbers = {a.number: a.code for a in feed.areas}
    stops = [s for s in feed.stops if area_of(s.id, numbers)]
    stop_ids = {s.id for s in stops}
    route_ids = {r.id for r in feed.routes}
    with transaction.atomic():
        RouteStop.objects.all().delete()
        Route.objects.all().delete()
        Stop.objects.all().delete()
        Area.objects.exclude(code__in=[a.code for a in feed.areas]).delete()
        for a in feed.areas:
            Area.objects.update_or_create(
                code=a.code, defaults={"number": a.number, "name": a.name, "url": a.url}
            )
        Stop.objects.bulk_create(
            [
                Stop(id=s.id, area_id=area_of(s.id, numbers), name=s.name, lat=s.lat, lon=s.lon)
                for s in stops
            ],
            batch_size=2000,
        )
        Route.objects.bulk_create(
            [
                Route(
                    id=r.id,
                    area_id=r.area,
                    code=r.code,
                    name=r.name,
                    kind=r.kind,
                    colour=r.colour,
                    url=r.url,
                    weekday_trips=feed.weekday_trips.get(r.id, 0),
                    paths={d: p for (route, d), p in feed.paths.items() if route == r.id},
                )
                for r in feed.routes
            ],
            batch_size=500,
        )
        RouteStop.objects.bulk_create(
            (
                RouteStop(route_id=route, stop_id=stop, direction=direction, position=i)
                for (route, direction), pattern in feed.patterns.items()
                if route in route_ids
                for i, stop in enumerate(s for s in pattern if s in stop_ids)
            ),
            batch_size=5000,
        )
        FeedImport.objects.create(
            reference_day=feed.reference_day or date.today(),
            routes=len(feed.routes),
            stops=len(stops),
        )
    return Result(ok=True, routes=len(feed.routes), stops=len(stops))


def import_feed(http: httpx.Client | None = None, today: date | None = None) -> Result:
    try:
        with http or client() as c:
            response = c.get(gtfs.FEED)
            response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            feed = gtfs.read_feed(archive, today or date.today())
        result = store(feed)
    except (httpx.HTTPError, zipfile.BadZipFile, KeyError, ValueError) as error:
        log.warning("GTFS import failed: %s", error)
        return Result(ok=False, error=str(error) or type(error).__name__)
    log.info("GTFS: %s", result)
    return result


def store_timetable(timetable: renfe.Timetable) -> int:
    if not timetable.stations:
        raise ValueError("no Andalusian Cercanías stations in the timetable")
    with transaction.atomic():
        Station.objects.all().delete()
        TrainLine.objects.all().delete()
        Station.objects.bulk_create(
            Station(id=s.id, name=s.name, lat=s.lat, lon=s.lon, network=s.network)
            for s in timetable.stations
        )
        TrainLine.objects.bulk_create(
            TrainLine(network=line.network, code=line.code, colour=line.colour)
            for line in timetable.lines
        )
    return len(timetable.stations)


def import_stations(http: httpx.Client | None = None) -> Result:
    """Renfe Cercanías stations and lines in Andalucía. Keeps what was stored on failure."""
    try:
        with http or client() as c:
            response = c.get(renfe.TIMETABLE)
            response.raise_for_status()
            stations = store_timetable(renfe.read_timetable(response.content))
    except (httpx.HTTPError, zipfile.BadZipFile, KeyError, ValueError) as error:
        log.warning("Renfe timetable failed: %s", error)
        return Result(ok=False, error=str(error) or type(error).__name__)
    return Result(ok=True, stops=stations)
