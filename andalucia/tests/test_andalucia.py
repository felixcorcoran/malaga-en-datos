"""Andalusian councils' accounts: reading CONPREL, importing a year, the pages.

The data folder holds real rows from the 2024 file (mdb-export output) for
Málaga, Alfarnate, the Diputación de Málaga and Vinebre (Tarragona), cut to
chapter and policy level.
"""

import csv
import io
import zipfile
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from django.test import Client

from andalucia import conprel, queries
from andalucia.importer import import_year, sort_name, store_year
from andalucia.models import Accounts, AccountsYear, Amount, Municipality
from andalucia.templatetags.compare import share_of, thousands

DATA = Path(__file__).parent / "data"


def table(name: str) -> Iterator[conprel.Row]:
    with (DATA / f"{name}.csv").open(encoding="utf-8") as f:
        yield from csv.DictReader(f)


def test_names_read_as_people_say_them() -> None:
    assert conprel.tidy_name("Ejido (El)          ") == "El Ejido"
    assert conprel.tidy_name("Línea de la Concepción (La)") == "La Línea de la Concepción"
    assert conprel.tidy_name("Alhaurín  de la Torre ") == "Alhaurín de la Torre"
    assert sort_name("El Ejido") == "ejido"
    assert sort_name("Álora") == "alora"


def test_reads_the_eight_andalusian_provinces() -> None:
    provinces = conprel.read_provinces(table("tb_Provincias"))
    assert [p.code for p in provinces] == ["04", "11", "14", "18", "21", "23", "29", "41"]
    assert provinces[1].name == "Cádiz"


def test_keeps_only_andalusian_town_councils() -> None:
    councils = conprel.read_councils(table("tb_inventario"), ["29"])
    assert {c.code: (c.name, c.population) for c in councils.values()} == {
        "29067": ("Málaga", 591637),
        "29003": ("Alfarnate", 1046),
    }


def test_reads_chapters_and_policies_without_counting_twice() -> None:
    councils = conprel.read_councils(table("tb_inventario"), ["29"])
    accounts = {
        a.council.code: a
        for a in conprel.read_accounts(
            councils, table("tb_economica_cons"), table("tb_funcional_cons")
        )
    }
    malaga = accounts["29067"]
    spent = sum(f.executed for (kind, _), f in malaga.chapters.items() if kind == "G")
    # Committed spending is the same whether read by chapter or by policy.
    assert spent == sum(malaga.policies.values())
    assert round(spent / 1_000_000, 1) == Decimal("847.0")
    staff = malaga.chapters[("G", "1")]
    assert staff.planned is not None and staff.planned > staff.executed
    assert set(malaga.policies) >= {"13", "16", "44"}


@pytest.mark.django_db
def test_stores_a_year_and_replaces_it_on_import_again() -> None:
    assert store_year(2024, "https://x/2024", table) == 2
    assert store_year(2024, "https://x/2024", table) == 2
    assert Accounts.objects.count() == 2
    malaga = Accounts.objects.get(municipality="29067")
    assert malaga.municipality.province.name == "Málaga"
    assert round(malaga.spent_per_person or 0) == 1432
    assert malaga.execution is not None and 70 < malaga.execution < 75
    assert Amount.objects.filter(accounts=malaga, group="P").exists()


@pytest.mark.django_db
def test_compares_with_councils_of_the_same_size() -> None:
    store_year(2024, "https://x/2024", table)
    year = AccountsYear.objects.get()
    detail = queries.detail(Municipality.objects.get(code="29003"), year)
    assert detail is not None
    assert detail.band.slug == "1000-5000" and detail.peers == 1
    # Alone in its band, it is its own median.
    assert detail.typical_per_person == detail.per_person
    assert all(line.typical == line.per_person for line in detail.policies)
    names = [r.municipality.name for r in queries.listing(year, order="habitantes")]
    assert names == ["Málaga", "Alfarnate"]
    assert [r.municipality.name for r in queries.listing(year, query="malaga")] == ["Málaga"]
    [province] = queries.provinces(year)
    assert province.councils == 2


def _ministry(exists: bool, archive: bytes = b"") -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("ExisteFichero"):
            return httpx.Response(200, json={"success": exists})
        return httpx.Response(200, content=archive)

    return httpx.Client(transport=httpx.MockTransport(handle))


@pytest.mark.django_db
def test_a_year_not_published_is_skipped() -> None:
    assert import_year(2031, _ministry(exists=False)) is None


@pytest.mark.django_db
def test_an_archive_without_a_database_fails_and_keeps_what_was_stored() -> None:
    store_year(2024, "https://x/2024", table)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("readme.txt", "nothing here")
    result = import_year(2024, _ministry(exists=True, archive=buffer.getvalue()))
    assert result is not None and not result.ok
    assert Accounts.objects.count() == 2


@pytest.mark.django_db
def test_a_broken_download_fails_cleanly() -> None:
    result = import_year(2024, _ministry(exists=True, archive=b"not a zip"))
    assert result is not None and not result.ok


def test_bar_widths_and_numbers() -> None:
    assert share_of(Decimal(50), Decimal(200)) == "25.00"
    assert share_of(Decimal(300), Decimal(200)) == "100.00"
    assert share_of(None, 10) == "0"
    assert thousands(591637) == "591.637"


@pytest.mark.django_db
def test_pages(client: Client) -> None:
    assert "Todavía no se han cargado" in client.get("/andalucia/").content.decode()
    store_year(2024, "https://x/2024", table)

    page = client.get("/andalucia/").content.decode()
    assert "Alfarnate" in page and "Málaga" in page
    assert "Alfarnate" not in client.get("/andalucia/?q=malaga").content.decode()
    assert client.get("/andalucia/?provincia=29&tamano=mas-100000&orden=gasto").status_code == 200
    assert client.get("/andalucia/?orden=nada").status_code == 200
    assert client.get("/andalucia/?anio=1999").status_code == 404
    assert client.get("/andalucia/?anio=abc").status_code == 404

    council = client.get("/andalucia/29067/").content.decode()
    assert "1.432 € por habitante" in council
    assert "Seguridad y movilidad ciudadana" in council
    assert client.get("/andalucia/29067/?anio=2020").status_code == 404
    assert client.get("/andalucia/99999/").status_code == 404


def test_reads_the_treasury_of_the_council_itself() -> None:
    councils = conprel.read_councils(table("tb_inventario"), ["29"])
    treasury = conprel.read_treasury(councils, table("tb_remanente"))
    # Málaga's bodies have their own surplus rows; only the council's counts.
    assert treasury["2306"] == conprel.Treasury(Decimal("122204721.43"), Decimal("321565606.61"))
    assert treasury["2126"].surplus == Decimal("1146855.96")
    assert "2104" not in treasury  # the Diputación is not a town council


@pytest.mark.django_db
def test_finances_and_their_section(client: Client) -> None:
    store_year(2024, "https://x/2024", table)
    malaga = Accounts.objects.get(year=2024, municipality="29067")
    assert malaga.treasury_surplus == Decimal("122204721.43")
    f = queries.finances(malaga)
    assert f.repaid == Decimal("30388552.78") and f.borrowed == Decimal("60825777.55")
    assert f.net_borrowing > 0
    assert f.net_savings == f.current_income - f.current_spending - f.repaid
    assert round(f.net_savings_per_person) == 280
    page = client.get("/andalucia/29067/").content.decode()
    assert "Su salud financiera en 2024" in page and "Su deuda creció" in page


@pytest.mark.django_db
def test_accounts_without_the_treasury_table_still_import() -> None:
    def without(name: str) -> Iterator[conprel.Row]:
        if name == "tb_remanente":
            raise RuntimeError("mdb-export tb_remanente failed: no such table")
        yield from table(name)

    assert store_year(2024, "https://x/2024", without) == 2
    assert Accounts.objects.get(year=2024, municipality="29067").treasury_surplus is None
