"""Import a year of settled accounts, or of initial budgets, for every town council in Spain.

Both come from CONPREL. The national file is a 30-55 MB zip holding a
300-450 MB Access database, so it is streamed to a temporary folder and read
with mdb-export. A year is replaced whole, in one transaction.

Every council gets its totals. The breakdown by chapter and policy (Amount,
InitialAmount) is kept only for the regions in ``DETAILED``: for all of Spain
and every year it would not fit the free database (see ADR 0018).
"""

import logging
import tempfile
import unicodedata
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import cached_property
from pathlib import Path

import httpx
from django.db import transaction

from . import conprel
from .models import (
    Accounts,
    AccountsYear,
    Amount,
    InitialAmount,
    InitialBudget,
    InitialBudgetYear,
    Municipality,
    Province,
    Region,
)

log = logging.getLogger(__name__)

Table = Callable[[str], Iterable[conprel.Row]]

# Regions whose councils keep the breakdown by chapter and policy.
DETAILED = frozenset({conprel.ANDALUCIA})


@dataclass(frozen=True)
class YearImport:
    year: int
    ok: bool
    councils: int = 0
    error: str = ""


def client() -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(30, read=120),
        headers={"User-Agent": "malaga-en-datos (open data collector)"},
        follow_redirects=True,
    )


def published(http: httpx.Client, year: int, data: str = conprel.SETTLED) -> bool:
    response = http.post(conprel.exists_url(), data=conprel.exists_form(year, data))
    response.raise_for_status()
    return bool(response.json().get("success"))


def available_years(http: httpx.Client, data: str = conprel.SETTLED) -> list[int]:
    """Every year from 2014 with a file, oldest first. Budgets come out before their year."""
    last = date.today().year + 1
    return [y for y in range(conprel.FIRST_YEAR, last + 1) if published(http, y, data)]


def sort_name(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    for article in ("el ", "la ", "los ", "las "):
        if plain.startswith(article):
            return plain[len(article) :]
    return plain


def _amounts(accounts: Accounts, read: conprel.Accounts) -> Iterator[Amount]:
    for (kind, chapter), figure in read.chapters.items():
        yield Amount(
            accounts=accounts,
            kind=kind,
            group=Amount.Group.CHAPTER,
            code=chapter,
            planned=figure.planned,
            executed=figure.executed,
        )
    for policy, spent in read.policies.items():
        yield Amount(
            accounts=accounts,
            kind=Amount.Kind.SPENDING,
            group=Amount.Group.POLICY,
            code=policy,
            planned=None,
            executed=spent,
        )


# Chapters that make up the ordinary running of a council.
CURRENT_INCOME = ("1", "2", "3", "4", "5")
CURRENT_SPENDING = ("1", "2", "3", "4")


def _executed(read: conprel.Accounts, kind: str, chapters: tuple[str, ...]) -> Decimal:
    return sum(
        (f.executed for (k, c), f in read.chapters.items() if k == kind and c in chapters),
        Decimal(0),
    )


def _total(read: conprel.Accounts, kind: str, planned: bool) -> Decimal:
    figures = [f for (k, _), f in read.chapters.items() if k == kind]
    if planned:
        return sum((f.planned or Decimal(0) for f in figures), Decimal(0))
    return sum((f.executed for f in figures), Decimal(0))


@dataclass(frozen=True)
class Places:
    regions: list[conprel.Region]
    provinces: list[conprel.Province]
    councils: dict[str, conprel.Council]

    def detailed(self, council: conprel.Council) -> bool:
        return self.region_of[council.code[:2]] in DETAILED

    @cached_property
    def region_of(self) -> dict[str, str]:
        return {p.code: p.region for p in self.provinces}


def _read_places(table: Table) -> Places:
    regions = conprel.read_regions(table("tb_CCAA"))
    try:
        provinces = conprel.read_provinces(table("tb_Provincias"))
    except conprel.MissingTableError:
        # Some files leave the table out; provinces do not change, so use the stored ones.
        provinces = [
            conprel.Province(p.code, p.name, p.region_id) for p in Province.objects.order_by("code")
        ]
    if not regions or not provinces:
        raise ValueError("no regions or provinces in the file")
    councils = conprel.read_councils(table("tb_inventario"), (p.code for p in provinces))
    return Places(regions, provinces, councils)


def region_slug(name: str) -> str:
    """ "Castilla-La Mancha" -> "castilla-la-mancha"; "Cataluña" -> "cataluna"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return "-".join("".join(c if c.isalnum() else " " for c in plain).split())


def _store_places(places: Places, councils: Iterable[conprel.Council]) -> None:
    for r in places.regions:
        Region.objects.update_or_create(
            code=r.code, defaults={"name": r.name, "slug": region_slug(r.name)}
        )
    for p in places.provinces:
        Province.objects.update_or_create(
            code=p.code, defaults={"name": p.name, "region_id": p.region}
        )
    Municipality.objects.bulk_create(
        [
            Municipality(
                code=c.code,
                name=c.name,
                sort_name=sort_name(c.name),
                province_id=c.code[:2],
            )
            for c in councils
        ],
        update_conflicts=True,
        unique_fields=["code"],
        update_fields=["name", "sort_name", "province"],
    )


def store_year(year: int, source_url: str, table: Table) -> int:
    """Read the tables through ``table`` and replace the year. Returns the number of councils."""
    places = _read_places(table)
    read = conprel.read_accounts(
        places.councils, table("tb_economica_cons"), table("tb_funcional_cons")
    )
    if not read:
        raise ValueError("no council accounts in the file")
    try:
        treasury = conprel.read_treasury(places.councils, table("tb_remanente"))
    except RuntimeError as error:  # a file without the table: accounts without treasury
        log.warning("CONPREL %s: no treasury (%s)", year, error)
        treasury = {}
    nothing = conprel.Treasury(None, None)

    with transaction.atomic():
        _store_places(places, (a.council for a in read))
        accounts_year, _ = AccountsYear.objects.update_or_create(
            year=year, defaults={"source_url": source_url, "councils": len(read)}
        )
        accounts_year.accounts.all().delete()
        stored = Accounts.objects.bulk_create(
            [
                Accounts(
                    year=accounts_year,
                    municipality_id=a.council.code,
                    population=a.council.population,
                    planned_spending=_total(a, "G", planned=True),
                    spent=_total(a, "G", planned=False),
                    planned_income=_total(a, "I", planned=True),
                    income=_total(a, "I", planned=False),
                    treasury_surplus=treasury.get(a.council.source_id, nothing).surplus,
                    cash=treasury.get(a.council.source_id, nothing).cash,
                    current_income=_executed(a, "I", CURRENT_INCOME),
                    current_spending=_executed(a, "G", CURRENT_SPENDING),
                    interest=_executed(a, "G", ("3",)),
                    repaid=_executed(a, "G", ("9",)),
                    borrowed=_executed(a, "I", ("9",)),
                )
                for a in read
            ],
            batch_size=2000,
        )
        Amount.objects.bulk_create(
            (
                amount
                for s, a in zip(stored, read, strict=True)
                if places.detailed(a.council)
                for amount in _amounts(s, a)
            ),
            batch_size=5000,
        )
    return len(read)


def _initial_amounts(budget: InitialBudget, read: conprel.Budget) -> Iterator[InitialAmount]:
    for (kind, chapter), amount in read.chapters.items():
        yield InitialAmount(
            budget=budget, kind=kind, group=Amount.Group.CHAPTER, code=chapter, amount=amount
        )
    for policy, amount in read.policies.items():
        yield InitialAmount(
            budget=budget,
            kind=Amount.Kind.SPENDING,
            group=Amount.Group.POLICY,
            code=policy,
            amount=amount,
        )


def _budget_total(read: conprel.Budget, kind: str) -> Decimal:
    return sum((v for (k, _), v in read.chapters.items() if k == kind), Decimal(0))


def store_budget_year(year: int, source_url: str, table: Table) -> int:
    """Like ``store_year``, for the initial budgets."""
    places = _read_places(table)
    read = conprel.read_budgets(
        places.councils, table("tb_economica_cons"), table("tb_funcional_cons")
    )
    if not read:
        raise ValueError("no council budgets in the file")

    with transaction.atomic():
        _store_places(places, (b.council for b in read))
        budget_year, _ = InitialBudgetYear.objects.update_or_create(
            year=year, defaults={"source_url": source_url, "councils": len(read)}
        )
        budget_year.budgets.all().delete()
        stored = InitialBudget.objects.bulk_create(
            [
                InitialBudget(
                    year=budget_year,
                    municipality_id=b.council.code,
                    population=b.council.population,
                    spending=_budget_total(b, "G"),
                    income=_budget_total(b, "I"),
                )
                for b in read
            ],
            batch_size=2000,
        )
        InitialAmount.objects.bulk_create(
            (
                a
                for s, b in zip(stored, read, strict=True)
                if places.detailed(b.council)
                for a in _initial_amounts(s, b)
            ),
            batch_size=5000,
        )
    return len(read)


def _download(http: httpx.Client, url: str, to: Path) -> None:
    with http.stream("GET", url) as response:
        response.raise_for_status()
        with to.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                out.write(chunk)


def import_year(
    year: int, http: httpx.Client | None = None, data: str = conprel.SETTLED
) -> YearImport | None:
    """None when there is no file for that year (yet)."""
    url = conprel.file_url(year, data)
    store = store_year if data == conprel.SETTLED else store_budget_year
    try:
        with http or client() as c:
            if not published(c, year, data):
                return None
            with tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / "conprel.zip"
                _download(c, url, archive)
                database = conprel.unzip_database(archive, Path(folder))
                archive.unlink()
                councils = store(year, url, lambda name: conprel.export_table(database, name))
    except (httpx.HTTPError, zipfile.BadZipFile, ValueError, RuntimeError, OSError) as error:
        log.warning("CONPREL %s %s failed: %s", data, year, error)
        return YearImport(year, ok=False, error=str(error) or type(error).__name__)
    log.info("CONPREL %s %s: %s councils", data, year, councils)
    return YearImport(year, ok=True, councils=councils)
