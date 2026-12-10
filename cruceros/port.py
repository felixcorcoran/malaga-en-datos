"""Reading the Port of Málaga's cruise call forecast.

Parsing is pure; fetching takes an httpx client.

The port's page "Previsión de cruceros" (puertomalaga.com/es/prevision-cruceros/)
fills its table from a WordPress AJAX call, one month at a time. The answer is a
JSON list of rows; the first row is the header. Each cell packs several values
joined by <br>, and dates come as "dd/mm HH:MM" in local time, without a year.

Past months stay available (back to 2023 at least); ahead, only the current
month and sometimes the next are published. The passenger figure is the
ship's capacity, not how many people go ashore, and is sometimes missing.
"""

import html
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

MADRID = ZoneInfo("Europe/Madrid")
URL = "https://www.puertomalaga.com/wp-admin/admin-ajax.php"
ACTION = "get_prevision_turistas_by_date"
PAGE = "https://www.puertomalaga.com/es/prevision-cruceros/"

_BREAK = re.compile(r"<\s*/?\s*br\s*/?\s*>", re.IGNORECASE)
_WHEN = re.compile(r"^(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})$")


class PortError(Exception):
    """The forecast could not be read or made no sense."""


@dataclass(frozen=True)
class Call:
    ship: str
    flag: str
    cruise_line: str
    gross_tonnage: int | None
    length_m: float | None
    passengers: int | None
    agent: str
    arrival: datetime
    departure: datetime
    origin: str
    destination: str


@dataclass(frozen=True)
class Parsed:
    calls: list[Call]
    skipped: int


def _parts(cell: object) -> list[str]:
    text = html.unescape(str(cell or ""))
    return [" ".join(p.split()) for p in _BREAK.split(text)]


def _part(parts: list[str], i: int) -> str:
    return parts[i] if i < len(parts) else ""


def _int(text: str) -> int | None:
    digits = text.replace(".", "").replace(" ", "")
    return int(digits) if digits.isdigit() else None


def _float(text: str) -> float | None:
    try:
        return float(text.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _year_near(day: int, month: int, near: date) -> date:
    """The date with that day and month closest to `near` (the dates carry no year)."""
    candidates = []
    for year in (near.year - 1, near.year, near.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:
            continue
    if not candidates:
        raise ValueError(f"no such date {day}/{month}")
    return min(candidates, key=lambda d: abs((d - near).days))


def _when(text: str, near: date) -> datetime:
    match = _WHEN.match(text.strip())
    if not match:
        raise ValueError(f"unreadable time {text!r}")
    day, month, hour, minute = (int(g) for g in match.groups())
    found = _year_near(day, month, near)
    return datetime(found.year, found.month, found.day, hour, minute, tzinfo=MADRID)


def parse(text: str, month: date) -> Parsed:
    """Rows of the answer for `month` (any day of it), as calls with full dates."""
    try:
        rows = json.loads(text)
    except json.JSONDecodeError as error:
        raise PortError(f"not JSON: {error}") from error
    if not isinstance(rows, list):
        raise PortError("not a list of rows")
    calls, skipped = [], 0
    middle = month.replace(day=15)
    for row in rows[1:]:
        try:
            ship = _parts(row[0])
            size = _parts(row[1])
            times = _parts(row[4])
            route = _parts(row[5])
            passengers = _int(str(row[2]))
            arrival = _when(_part(times, 0), middle)
            departure = _when(_part(times, 1), arrival.date())
        except (IndexError, TypeError, ValueError):
            skipped += 1
            continue
        if not ship[0] or departure < arrival:
            skipped += 1
            continue
        calls.append(
            Call(
                ship=ship[0],
                flag=_part(ship, 1),
                cruise_line=_part(ship, 2),
                gross_tonnage=_int(_part(size, 0)),
                length_m=_float(_part(size, 1)),
                passengers=passengers,
                agent=" ".join(str(row[3]).split()),
                arrival=arrival,
                departure=departure,
                origin=_part(route, 0),
                destination=_part(route, 1),
            )
        )
    return Parsed(calls, skipped)


def client() -> httpx.Client:
    return httpx.Client(
        timeout=30,
        headers={"User-Agent": "malaga-en-datos (open data collector)"},
        follow_redirects=True,
    )


def fetch(http: httpx.Client, month: date) -> str:
    """The raw answer for one month."""
    try:
        response = http.post(URL, data={"action": ACTION, "date": f"{month:%m/%Y}"})
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise PortError(f"{month:%m/%Y}: {error}") from error
    return response.text
