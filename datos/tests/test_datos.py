"""Downloads, data status, sitemap, prices and the council comparison."""

import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from django.test import Client
from django.utils import timezone

from andalucia import queries
from andalucia.importer import store_year
from andalucia.models import AccountsYear, Municipality
from andalucia.tests.test_andalucia import table
from datos import exports
from datos.templatetags.ago import ago
from movilidad.models import BusLineHour, CarPark, CarParkReading, CollectionRun
from precios import ine
from precios.models import PriceIndex
from precios.prices import deflator, import_prices

MADRID = exports.MADRID


def test_months_run_back_to_the_first_one() -> None:
    first = datetime(2026, 10, 31, 23, 30, tzinfo=MADRID)
    assert exports.months_since(first, date(2027, 1, 5)) == [
        "2027-01",
        "2026-12",
        "2026-11",
        "2026-10",
    ]
    assert exports.months_since(None, date(2027, 1, 5)) == []
    start, end = exports.month_bounds(2026, 12)
    assert (start.month, end.year, end.month) == (12, 2027, 1)


def test_short_relative_times() -> None:
    now = timezone.now()
    assert ago(now - timedelta(minutes=7), now) == "hace 7 min"
    assert ago(now - timedelta(hours=5), now) == "hace 5 h"
    assert ago(now - timedelta(days=3), now) == "hace 3 días"
    assert ago(None) == "nunca" and ago("") == "nunca"  # type: ignore[arg-type]


@pytest.fixture
def history() -> CarPark:
    park = CarPark.objects.create(code="CR", name="Camas")
    for minutes, free in ((0, 10), (5, 12)):
        CarParkReading.objects.create(
            car_park=park,
            observed_at=datetime(2026, 12, 1, 8, minutes, tzinfo=MADRID),
            free_spaces=free,
        )
    BusLineHour.objects.create(
        line="1", hour=datetime(2026, 12, 1, 8, tzinfo=MADRID), buses=7, samples=12
    )
    CollectionRun.objects.create(source="car_parks", status="stored", rows=12)
    CollectionRun.objects.create(source="buses", status="failed", error="503 from the portal")
    return park


@pytest.mark.django_db
def test_downloads(client: Client, history: CarPark) -> None:
    page = client.get("/datos/").content.decode()
    assert "/datos/aparcamientos/cr/2026-12.csv" in page and "/datos/autobuses/2026-12.csv" in page

    response = client.get("/datos/aparcamientos/cr/2026-12.csv")
    body = b"".join(response.streaming_content).decode()  # type: ignore[attr-defined]
    assert body.splitlines() == [
        "aparcamiento,hora,plazas_libres",
        "CR,2026-12-01T08:00:00+01:00,10",
        "CR,2026-12-01T08:05:00+01:00,12",
    ]
    assert "attachment" in response["Content-Disposition"]
    buses = client.get("/datos/autobuses/2026-12.csv")
    assert b"1,2026-12-01T08:00:00+01:00,7,12" in b"".join(buses.streaming_content)  # type: ignore[attr-defined]
    assert client.get("/datos/aparcamientos/cr/2026-13.csv").status_code == 404
    assert client.get("/datos/aparcamientos/zz/2026-12.csv").status_code == 404


@pytest.mark.django_db
def test_accounts_download(client: Client) -> None:
    store_year(2024, "https://x/2024", table)
    response = client.get("/datos/municipios/2024.csv")
    lines = b"".join(response.streaming_content).decode().splitlines()  # type: ignore[attr-defined]
    assert lines[0].startswith("codigo_ine,municipio,provincia,comunidad_autonoma,habitantes")
    assert lines[1].startswith("29003,Alfarnate,Málaga,Andalucía,1046,")
    assert ",1146855.96,1697580.64," in lines[1]  # treasury surplus and cash
    assert lines[3].startswith("43177,Vinebre,Tarragona,Cataluña,")
    assert lines[3].endswith(",,,")  # no breakdown by policy outside Andalucía
    assert len(lines) == 4
    assert client.get("/datos/andalucia/2024.csv").status_code == 200  # the old address
    assert client.get("/datos/municipios/2001.csv").status_code == 404


@pytest.mark.django_db
def test_state_page_tells_what_fails(client: Client, history: CarPark) -> None:
    page = client.get("/estado/").content.decode()
    assert "503 from the portal" in page and "falla" in page and "al día" in page


@pytest.mark.django_db
def test_robots_and_sitemap(client: Client, history: CarPark) -> None:
    store_year(2024, "https://x/2024", table)
    assert "Sitemap: http://testserver/sitemap.xml" in client.get("/robots.txt").content.decode()
    sitemap = client.get("/sitemap.xml").content.decode()
    assert "http://testserver/municipios/29067/" in sitemap
    assert "http://testserver/aparcamientos/cr/" in sitemap


CPI = {
    "Data": [
        *({"Anyo": 2024, "Valor": 97.0 + m / 10} for m in range(12)),
        *({"Anyo": 2025, "Valor": 100.0} for _ in range(12)),
        {"Anyo": 2026, "Valor": 103.0},
        {"Anyo": 2026, "Valor": "n/a"},
    ]
}


def test_yearly_averages_of_the_cpi() -> None:
    years = ine.yearly_averages(CPI)
    assert years[2024] == (Decimal("97.550"), 12)
    assert years[2026] == (Decimal("103.000"), 1)


@pytest.mark.django_db
def test_amounts_after_inflation() -> None:
    http = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, content=json.dumps(CPI)))
    )
    assert import_prices(http) == 3
    prices = deflator()
    assert prices is not None and prices.base == 2025  # 2026 is not complete
    assert round(prices.real(Decimal("97.55"), 2024) or 0, 6) == 100
    assert prices.factor(2030) == prices.factor(2026)
    assert prices.change(Decimal(103), 2026, Decimal(100), 2025) == pytest.approx(0.0)
    failing = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert import_prices(failing) == 0
    assert PriceIndex.objects.count() == 3


@pytest.mark.django_db
def test_finds_councils_by_code_or_name() -> None:
    store_year(2024, "https://x/2024", table)
    assert queries.find_municipality("29067") == Municipality.objects.get(code="29067")
    assert queries.find_municipality("malaga") == Municipality.objects.get(code="29067")
    assert queries.find_municipality("Nowhere") is None
    comparison = queries.compare(
        [Municipality.objects.get(code="29067"), Municipality.objects.get(code="29003")],
        AccountsYear.objects.get(),
    )
    assert [a.municipality.name for a in comparison.accounts] == ["Málaga", "Alfarnate"]
    assert all(len(r.values) == 2 for r in comparison.rows)


@pytest.mark.django_db
def test_compare_page(client: Client) -> None:
    store_year(2024, "https://x/2024", table)
    PriceIndex.objects.create(year=2024, value=Decimal(100), months=12)
    page = client.get("/municipios/comparar/?m=29067&m=Alfarnate&m=Nada").content.decode()
    assert "No encuentro «Nada»" in page and "Seguridad y movilidad ciudadana" in page
    assert client.get("/municipios/comparar/").status_code == 200
    assert client.get("/municipios/comparar/?m=29067&anio=1999").status_code == 404
    assert client.get("/municipios/29067/?euros=constantes").status_code == 200


@pytest.mark.django_db
def test_analytics_only_on_vercel(client: Client, settings: Any) -> None:
    settings.VERCEL_ANALYTICS = False
    assert "/_vercel/insights/script.js" not in client.get("/acerca/").content.decode()
    settings.VERCEL_ANALYTICS = True
    assert "/_vercel/insights/script.js" in client.get("/acerca/").content.decode()


@pytest.mark.django_db
def test_without_database_the_site_stays_up_and_recovers(client: Client, monkeypatch: Any) -> None:
    from django.db import OperationalError

    from movilidad import queries as movilidad_queries

    def down(*args: Any, **kwargs: Any) -> None:
        raise OperationalError("quota exceeded")

    real = movilidad_queries.car_parks_now
    monkeypatch.setattr(movilidad_queries, "car_parks_now", down)
    page = client.get("/aparcamientos/")
    assert page.status_code == 503
    assert page["Cache-Control"] == "no-store"
    html = page.content.decode()
    assert "no están disponibles ahora mismo" in html
    assert 'href="/acerca/"' in html  # the menu and the rest of the layout are still there

    monkeypatch.setattr(movilidad_queries, "car_parks_now", real)
    assert client.get("/aparcamientos/").status_code == 200


@pytest.mark.django_db
def test_without_database_downloads_get_a_plain_503(client: Client, monkeypatch: Any) -> None:
    from django.db import OperationalError

    from datos import views

    def down(*args: Any, **kwargs: Any) -> None:
        raise OperationalError("quota exceeded")

    monkeypatch.setattr(views.exports, "bus_rows", down)
    response = client.get("/datos/autobuses/2026-12.csv")
    assert response.status_code == 503
    assert response["Content-Type"].startswith("text/plain")
