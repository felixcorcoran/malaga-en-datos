"""Budgets: reading the files, importing a year, and the page."""

import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from django.test import Client

from gasto import queries
from gasto.classification import policy
from gasto.importer import import_year
from gasto.models import BudgetLine, BudgetYear
from gasto.sources import amount, parse_budget
from gasto.templatetags.money import change, millions

DATA = Path(__file__).parent / "data"


def test_amounts_come_in_two_formats() -> None:
    assert amount("            1275,00") == Decimal("1275.00")
    assert amount("350000") == Decimal(350000)
    assert amount("14478237,23") == Decimal("14478237.23")
    with pytest.raises(ValueError):
        amount("n/a")


def test_reads_a_recent_file() -> None:
    parsed = parse_budget((DATA / "presupuesto-2026.csv").read_text(encoding="utf-8"))
    assert parsed.year == 2026 and parsed.skipped == 0
    first = parsed.rows[0]
    assert (first.kind, first.entity, first.organic, first.programme, first.economic) == (
        "G",
        "2",
        "00",
        "3261",
        "44901",
    )
    income = [r for r in parsed.rows if r.kind == "I"]
    assert income and all(r.programme == "" for r in income)


def test_reads_an_older_file_and_puts_back_lost_zeros() -> None:
    parsed = parse_budget((DATA / "presupuesto-2018.csv").read_text(encoding="utf-8"))
    assert parsed.year == 2018
    debt = parsed.rows[0]
    assert (debt.programme, debt.organic, debt.amount) == ("0111", "18", Decimal("14478237.23"))
    assert policy(debt.programme) == "01"


def _portal(year: int, csv_name: str | None, status: int = 200) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if "package_show" in request.url.path:
            if csv_name is None:
                return httpx.Response(404)
            body = {"result": {"resources": [{"format": "CSV", "url": f"https://x/{csv_name}"}]}}
            return httpx.Response(200, content=json.dumps(body))
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, content=(DATA / csv_name).read_bytes())  # type: ignore[operator]

    return httpx.Client(base_url="https://x/recursos/", transport=httpx.MockTransport(handle))


@pytest.mark.django_db
def test_importing_a_year_replaces_it() -> None:
    first = import_year(2026, _portal(2026, "presupuesto-2026.csv"))
    assert first is not None and first.ok and first.complete
    again = import_year(2026, _portal(2026, "presupuesto-2026.csv"))
    assert again is not None and again.rows == 11
    assert BudgetLine.objects.count() == 11
    assert BudgetYear.objects.get().main_entity == "2"


@pytest.mark.django_db
def test_a_year_the_portal_does_not_have() -> None:
    assert import_year(2031, _portal(2031, None)) is None


@pytest.mark.django_db
def test_a_file_for_another_year_is_refused() -> None:
    result = import_year(2019, _portal(2019, "presupuesto-2018.csv"))
    assert result is not None and not result.ok and "2018" in result.error
    assert not BudgetYear.objects.exists()


@pytest.mark.django_db
def test_a_failed_download_keeps_what_was_there() -> None:
    import_year(2026, _portal(2026, "presupuesto-2026.csv"))
    result = import_year(2026, _portal(2026, "presupuesto-2026.csv", status=500))
    assert result is not None and not result.ok
    assert BudgetLine.objects.count() == 11


def _line(budget: BudgetYear, programme: str, economic: str, euros: int, entity: str = "2") -> None:
    BudgetLine.objects.create(
        year=budget,
        kind="G",
        entity=entity,
        programme=programme,
        economic=economic,
        amount=Decimal(euros),
    )


@pytest.mark.django_db
def test_the_year_counts_only_the_ayuntamiento_and_compares_with_the_last() -> None:
    before = BudgetYear.objects.create(year=2025, source_url="https://x", rows=1, main_entity="2")
    now = BudgetYear.objects.create(year=2026, source_url="https://x", rows=1, main_entity="2")
    _line(before, "4411", "47900", 100)
    _line(now, "4411", "47900", 150)
    _line(now, "1621", "22700", 50)
    _line(now, "1621", "22700", 999, entity="202")  # a municipal company: not counted
    budget = queries.year_budget(now)
    assert budget.spending == 200 and budget.previous_spending == 100
    transport = budget.policies[0]
    assert (transport.name, transport.share, transport.change) == ("Transporte público", 75.0, 50.0)
    assert budget.policies[1].change is None  # new this year
    assert [c.name for c in budget.chapters] == ["Transferencias corrientes", "Bienes y servicios"]


def test_money_reads_like_spanish() -> None:
    assert millions(Decimal("852516378.12")) == "852,5 M€"
    assert millions(Decimal("72279")) == "72.279 €"
    assert change(-28.06) == "\u221228,1\u00a0%"
    assert change(None) == "nuevo"


@pytest.mark.django_db
def test_the_page() -> None:
    client = Client()
    assert "Todavía no se han cargado" in client.get("/gasto/").content.decode()
    now = BudgetYear.objects.create(year=2026, source_url="https://x", rows=1, main_entity="2")
    BudgetYear.objects.create(year=2024, source_url="https://x", rows=1, main_entity="")
    _line(now, "3321", "22700", 1_500_000)
    page = client.get("/gasto/").content.decode()
    assert "Cultura" in page and "1,5 M€" in page
    assert "El fichero de 2024" in page
    assert client.get("/gasto/?anio=2026").status_code == 200
    assert client.get("/gasto/?anio=2024").status_code == 404
