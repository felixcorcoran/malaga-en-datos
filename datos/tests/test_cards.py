"""Share images."""

import io
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone
from PIL import Image

from andalucia.importer import store_year
from andalucia.tests.test_andalucia import table
from datos import cards
from movilidad.models import CarPark, CarParkReading


def _image(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def test_a_card_is_a_share_sized_png() -> None:
    png = cards.render(cards.Card(kicker="Uno", title="Dos", figure="1.432 €", note="Tres"))
    assert png.startswith(b"\x89PNG") and _image(png).size == (1200, 630)


def test_long_titles_shrink_and_then_are_cut() -> None:
    long = "Ayuntamiento con un nombre larguísimo " * 4
    png = cards.render(cards.Card(kicker=long, title=long, curve=[1, 5, 2, 0], note=long))
    assert _image(png).size == (1200, 630)


@pytest.mark.django_db
def test_card_pages_and_the_meta_tag(client: Client) -> None:
    store_year(2024, "https://x/2024", table)
    response = client.get("/compartir/municipios/29067.png")
    assert response["Content-Type"] == "image/png"
    assert "max-age=86400" in response["Cache-Control"]
    assert client.get("/compartir/municipios/99999.png").status_code == 404
    site = client.get("/compartir/web.png")
    assert site.status_code == 200
    assert site["Content-Type"] == "image/png"
    assert Image.open(io.BytesIO(site.content)).size == (1200, 630)

    page = client.get("/municipios/29067/").content.decode()
    assert 'content="http://testserver/compartir/municipios/29067.png"' in page
    assert "summary_large_image" in page
    assert "/compartir/web.png" in client.get("/").content.decode()


@pytest.mark.django_db
def test_a_car_park_card_draws_its_normal_day(client: Client) -> None:
    car_park = CarPark.objects.create(code="CE", name="Cervantes", in_catalogue=True)
    a_week_ago = timezone.now() - timedelta(weeks=1)
    for hours in range(0, 24, 3):
        CarParkReading.objects.create(
            car_park=car_park,
            observed_at=a_week_ago.replace(minute=0) + timedelta(hours=hours),
            free_spaces=100 + hours,
        )
    response = client.get("/compartir/aparcamientos/ce.png")
    assert response.status_code == 200 and _image(response.content).size == (1200, 630)
    assert client.get("/compartir/aparcamientos/zz.png").status_code == 404
    assert "/compartir/aparcamientos/ce.png" in client.get("/aparcamientos/ce/").content.decode()
