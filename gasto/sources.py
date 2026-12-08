"""The city's approved budgets, one CSV per year, found through the portal's
CKAN API (dataset `presupuestos-<year>`). Parsing is pure."""

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import httpx

from movilidad.sources import SourceError, get

API = "https://datosabiertos.malaga.eu/api/3/action/package_show"
FIRST_YEAR = 2011


@dataclass(frozen=True)
class Line:
    kind: str
    entity: str
    organic: str
    programme: str
    economic: str
    amount: Decimal


@dataclass
class Parsed:
    year: int | None = None
    rows: list[Line] = field(default_factory=list)
    skipped: int = 0


def _key(name: str) -> str:
    # Some years write ORGÁNICO, others ORGANICO.
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain.strip().upper()


def amount(text: str) -> Decimal:
    """ "   1275,00" -> 1275.00; 350000 -> 350000."""
    value = text.strip().replace(" ", "")
    if "," in value:
        value = value.replace(".", "").replace(",", ".")
    try:
        return Decimal(value)
    except InvalidOperation as error:
        raise ValueError(text) from error


def _code(text: str | None) -> str:
    return (text or "").strip()


def parse_budget(text: str) -> Parsed:
    parsed = Parsed()
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    header = [_key(h) for h in next(reader, [])]
    for values in reader:
        row = dict(zip(header, values, strict=False))
        try:
            kind = _code(row["TIPO"])
            if kind not in {"G", "I"}:
                raise ValueError(kind)
            programme = _code(row.get("PROGRAMA"))
            line = Line(
                kind=kind,
                entity=_code(row["ENTIDAD"]),
                organic=_code(row.get("ORGANICO")).zfill(2),
                # Some years lose the leading zero: 111 is programme 0111.
                programme=programme.zfill(4) if programme else "",
                economic=_code(row["ECONOMICO"]),
                amount=amount(row["IMPORTE"]),
            )
            if not line.entity or not line.economic:
                raise ValueError(row)
            parsed.year = parsed.year or int(row["EJERCICIO"])
        except (KeyError, ValueError):
            parsed.skipped += 1
            continue
        parsed.rows.append(line)
    return parsed


def find_csv(http: httpx.Client, year: int) -> str | None:
    """The URL of a year's budget CSV, or None if the portal has no such year."""
    try:
        response = get(http, API, params={"id": f"presupuestos-{year}"})
    except SourceError as error:
        if isinstance(error.__cause__, httpx.HTTPStatusError) and (
            error.__cause__.response.status_code == 404
        ):
            return None
        raise
    try:
        resources = response.json()["result"]["resources"]
    except (ValueError, KeyError) as error:
        raise SourceError(f"presupuestos-{year}: {error}") from error
    return next((r["url"] for r in resources if str(r.get("format", "")).upper() == "CSV"), None)
