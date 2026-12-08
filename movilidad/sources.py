"""Reading Málaga's open data files. Parsing is pure; fetching takes an httpx client.

Files (datosabiertos.malaga.eu, CC BY 4.0):
- aparcamientos/ocupappublicosmun/ocupappublicosmun.csv: free spaces per car park.
  No timestamp in the file; the HTTP Last-Modified header says when it changed.
- aparcamientos/ocupappublicosmun/catalogo.csv: names and places. Not every car
  park with readings is in it.
- transporte/EMT/EMTlineasUbicaciones/lineasyubicaciones.csv: bus positions, with
  a local time (Europe/Madrid) per row.
"""

import csv
import io
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings

log = logging.getLogger(__name__)

MADRID = ZoneInfo("Europe/Madrid")
CAR_PARKS = "aparcamientos/ocupappublicosmun/ocupappublicosmun.csv"
CAR_PARK_CATALOGUE = "aparcamientos/ocupappublicosmun/catalogo.csv"
BUSES = "transporte/EMT/EMTlineasUbicaciones/lineasyubicaciones.csv"


class SourceError(Exception):
    """The file could not be read or made no sense."""


@dataclass(frozen=True)
class Occupancy:
    code: str
    free_spaces: int


@dataclass(frozen=True)
class CarParkInfo:
    code: str
    name: str
    address: str
    latitude: float | None
    longitude: float | None


@dataclass(frozen=True)
class Position:
    bus: str
    line: str
    direction: int
    latitude: float
    longitude: float
    last_stop: str
    observed_at: datetime


@dataclass
class Parsed[T]:
    rows: list[T] = field(default_factory=list)
    skipped: int = 0


def _reader(text: str) -> csv.DictReader[str]:
    return csv.DictReader(io.StringIO(text.lstrip("﻿")))


def parse_car_parks(text: str) -> Parsed[Occupancy]:
    parsed: Parsed[Occupancy] = Parsed()
    for row in _reader(text):
        try:
            code = row["id"].strip()
            free = int(row["libres"])
            if not code or free < 0:
                raise ValueError(row)
        except (KeyError, TypeError, ValueError):
            parsed.skipped += 1
            continue
        parsed.rows.append(Occupancy(code, free))
    return parsed


def _coordinate(value: str | None) -> float | None:
    try:
        number = float(value or "")
    except ValueError:
        return None
    return number or None


def _tidy_address(address: str) -> str:
    # The catalogue glues the city to the street: "Calle CervantesMálaga".
    address = " ".join(address.split())
    if address.endswith("Málaga") and not address.endswith(" Málaga"):
        address = address.removesuffix("Málaga").rstrip(" -") + ", Málaga"
    return address


def parse_catalogue(text: str) -> list[CarParkInfo]:
    found = []
    for row in _reader(text):
        code = (row.get("id") or "").strip()
        if not code:
            continue
        found.append(
            CarParkInfo(
                code=code,
                name=(row.get("nombre") or "").strip(),
                address=_tidy_address(row.get("direccion") or ""),
                latitude=_coordinate(row.get("latitude")),
                longitude=_coordinate(row.get("longitude")),
            )
        )
    return found


def _line(value: str) -> str:
    # "1.0" -> "1"; lines with letters ("C1", "N2") stay as they are.
    value = value.strip()
    return value.removesuffix(".0") if value.endswith(".0") else value


def parse_buses(text: str) -> Parsed[Position]:
    parsed: Parsed[Position] = Parsed()
    for row in _reader(text):
        try:
            position = Position(
                bus=row["codBus"].strip(),
                line=_line(row["codLinea"]),
                direction=int(row["sentido"]),
                latitude=float(row["lat"]),
                longitude=float(row["lon"]),
                last_stop=(row.get("codParIni") or "").strip(),
                observed_at=datetime.fromisoformat(row["last_update"]).replace(tzinfo=MADRID),
            )
            if not position.bus or not position.line:
                raise ValueError(row)
            if not (35 < position.latitude < 38 and -6 < position.longitude < -3):
                raise ValueError("outside Málaga")
        except (KeyError, TypeError, ValueError):
            parsed.skipped += 1
            continue
        parsed.rows.append(position)
    return parsed


# ----------------------------------------------------------------- fetching


def client() -> httpx.Client:
    return httpx.Client(
        base_url=settings.OPEN_DATA_BASE + "/",
        timeout=20,
        headers={"User-Agent": "malaga-en-datos (open data collector)"},
        follow_redirects=True,
    )


@dataclass(frozen=True)
class Download:
    text: str
    last_modified: datetime | None


# The portal answers 503 when asked several things in a row; a short wait helps.
RETRY_STATUSES = {429, 502, 503, 504}
RETRY_WAITS = (2.0, 5.0)


def get(http: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
    """GET with a couple of retries on busy answers. Raises SourceError."""
    for wait in (*RETRY_WAITS, None):
        try:
            response = http.get(url, **kwargs)
            if response.status_code in RETRY_STATUSES and wait is not None:
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as error:
            raise SourceError(f"{url}: HTTP {error.response.status_code}") from error
        except httpx.HTTPError as error:
            if wait is None:
                raise SourceError(f"{url}: {error}") from error
            time.sleep(wait)
    raise AssertionError("unreachable")


def download(http: httpx.Client, path: str) -> Download:
    response = get(http, path)
    header = response.headers.get("last-modified")
    try:
        last_modified = parsedate_to_datetime(header) if header else None
    except (TypeError, ValueError):
        last_modified = None
    return Download(response.content.decode("utf-8", errors="replace"), last_modified)
