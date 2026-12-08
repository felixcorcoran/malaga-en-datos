"""The RSS feeds: what is new, one council, one car park."""

import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import pytest
from django.test import Client

from andalucia.importer import store_budget_year, store_year
from andalucia.tests.test_andalucia import table
from andalucia.tests.test_initial_budgets import table as budget_table
from datos.feeds import full_days
from movilidad.models import CarPark, CarParkReading
from movilidad.sources import MADRID


def _items(client: Client, path: str) -> list[dict[str, str]]:
    response = client.get(path)
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/rss+xml")
    channel = ET.fromstring(response.content).find("channel")
    assert channel is not None
    return [{child.tag: child.text or "" for child in item} for item in channel.iter("item")]


@pytest.mark.django_db
def test_what_is_new(client: Client) -> None:
    assert _items(client, "/avisos/novedades.xml") == []
    store_year(2024, "https://x/2024", table)
    store_budget_year(2026, "https://x/2026", budget_table)
    items = _items(client, "/avisos/novedades.xml")
    titles = [i["title"] for i in items]
    # Newest import first.
    assert titles == [
        "Presupuestos de los ayuntamientos para 2026",
        "Cuentas de los ayuntamientos de 2024",
    ]
    assert items[1]["guid"] == "cuentas-2024"
    assert items[1]["link"].endswith("/municipios/?anio=2024")
    # Imported again: same guid, so a reader does not show it twice.
    store_year(2024, "https://x/2024", table)
    assert _items(client, "/avisos/novedades.xml")[0]["guid"] == "cuentas-2024"
    assert 'href="/avisos/novedades.xml"' in client.get("/").content.decode()


@pytest.mark.django_db
def test_one_council(client: Client) -> None:
    store_year(2024, "https://x/2024", table)
    store_budget_year(2026, "https://x/2026", budget_table)
    items = _items(client, "/avisos/municipios/29067.xml")
    assert [i["title"] for i in items] == [
        "Málaga: presupuesto para 2026",
        "Málaga: cuentas de 2024",
    ]
    assert "por habitante" in items[1]["description"]
    assert items[1]["link"].endswith("/municipios/29067/?anio=2024")
    assert client.get("/avisos/municipios/99999.xml").status_code == 404
    page = client.get("/municipios/29067/").content.decode()
    assert 'href="/avisos/municipios/29067.xml"' in page


@pytest.mark.django_db
def test_the_days_a_car_park_filled(client: Client) -> None:
    car_park = CarPark.objects.create(code="CERV", name="Cervantes", in_catalogue=True)
    today = date(2026, 12, 8)

    def reading(day: date, hour: int, minute: int, free: int) -> None:
        at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=MADRID)
        CarParkReading.objects.create(car_park=car_park, observed_at=at, free_spaces=free)

    yesterday = today - timedelta(days=1)
    reading(yesterday, 12, 0, 40)
    reading(yesterday, 12, 10, 3)
    reading(yesterday, 13, 40, 0)
    reading(yesterday, 14, 0, 30)
    reading(today - timedelta(days=3), 20, 5, 5)
    reading(today - timedelta(days=4), 20, 5, 6)  # not full
    reading(today - timedelta(days=30), 12, 0, 0)  # too long ago

    days = full_days(car_park, today)
    assert [d.day for d in days] == [yesterday, today - timedelta(days=3)]
    assert (days[0].first.hour, days[0].first.minute) == (12, 10)
    assert (days[0].last.hour, days[0].last.minute) == (13, 40)
    assert days[0].fewest == 0


@pytest.mark.django_db
def test_the_car_park_feed(client: Client) -> None:
    car_park = CarPark.objects.create(code="CERV", name="Cervantes", in_catalogue=True)
    now = datetime.now(MADRID).replace(hour=12, minute=0, second=0, microsecond=0)
    CarParkReading.objects.create(
        car_park=car_park, observed_at=now - timedelta(days=1), free_spaces=0
    )
    [item] = _items(client, "/avisos/aparcamientos/cerv.xml")
    assert item["title"].startswith("Cervantes se llenó el ")
    assert item["description"] == "Completo a las 12:00. Como mucho quedaron 0 plazas libres."
    assert client.get("/avisos/aparcamientos/nada.xml").status_code == 404
    assert (
        'href="/avisos/aparcamientos/cerv.xml"'
        in client.get("/aparcamientos/CERV/").content.decode()
    )
