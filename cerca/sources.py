"""The city's point layers, read into one shape. Parsing is pure.

Files (datosabiertos.malaga.eu, CC BY 4.0), all in WGS84 (EPSG:4326). Contact
fields (emails, phones of the people in charge) are never read.
"""

import csv
import io
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .models import Place

Layer = Place.Layer


@dataclass(frozen=True)
class PlaceRow:
    source_id: str
    name: str
    latitude: float
    longitude: float
    detail: str = ""
    address: str = ""
    hours: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Parsed:
    rows: list[PlaceRow] = field(default_factory=list)
    skipped: int = 0


_SMALL_WORDS = {"de", "del", "la", "las", "los", "el", "y", "e", "a", "en"}


def tidy(text: str | None) -> str:
    """Spaces squeezed; ALL-CAPS text turned into ordinary capitals."""
    text = " ".join((text or "").replace("_ ", ", ").split()).strip(" ,")
    if text and text == text.upper() and any(c.isalpha() for c in text):
        words = text.lower().split(" ")
        text = " ".join(
            w if i and w in _SMALL_WORDS else w[:1].upper() + w[1:] for i, w in enumerate(words)
        )
    return text


def _in_malaga(lat: float, lon: float) -> bool:
    return 36.5 < lat < 36.95 and -4.75 < lon < -4.2


def _features(text: str) -> list[dict[str, Any]]:
    data = json.loads(text)
    features: list[dict[str, Any]] = data.get("features") or []
    return features


Fields = dict[str, Any]


def _geojson(text: str, build: Callable[[Fields], Fields]) -> Parsed:
    parsed = Parsed()
    for feature in _features(text):
        try:
            lon, lat = feature["geometry"]["coordinates"][:2]
            fields = build(feature["properties"] or {})
            row = PlaceRow(latitude=float(lat), longitude=float(lon), **fields)
            if not _in_malaga(row.latitude, row.longitude):
                raise ValueError("outside Málaga")
        except (KeyError, TypeError, ValueError):
            parsed.skipped += 1
            continue
        parsed.rows.append(row)
    return parsed


def _id(value: object) -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        raise ValueError("no id")
    return text


def parse_defibrillators(text: str) -> Parsed:
    """Fixed defibrillators. The ones on EMT buses come without an id and move,
    so they are skipped."""

    def build(p: Fields) -> Fields:
        always = str(p.get("VEINTICUATROHORAS") or "").strip().lower() in {"si", "sí", "yes"}
        return dict(
            source_id=_id(p.get("id")),
            name=tidy(p.get("descripcion")) or "Desfibrilador",
            address=tidy(p.get("direccion")),
            hours="24 horas" if always else tidy(p.get("horarios")),
            extra={"always_open": always},
        )

    return _geojson(text, build)


def parse_bike_parking(text: str) -> Parsed:
    def build(p: Fields) -> Fields:
        spaces = str(p.get("NROPLAZAS") or "").strip()
        return dict(
            source_id=_id(p.get("ID")),
            name="Aparcabicis",
            detail=tidy(p.get("DESCRIPCION")),
            address=tidy(p.get("DIRECCION")),
            extra={"spaces": int(spaces)} if spaces.isdigit() else {},
        )

    return _geojson(text, build)


def parse_taxi_ranks(text: str) -> Parsed:
    def build(p: Fields) -> Fields:
        # "PT-73 ARMENGUAL DE LA MOTA" -> "Armengual de la Mota"
        name = re.sub(r"^PT-\d+\s*", "", str(p.get("NOMBRE") or ""))
        return dict(
            source_id=_id(p.get("ID")),
            name=tidy(name) or "Parada de taxi",
            detail=tidy(p.get("DESCRIPCION")),
            address=tidy(p.get("DIRECCION")),
            hours=tidy(p.get("HORARIOS")),
        )

    return _geojson(text, build)


def parse_wifi(text: str) -> Parsed:
    def build(p: Fields) -> Fields:
        return dict(
            source_id=_id(p.get("ID_EQUIPAMIENTO")),
            name=tidy(p.get("TOOLTIP")) or "Wifi municipal",
        )

    return _geojson(text, build)


def _line_key(line: str) -> tuple[int, str]:
    return (int(line), "") if line.isdigit() else (10_000, line)


def parse_bus_stops(text: str) -> Parsed:
    """One row per stop and line in the file; one place per stop, with its lines."""
    stops: dict[str, PlaceRow] = {}
    lines: dict[str, set[str]] = {}
    parsed = Parsed()
    for row in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
        try:
            code = _id(row["codParada"])
            lat, lon = float(row["lat"]), float(row["lon"])
            if not _in_malaga(lat, lon):
                raise ValueError("outside Málaga")
        except (KeyError, TypeError, ValueError):
            parsed.skipped += 1
            continue
        stops.setdefault(
            code,
            PlaceRow(
                source_id=code,
                name=tidy(row.get("nombreParada")) or f"Parada {code}",
                latitude=lat,
                longitude=lon,
                address=tidy(row.get("direccion")),
            ),
        )
        line = (row.get("userCodLinea") or "").strip()
        if line:
            lines.setdefault(code, set()).add(line)
    for code, stop in stops.items():
        served = sorted(lines.get(code, set()), key=_line_key)
        parsed.rows.append(PlaceRow(**{**stop.__dict__, "extra": {"code": code, "lines": served}}))
    return parsed


@dataclass(frozen=True)
class LayerSource:
    url: str  # relative to OPEN_DATA_BASE, or absolute
    parse: Callable[[str], Parsed]


LAYERS: dict[str, LayerSource] = {
    Layer.BUS_STOP: LayerSource(
        "transporte/EMT/EMTLineasYParadas/lineasyparadas.csv", parse_bus_stops
    ),
    Layer.DEFIBRILLATOR: LayerSource(
        # The only one of these files outside /recursos.
        "https://datosabiertos.malaga.eu/dataset/a455c822-e695-4fc4-abc9-b18f50a59a3a/resource/"
        "467c375a-8a74-40d7-a765-d5d160e13fe3/download/da_desfibriladores-4326.geojson",
        parse_defibrillators,
    ),
    Layer.BIKE_PARKING: LayerSource(
        "transporte/trafico/da_aparcamientosBici-4326.geojson", parse_bike_parking
    ),
    Layer.TAXI_RANK: LayerSource(
        "transporte/paradasTaxis/da_transporte_paradasTaxi-4326.geojson", parse_taxi_ranks
    ),
    Layer.WIFI: LayerSource(
        "urbanismoEInfraestructura/sedesWifi/da_sedesWifi-4326.geojson", parse_wifi
    ),
}
