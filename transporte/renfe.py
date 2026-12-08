"""Renfe Cercanías in Andalucía: stations from the timetable, trains live.

Renfe publishes, under CC BY 4.0 (data.renfe.com):
- the Cercanías timetable as GTFS, updated daily:
  https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip
  ``route_id`` starts with the network (núcleo): 30 Sevilla, 31 Cádiz, 32 Málaga.
- GTFS-realtime, as JSON, refreshed every few seconds:
  https://gtfsrt.renfe.com/vehicle_positions.json (where each train is) and
  https://gtfsrt.renfe.com/trip_updates.json (how late each trip runs).

Neither feed says which network a live train belongs to, so each station is
tied to its network from the timetable, and each train to the network of the
station it is at or heading to. Parsing is pure and works on the decoded files.
"""

import csv
import io
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

TIMETABLE = "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip"
POSITIONS = "https://gtfsrt.renfe.com/vehicle_positions.json"
UPDATES = "https://gtfsrt.renfe.com/trip_updates.json"
NETWORKS = {"30": "Sevilla", "31": "Cádiz", "32": "Málaga"}


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    lat: float
    lon: float
    network: str


@dataclass(frozen=True)
class Line:
    network: str
    code: str  # C1, T1...
    colour: str  # "#4a8ccc", or "" when the timetable has none


@dataclass(frozen=True)
class Timetable:
    stations: list[Station]
    lines: list[Line]


def _rows(archive: zipfile.ZipFile, name: str) -> Iterable[dict[str, str]]:
    """Rows with keys and values stripped: Renfe pads its columns with spaces."""
    with archive.open(name) as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig"))
        header = [h.strip() for h in next(reader)]
        for row in reader:
            yield dict(zip(header, (v.strip() for v in row), strict=False))


def read_timetable(data: bytes) -> Timetable:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        lines: dict[tuple[str, str], Line] = {}
        for r in _rows(archive, "routes.txt"):
            network = r["route_id"][:2]
            if network in NETWORKS:
                colour = r.get("route_color", "")
                key = (network, r["route_short_name"])
                lines[key] = Line(
                    network, r["route_short_name"], f"#{colour.lower()}" if colour else ""
                )

        trips = {
            r["trip_id"]: r["route_id"][:2]
            for r in _rows(archive, "trips.txt")
            if r["route_id"][:2] in NETWORKS
        }
        networks: dict[str, set[str]] = defaultdict(set)
        # stop_times is large (hundreds of MB): read it as plain lines.
        with archive.open("stop_times.txt") as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig")
            header = [h.strip() for h in text.readline().split(",")]
            trip_at, stop_at = header.index("trip_id"), header.index("stop_id")
            for line in text:
                parts = line.split(",")
                of_trip = trips.get(parts[trip_at].strip())
                if of_trip:
                    networks[parts[stop_at].strip()].add(of_trip)

        stations = [
            Station(
                r["stop_id"],
                r["stop_name"],
                float(r["stop_lat"]),
                float(r["stop_lon"]),
                min(networks[r["stop_id"]]),
            )
            for r in _rows(archive, "stops.txt")
            if r["stop_id"] in networks
        ]
    return Timetable(stations, sorted(lines.values(), key=lambda line: (line.network, line.code)))


@dataclass(frozen=True)
class Train:
    vehicle: str
    line: str  # C1, T1...
    network: str
    lat: float
    lon: float
    status: str  # STOPPED_AT, INCOMING_AT or IN_TRANSIT_TO
    station_id: str
    delay: int | None  # seconds late; negative when early
    seen_at: datetime

    @property
    def delay_minutes(self) -> int | None:
        return round(self.delay / 60) if self.delay is not None else None

    @property
    def network_name(self) -> str:
        return NETWORKS.get(self.network, "")


def read_delays(updates: dict[str, Any]) -> dict[str, int]:
    """Seconds late per trip."""
    delays = {}
    for entity in updates.get("entity") or []:
        update = entity.get("tripUpdate") or {}
        trip = (update.get("trip") or {}).get("tripId")
        delay: Any = update.get("delay")
        if delay is None:
            times = update.get("stopTimeUpdate") or []
            delay = (
                ((times[0].get("arrival") or times[0].get("departure") or {}).get("delay"))
                if times
                else None
            )
        if trip and delay is not None:
            delays[trip] = int(delay)
    return delays


def read_trains(
    positions: dict[str, Any], delays: dict[str, int], station_networks: dict[str, str]
) -> list[Train]:
    """The trains at or heading to one of the given stations."""
    trains = []
    for entity in positions.get("entity") or []:
        vehicle = entity.get("vehicle") or {}
        position = vehicle.get("position")
        station = str(vehicle.get("stopId") or "")
        network = station_networks.get(station)
        if not position or network is None:
            continue
        label = str((vehicle.get("vehicle") or {}).get("label") or "")
        trip = str((vehicle.get("trip") or {}).get("tripId") or "")
        try:
            seen_at = datetime.fromtimestamp(int(vehicle.get("timestamp") or 0), UTC)
            trains.append(
                Train(
                    vehicle=str((vehicle.get("vehicle") or {}).get("id") or label),
                    line=label.split("-", 1)[0],
                    network=network,
                    lat=float(position["latitude"]),
                    lon=float(position["longitude"]),
                    status=str(vehicle.get("currentStatus") or "IN_TRANSIT_TO"),
                    station_id=station,
                    delay=delays.get(trip),
                    seen_at=seen_at,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(trains, key=lambda t: (t.network, t.line, t.vehicle))
