"""Turning euros of one year into euros of another, with the yearly CPI."""

import logging
from dataclasses import dataclass
from decimal import Decimal

import httpx
from django.db import transaction

from . import ine
from .models import PriceIndex

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Deflator:
    """Multiplies an amount of a year into euros of ``base``: the last full year."""

    base: int
    index: dict[int, Decimal]

    def factor(self, year: int) -> Decimal:
        # A year after the last published index keeps its euros.
        latest = max(self.index)
        value = self.index.get(year) or self.index[latest if year > latest else min(self.index)]
        return self.index[self.base] / value

    def real(self, amount: Decimal | None, year: int) -> Decimal | None:
        return None if amount is None else amount * self.factor(year)

    def change(
        self, now: Decimal | None, year: int, before: Decimal | None, before_year: int
    ) -> float | None:
        """Change in percent after inflation."""
        if not now or not before:
            return None
        return float(self.real(now, year) / self.real(before, before_year) * 100 - 100)  # type: ignore[operator]


def deflator() -> Deflator | None:
    rows = list(PriceIndex.objects.all())
    complete = [r.year for r in rows if r.months == 12]
    if not complete:
        return None
    return Deflator(base=max(complete), index={r.year: r.value for r in rows})


def import_prices(http: httpx.Client | None = None) -> int:
    """Store the yearly averages. Returns the number of years; 0 if it failed."""
    try:
        with http or httpx.Client(timeout=30) as c:
            response = c.get(ine.URL, params={"nult": ine.MONTHS})
            response.raise_for_status()
            years = ine.yearly_averages(response.json())
    except (httpx.HTTPError, ValueError) as error:
        log.warning("CPI import failed: %s", error)
        return 0
    with transaction.atomic():
        for year, (value, months) in years.items():
            PriceIndex.objects.update_or_create(
                year=year, defaults={"value": value, "months": months}
            )
    return len(years)
