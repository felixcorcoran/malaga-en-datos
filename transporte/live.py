"""Live data: the next departures from a consortium stop, and Cercanías trains.

The next departures from a stop are asked live from the consortia's JSON API.

GET https://api.ctan.es/v1/Consorcios/{area}/paradas/{stop}/servicios
    ?horaIni=dd-mm-yyyy+HH:MM&horaFin=dd-mm-yyyy+HH:MM
answers {"servicios": [{"idLinea", "linea", "servicio": "HH:MM", "destino", ...}]}.
They are timetabled times, not real-time positions. Answers are cached for a
minute, so a busy stop page does not ask the API on every visit.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from django.core.cache import cache

from . import renfe
from .models import Station

log = logging.getLogger(__name__)

API = "https://api.ctan.es/v1/Consorcios"
MADRID = ZoneInfo("Europe/Madrid")
WINDOW = timedelta(minutes=60)
CACHE_SECONDS = 60


@dataclass(frozen=True)
class Departure:
    time: str
    line: str
    route_id: str
    destination: str


def _stamp(moment: datetime) -> str:
    return moment.strftime("%d-%m-%Y %H:%M")


def parse(body: dict[str, Any], area: str) -> list[Departure]:
    departures = []
    for item in body.get("servicios") or []:
        try:
            departures.append(
                Departure(
                    time=str(item["servicio"]).strip(),
                    line=str(item["linea"]).strip(),
                    route_id=f"{area}_{item['idLinea']}",
                    destination=" ".join(str(item.get("destino") or "").split()),
                )
            )
        except (KeyError, TypeError):
            continue
    return sorted(departures, key=lambda d: d.time)


def next_departures(
    area: str, stop: str, now: datetime | None = None, http: httpx.Client | None = None
) -> list[Departure] | None:
    """None when the API could not be asked; an empty list when nothing leaves."""
    key = f"departures:{area}:{stop}"
    cached = cache.get(key)
    if cached is not None:
        return list(cached)
    start = (now or datetime.now(MADRID)).astimezone(MADRID)
    params = {"horaIni": _stamp(start), "horaFin": _stamp(start + WINDOW)}
    try:
        with http or httpx.Client(timeout=8) as c:
            response = c.get(f"{API}/{area}/paradas/{stop}/servicios", params=params)
            response.raise_for_status()
            departures = parse(response.json(), area)
    except (httpx.HTTPError, ValueError) as error:
        log.warning("departures %s/%s failed: %s", area, stop, error)
        return None
    cache.set(key, departures, CACHE_SECONDS)
    return departures


TRAINS_CACHE_SECONDS = 20


def trains(http: httpx.Client | None = None) -> list[renfe.Train] | None:
    """Cercanías trains in Andalucía right now; None when Renfe could not be asked."""
    cached = cache.get("trains")
    if cached is not None:
        return list(cached)
    networks = dict(Station.objects.values_list("id", "network"))
    try:
        with http or httpx.Client(timeout=8) as c:
            positions = c.get(renfe.POSITIONS)
            positions.raise_for_status()
            updates = c.get(renfe.UPDATES)
            # Delays are a bonus: without them the trains still show.
            delays = renfe.read_delays(updates.json()) if updates.is_success else {}
            found = renfe.read_trains(positions.json(), delays, networks)
    except (httpx.HTTPError, ValueError) as error:
        log.warning("Renfe trains failed: %s", error)
        return None
    cache.set("trains", found, TRAINS_CACHE_SECONDS)
    return found
