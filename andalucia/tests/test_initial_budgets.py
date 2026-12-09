"""Initial budgets: real rows from the 2026 CONPREL budgets file (Presupuestos),
for the same four entities as the accounts fixtures, cut to shallow levels."""

import csv
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from django.test import Client

from andalucia import conprel, queries
from andalucia.importer import store_budget_year, store_year
from andalucia.models import InitialAmount, InitialBudget, Municipality

from .test_andalucia import table as accounts_table

DATA = Path(__file__).parent / "data" / "presupuestos"


def table(name: str) -> Iterator[conprel.Row]:
    with (DATA / f"{name}.csv").open(encoding="utf-8") as f:
        yield from csv.DictReader(f)


def test_urls_name_the_kind_of_file() -> None:
    assert "TipoDato=Presupuestos" in conprel.file_url(2026, conprel.INITIAL)
    assert conprel.exists_form(2026, conprel.INITIAL)["TipoDato"] == "Presupuestos"
    assert "TipoDato=Liquidaciones" in conprel.file_url(2024)


def test_reads_chapters_and_policies_of_the_budget() -> None:
    councils = conprel.read_councils(table("tb_inventario"), ["29"])
    budgets = {
        b.council.name: b
        for b in conprel.read_budgets(
            councils, table("tb_economica_cons"), table("tb_funcional_cons")
        )
    }
    assert set(budgets) == {"Málaga", "Alfarnate"}
    malaga = budgets["Málaga"]
    spending = sum(v for (k, _), v in malaga.chapters.items() if k == "G")
    assert spending == Decimal("957512043.67")
    # The policies add up to the same spending: nothing counted twice.
    assert sum(malaga.policies.values()) == spending
    assert all(len(code) == 2 for code in malaga.policies)


@pytest.mark.django_db
def test_stores_a_year_and_replaces_it() -> None:
    assert store_budget_year(2026, "https://x/2026", table) == 3
    assert store_budget_year(2026, "https://x/2026", table) == 3
    vinebre = InitialBudget.objects.get(year=2026, municipality="43177")
    assert vinebre.spending > 0 and not vinebre.amounts.exists()  # totals only outside Andalucía
    malaga = InitialBudget.objects.get(year=2026, municipality="29067")
    assert malaga.spending == malaga.income == Decimal("957512043.67")
    assert malaga.population == 599063
    assert InitialAmount.objects.filter(budget=malaga, group="P").count() > 10


@pytest.mark.django_db
def test_planned_and_spent_and_the_page(client: Client) -> None:
    store_year(2024, "https://x/2024", accounts_table)
    store_budget_year(2026, "https://x/2026", table)
    malaga = Municipality.objects.get(code="29067")
    plan = queries.plan(malaga)
    assert plan is not None and plan.previous is None and plan.change is None
    assert plan.policies[0].amount >= plan.policies[-1].amount
    # 2026 has no settled accounts yet: nothing to set against each other.
    assert queries.planned_and_spent(malaga) == []
    page = client.get("/municipios/29067/").content.decode()
    assert "Lo que aprobó para 2026" in page and "957,5 M€" in page
    assert "Lo previsto y lo gastado" not in page


@pytest.mark.django_db
def test_planned_against_spent_when_both_exist() -> None:
    store_year(2024, "https://x/2024", accounts_table)
    store_budget_year(2024, "https://x/2024", table)
    rows = queries.planned_and_spent(Municipality.objects.get(code="29067"))
    assert [r.year for r in rows] == [2024]
    assert rows[0].initial == Decimal("957512043.67")
    assert 80 < rows[0].spent_of_initial < 95


@pytest.mark.django_db
def test_the_newest_budget_and_newest_year_first() -> None:
    for year in (2024, 2025, 2026):
        store_budget_year(year, f"https://x/{year}", table)
    store_year(2024, "https://x/2024", accounts_table)
    store_year(2025, "https://x/2025", accounts_table)
    malaga = Municipality.objects.get(code="29067")
    plan = queries.plan(malaga)
    assert plan is not None
    assert (plan.budget.year_id, plan.previous and plan.previous.year_id) == (2026, 2025)
    assert plan.change == 0.0 and plan.policies[0].change == 0.0
    assert [r.year for r in queries.planned_and_spent(malaga)] == [2025, 2024]


@pytest.mark.django_db
def test_a_file_without_provinces_uses_the_stored_ones() -> None:
    """Presupuestos 2018 has no tb_Provincias table."""
    store_budget_year(2026, "https://x/2026", table)

    def without_provinces(name: str) -> Iterator[conprel.Row]:
        if name == "tb_Provincias":
            raise conprel.MissingTableError(name)
        return table(name)

    assert store_budget_year(2018, "https://x/2018", without_provinces) == 3


@pytest.mark.django_db
def test_a_file_without_provinces_needs_stored_ones() -> None:
    def without_provinces(name: str) -> Iterator[conprel.Row]:
        if name == "tb_Provincias":
            raise conprel.MissingTableError(name)
        return table(name)

    with pytest.raises(ValueError):
        store_budget_year(2018, "https://x/2018", without_provinces)
