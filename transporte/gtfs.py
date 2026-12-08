"""The metropolitan bus network of Andalucía, from one GTFS feed.

The Red de Consorcios de Transporte de Andalucía publishes the timetables of
its nine metropolitan areas as a single GTFS file, updated daily:
https://api.ctan.es/v1/datos/UNIFICADO/gtfs.zip (about 5 MB). Ids carry the
consortium's number first: route "4_1" is line 1 of consortium 4 (Málaga),
stop "4_149" its stop 149, the same ids its JSON API uses.

Reading is pure: each function takes the rows of one file, as dictionaries.
"""

import csv
import io
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta

FEED = "https://api.ctan.es/v1/datos/UNIFICADO/gtfs.zip"
# Points kept per direction when drawing a route: enough for a map.
MAX_PATH_POINTS = 200

Row = dict[str, str]

# Shorter names than the agency names in the feed.
AREAS = {
    "CTMAS": ("1", "Área de Sevilla"),
    "CMTBC": ("2", "Bahía de Cádiz"),
    "CTAG": ("3", "Área de Granada"),
    "CTMAM": ("4", "Área de Málaga"),
    "CTMCG": ("5", "Campo de Gibraltar"),
    "CTAL": ("6", "Área de Almería"),
    "CTJA": ("7", "Área de Jaén"),
    "CTMAC": ("8", "Área de Córdoba"),
    "CTHU": ("9", "Costa de Huelva"),
}

KINDS = {"3": "bus", "4": "boat"}


@dataclass(frozen=True)
class Area:
    code: str
    number: str  # the consortium's number in ids and in the JSON API
    name: str
    url: str


@dataclass(frozen=True)
class Route:
    id: str
    area: str
    code: str
    name: str
    kind: str
    colour: str
    url: str


@dataclass(frozen=True)
class Stop:
    id: str
    name: str
    lat: float
    lon: float


@dataclass
class Feed:
    areas: list[Area] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    stops: list[Stop] = field(default_factory=list)
    # (route, direction) -> stop ids in order, from its longest trip
    patterns: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    # (route, direction) -> [(lat, lon), ...]
    paths: dict[tuple[str, str], list[tuple[float, float]]] = field(default_factory=dict)
    # route -> trips on the reference weekday, both directions
    weekday_trips: dict[str, int] = field(default_factory=dict)
    reference_day: date | None = None


def _clean(row: Row) -> Row:
    # agency.txt has a header with a stray space (" agency_name").
    return {k.strip(): (v or "").strip() for k, v in row.items() if k is not None}


def read_areas(rows: Iterable[Row]) -> list[Area]:
    areas = []
    for raw in rows:
        row = _clean(raw)
        code = row["agency_id"]
        number, name = AREAS.get(code, ("", row["agency_name"]))
        if number:
            areas.append(Area(code, number, name, row.get("agency_url", "")))
    return areas


def split_name(short: str, long: str) -> tuple[str, str]:
    """Sevilla writes "1061" / "M-106 Carmona - El Viso": the public code is in the name."""
    first, _, rest = long.partition(" ")
    if first.startswith("M-") and rest and any(c.isdigit() for c in first):
        return first, rest.strip()
    return short or first, long


def tidy_colour(text: str) -> str:
    text = text.strip().lstrip("#").upper()
    is_hex = len(text) == 6 and all(c in "0123456789ABCDEF" for c in text)
    return f"#{text}" if is_hex else ""


def read_routes(rows: Iterable[Row], areas: Iterable[str]) -> list[Route]:
    known = set(areas)
    routes = []
    for raw in rows:
        row = _clean(raw)
        if row["agency_id"] not in known:
            continue
        code, name = split_name(row["route_short_name"], row["route_long_name"])
        routes.append(
            Route(
                id=row["route_id"],
                area=row["agency_id"],
                code=code,
                name=" ".join(name.split()),
                kind=KINDS.get(row["route_type"], "bus"),
                colour=tidy_colour(row.get("route_color", "")),
                url=row.get("route_url", ""),
            )
        )
    return routes


def read_stops(rows: Iterable[Row]) -> list[Stop]:
    stops = []
    for raw in rows:
        row = _clean(raw)
        try:
            lat, lon = float(row["stop_lat"]), float(row["stop_lon"])
        except ValueError:
            continue
        if not (35 < lat < 39 and -8 < lon < -1):  # outside Andalucía: a broken point
            continue
        stops.append(Stop(row["stop_id"], " ".join(row["stop_name"].split()), lat, lon))
    return stops


@dataclass(frozen=True)
class Trip:
    route: str
    service: str
    direction: str
    shape: str


def read_trips(rows: Iterable[Row]) -> dict[str, Trip]:
    trips = {}
    for raw in rows:
        row = _clean(raw)
        trips[row["trip_id"]] = Trip(
            row["route_id"], row["service_id"], row.get("direction_id") or "0", row["shape_id"]
        )
    return trips


def read_patterns(
    stop_times: Iterable[Row], trips: dict[str, Trip]
) -> dict[tuple[str, str], list[str]]:
    """Per route and direction, the stops of its trip with the most stops."""
    by_trip: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for raw in stop_times:
        trip_id = (raw.get("trip_id") or "").strip()
        if trip_id in trips:
            by_trip[trip_id].append((int(raw["stop_sequence"]), raw["stop_id"].strip()))
    patterns: dict[tuple[str, str], list[str]] = {}
    for trip_id, stops in by_trip.items():
        trip = trips[trip_id]
        key = (trip.route, trip.direction)
        if len(stops) > len(patterns.get(key, [])):
            patterns[key] = [stop for _, stop in sorted(stops)]
    return patterns


def thin(
    points: list[tuple[float, float]], keep: int = MAX_PATH_POINTS
) -> list[tuple[float, float]]:
    """At most ``keep`` points, always with the first and the last."""
    if len(points) <= keep:
        return points
    step = (len(points) - 1) / (keep - 1)
    return [points[round(i * step)] for i in range(keep)]


def read_paths(
    shapes: Iterable[Row], trips: dict[str, Trip]
) -> dict[tuple[str, str], list[tuple[float, float]]]:
    wanted: dict[str, tuple[str, str]] = {}
    for trip in trips.values():
        wanted.setdefault(trip.shape, (trip.route, trip.direction))
    points: dict[str, list[tuple[int, float, float]]] = defaultdict(list)
    for raw in shapes:
        shape = (raw.get("shape_id") or "").strip()
        if shape in wanted:
            points[shape].append(
                (
                    int(raw["shape_pt_sequence"]),
                    float(raw["shape_pt_lat"]),
                    float(raw["shape_pt_lon"]),
                )
            )
    paths: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for shape, found in points.items():
        key = wanted[shape]
        line = [(round(lat, 5), round(lon, 5)) for _, lat, lon in sorted(found)]
        if len(line) > len(paths.get(key, [])):
            paths[key] = thin(line)
    return paths


def next_weekday(today: date, weekday: int = 2) -> date:
    """The next Wednesday (by default) after today: a normal working day."""
    return today + timedelta(days=(weekday - today.weekday() - 1) % 7 + 1)


DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def services_on(day: date, calendar: Iterable[Row], exceptions: Iterable[Row]) -> set[str]:
    stamp = day.strftime("%Y%m%d")
    running = set()
    for raw in calendar:
        row = _clean(raw)
        if row["start_date"] <= stamp <= row["end_date"] and row[DAYS[day.weekday()]] == "1":
            running.add(row["service_id"])
    for raw in exceptions:
        row = _clean(raw)
        if row["date"] != stamp:
            continue
        if row["exception_type"] == "1":
            running.add(row["service_id"])
        elif row["exception_type"] == "2":
            running.discard(row["service_id"])
    return running


def count_trips(trips: dict[str, Trip], services: set[str]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for trip in trips.values():
        if trip.service in services:
            counts[trip.route] += 1
    return dict(counts)


def open_file(archive: zipfile.ZipFile, name: str) -> Iterator[Row]:
    with archive.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig"))


def read_feed(archive: zipfile.ZipFile, today: date) -> Feed:
    feed = Feed()
    feed.areas = read_areas(open_file(archive, "agency.txt"))
    feed.routes = read_routes(open_file(archive, "routes.txt"), (a.code for a in feed.areas))
    feed.stops = read_stops(open_file(archive, "stops.txt"))
    routes = {r.id for r in feed.routes}
    trips = {
        k: t for k, t in read_trips(open_file(archive, "trips.txt")).items() if t.route in routes
    }
    feed.patterns = read_patterns(open_file(archive, "stop_times.txt"), trips)
    feed.paths = read_paths(open_file(archive, "shapes.txt"), trips)
    feed.reference_day = next_weekday(today)
    names = set(archive.namelist())
    exceptions = open_file(archive, "calendar_dates.txt") if "calendar_dates.txt" in names else []
    calendar = open_file(archive, "calendar.txt") if "calendar.txt" in names else []
    feed.weekday_trips = count_trips(
        trips, services_on(feed.reference_day, list(calendar), list(exceptions))
    )
    return feed
