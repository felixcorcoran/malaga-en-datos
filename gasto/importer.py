"""Import a year's budget, replacing what was stored for that year."""

import logging
from dataclasses import dataclass
from datetime import date

import httpx
from django.db import transaction

from movilidad.sources import SourceError, client, download

from .classification import MAIN_ENTITIES
from .models import BudgetLine, BudgetYear
from .sources import FIRST_YEAR, find_csv, parse_budget

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class YearImport:
    year: int
    ok: bool
    rows: int = 0
    skipped: int = 0
    complete: bool = False
    error: str = ""


def all_years() -> list[int]:
    return list(range(FIRST_YEAR, date.today().year + 2))


def import_year(year: int, http: httpx.Client | None = None) -> YearImport | None:
    """None when the portal has no budget for that year (yet)."""
    try:
        with http or client() as c:
            url = find_csv(c, year)
            if url is None:
                return None
            parsed = parse_budget(download(c, url).text)
    except SourceError as error:
        log.warning("budget %s failed: %s", year, error)
        return YearImport(year, ok=False, error=str(error))
    if not parsed.rows or parsed.year not in (None, year):
        problem = "empty file" if not parsed.rows else f"file is for {parsed.year}"
        return YearImport(year, ok=False, skipped=parsed.skipped, error=problem)

    main = next((e for e in MAIN_ENTITIES if any(r.entity == e for r in parsed.rows)), "")
    with transaction.atomic():
        budget, _ = BudgetYear.objects.update_or_create(
            year=year, defaults={"source_url": url, "rows": len(parsed.rows), "main_entity": main}
        )
        budget.lines.all().delete()
        BudgetLine.objects.bulk_create(
            (
                BudgetLine(
                    year=budget,
                    kind=r.kind,
                    entity=r.entity,
                    organic=r.organic,
                    programme=r.programme,
                    economic=r.economic,
                    amount=r.amount,
                )
                for r in parsed.rows
            ),
            batch_size=2000,
        )
    result = YearImport(year, True, len(parsed.rows), parsed.skipped, complete=bool(main))
    log.info("budget %s: %s", year, result)
    return result
