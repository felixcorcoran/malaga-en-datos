"""What is near a point. The layers are a few thousand points: a box query on
indexed coordinates and exact distances in Python are enough (see ADR 0008)."""

import math
from dataclasses import dataclass

from .models import Place

EARTH_RADIUS_M = 6_371_000
METRES_PER_DEGREE = 111_320
# The city's limits, roughly: a point outside gets no search.
MALAGA = {"south": 36.60, "north": 36.86, "west": -4.65, "east": -4.25}


def in_malaga(lat: float, lon: float) -> bool:
    return MALAGA["south"] < lat < MALAGA["north"] and MALAGA["west"] < lon < MALAGA["east"]


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Near:
    place: Place
    metres: int


@dataclass(frozen=True)
class LayerNear:
    layer: str
    label: str
    places: list[Near]


def nearby(lat: float, lon: float, radius_m: int = 800, per_layer: int = 5) -> list[LayerNear]:
    d_lat = radius_m / METRES_PER_DEGREE
    d_lon = radius_m / (METRES_PER_DEGREE * math.cos(math.radians(lat)))
    candidates = Place.objects.filter(
        latitude__range=(lat - d_lat, lat + d_lat), longitude__range=(lon - d_lon, lon + d_lon)
    )
    by_layer: dict[str, list[Near]] = {}
    for place in candidates:
        metres = distance_m(lat, lon, place.latitude, place.longitude)
        if metres <= radius_m:
            by_layer.setdefault(place.layer, []).append(Near(place, round(metres)))
    return [
        LayerNear(
            layer,
            label,
            sorted(by_layer.get(layer, []), key=lambda n: (n.metres, n.place.name))[:per_layer],
        )
        for layer, label in Place.Layer.choices
    ]
