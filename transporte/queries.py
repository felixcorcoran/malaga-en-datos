"""Stops near a point, for "Cerca de ti"."""

import math
from dataclasses import dataclass

from django.db.models import Prefetch

from cerca.nearby import METRES_PER_DEGREE, distance_m

from .models import Route, Stop


@dataclass(frozen=True)
class NearStop:
    stop: Stop
    metres: int
    routes: list[Route]


def stops_near(lat: float, lon: float, radius_m: int = 800, limit: int = 5) -> list[NearStop]:
    d_lat = radius_m / METRES_PER_DEGREE
    d_lon = radius_m / (METRES_PER_DEGREE * math.cos(math.radians(lat)))
    candidates = Stop.objects.filter(
        lat__range=(lat - d_lat, lat + d_lat), lon__range=(lon - d_lon, lon + d_lon)
    ).prefetch_related(Prefetch("routes", queryset=Route.objects.defer("paths")))
    found = []
    for stop in candidates:
        metres = distance_m(lat, lon, stop.lat, stop.lon)
        routes = sorted({r.id: r for r in stop.routes.all()}.values(), key=lambda r: r.code)
        if metres <= radius_m and routes:
            found.append(NearStop(stop, round(metres), routes))
    return sorted(found, key=lambda n: n.metres)[:limit]
