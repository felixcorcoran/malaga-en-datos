"""The history this site keeps, as CSV files anyone can download.

Files stay small enough for a serverless response (Vercel caps them at a few
MB): car park readings go one car park and one month at a time.
"""

import csv
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import Min

from andalucia.models import Accounts, AccountsYear, Amount
from gasto.classification import POLICIES
from movilidad.models import BusLineHour, CarPark, CarParkReading

MADRID = ZoneInfo("Europe/Madrid")


class Echo:
    """A file-like object whose write returns the line, for streaming CSV."""

    def write(self, value: str) -> str:
        return value


def csv_lines(rows: Iterable[Iterable[Any]]) -> Iterator[str]:
    writer = csv.writer(Echo())
    for row in rows:
        yield writer.writerow(row)


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, 1, tzinfo=MADRID)
    end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=MADRID)
    return start, end


def months_since(first: datetime | None, today: date) -> list[str]:
    """ "2026-12", "2026-11", ... newest first, from the first month with data."""
    if first is None:
        return []
    first = first.astimezone(MADRID)
    year, month = today.year, today.month
    months = []
    while (year, month) >= (first.year, first.month):
        months.append(f"{year}-{month:02d}")
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months


def first_reading() -> datetime | None:
    first: datetime | None = CarParkReading.objects.aggregate(first=Min("observed_at"))["first"]
    return first


def first_bus_hour() -> datetime | None:
    first: datetime | None = BusLineHour.objects.aggregate(first=Min("hour"))["first"]
    return first


def car_park_rows(car_park: CarPark, year: int, month: int) -> Iterator[list[Any]]:
    start, end = month_bounds(year, month)
    yield ["aparcamiento", "hora", "plazas_libres"]
    readings = (
        CarParkReading.objects.filter(
            car_park=car_park, observed_at__gte=start, observed_at__lt=end
        )
        .order_by("observed_at")
        .values_list("observed_at", "free_spaces")
    )
    for observed_at, free in readings.iterator(chunk_size=2000):
        yield [car_park.code, observed_at.astimezone(MADRID).isoformat(), free]


def bus_rows(year: int, month: int) -> Iterator[list[Any]]:
    start, end = month_bounds(year, month)
    yield ["linea", "hora", "autobuses", "muestras"]
    hours = (
        BusLineHour.objects.filter(hour__gte=start, hour__lt=end)
        .order_by("hour", "line")
        .values_list("line", "hour", "buses", "samples")
    )
    for line, hour, buses, samples in hours.iterator(chunk_size=2000):
        yield [line, hour.astimezone(MADRID).isoformat(), buses, samples]


def accounts_rows(year: AccountsYear) -> Iterator[list[Any]]:
    """One row per council: totals, then committed spending by policy where the
    breakdown is kept (empty elsewhere)."""
    policies = sorted(POLICIES)
    yield [
        "codigo_ine",
        "municipio",
        "provincia",
        "comunidad_autonoma",
        "habitantes",
        "gasto_previsto",
        "gasto_realizado",
        "ingreso_previsto",
        "ingreso_realizado",
        "remanente_gastos_generales",
        "fondos_liquidos",
        "ingresos_corrientes",
        "gastos_corrientes",
        "intereses",
        "prestamos_devueltos",
        "prestamos_recibidos",
        *(f"politica_{code}" for code in policies),
    ]
    spent: dict[int, dict[str, Any]] = {}
    for accounts_id, code, executed in Amount.objects.filter(
        accounts__year=year, group=Amount.Group.POLICY
    ).values_list("accounts_id", "code", "executed"):
        spent.setdefault(accounts_id, {})[code] = executed
    rows = (
        Accounts.objects.filter(year=year)
        .select_related("municipality__province__region")
        .order_by("municipality__code")
    )
    for a in rows:
        by_policy = spent.get(a.pk)
        yield [
            a.municipality.code,
            a.municipality.name,
            a.municipality.province.name,
            a.municipality.province.region.name,
            a.population,
            a.planned_spending,
            a.spent,
            a.planned_income,
            a.income,
            "" if a.treasury_surplus is None else a.treasury_surplus,
            "" if a.cash is None else a.cash,
            a.current_income,
            a.current_spending,
            a.interest,
            a.repaid,
            a.borrowed,
            *(
                ("" for _ in policies)
                if by_policy is None
                else (by_policy.get(code, 0) for code in policies)
            ),
        ]
