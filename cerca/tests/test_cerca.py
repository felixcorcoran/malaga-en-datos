"""Point layers: reading the city's files, importing them, and searching nearby."""

from pathlib import Path

import httpx
import pytest
from django.test import Client

from cerca import sources
from cerca.importer import import_layer
from cerca.models import Place
from cerca.nearby import distance_m, nearby

DATA = Path(__file__).parent / "data"
Layer = Place.Layer


def read(name: str) -> str:
    return (DATA / name).read_text(encoding="utf-8")


def test_tidy_turns_capitals_into_ordinary_text() -> None:
    assert sources.tidy("CALLE DUQUE DE RIVAS, 28 ") == "Calle Duque de Rivas, 28"
    assert sources.tidy("C/ Babel_ 10") == "C/ Babel, 10"
    assert sources.tidy("Teatro Cervantes") == "Teatro Cervantes"
    assert sources.tidy(None) == ""


def test_bus_stops_are_one_place_per_stop_with_their_lines() -> None:
    parsed = sources.parse_bus_stops(read("lineasyparadas.csv"))
    stop = next(r for r in parsed.rows if r.source_id == "152")
    assert stop.name == "Postas - Lorenza Correa"
    assert stop.extra == {"code": "152", "lines": ["1"]}
    assert len({r.source_id for r in parsed.rows}) == len(parsed.rows)


def test_defibrillators_keep_hours_and_never_contacts() -> None:
    parsed = sources.parse_defibrillators(read("desfibriladores.geojson"))
    first = parsed.rows[0]
    assert first.source_id == "14284"
    assert first.name == "Biblioteca Miguel de Cervantes"
    assert first.hours.startswith("L-V de 09:00")
    assert "@" not in repr(parsed.rows)


def test_defibrillators_on_buses_have_no_id_and_are_skipped() -> None:
    text = (
        '{"features": [{"geometry": {"coordinates": [-4.42, 36.72]}, "properties": '
        '{"id": null, "nombre": "A18H-06975", "descripcion": "Bus 717. Línea:1"}}]}'
    )
    parsed = sources.parse_defibrillators(text)
    assert (parsed.rows, parsed.skipped) == ([], 1)


def test_taxi_ranks_lose_their_internal_code() -> None:
    parsed = sources.parse_taxi_ranks(read("paradasTaxi.geojson"))
    assert parsed.rows[0].name == "Armengual de la Mota"
    assert parsed.rows[0].hours == "24 horas"


def test_bike_parking_and_wifi() -> None:
    bikes = sources.parse_bike_parking(read("aparcamientosBici.geojson")).rows
    assert bikes[0].extra == {"spaces": 4}
    wifi = sources.parse_wifi(read("sedesWifi.geojson")).rows
    assert wifi[0].name.startswith("Centro municipal socialcultural del Perchel")


def test_points_outside_malaga_are_skipped() -> None:
    text = '{"features": [{"geometry": {"coordinates": [0, 0]}, "properties": {"ID": 1}}]}'
    assert sources.parse_bike_parking(text).skipped == 1


def test_distance_is_in_metres() -> None:
    # Plaza de la Constitución to the Cathedral: about 250 m.
    assert 200 < distance_m(36.7213, -4.4214, 36.7200, -4.4192) < 300


def _server(body: bytes | None) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503) if body is None else httpx.Response(200, content=body)

    return httpx.Client(
        base_url="https://datosabiertos.malaga.eu/recursos/", transport=httpx.MockTransport(handle)
    )


@pytest.mark.django_db
def test_importing_a_layer_replaces_it() -> None:
    Place.objects.create(
        layer=Layer.TAXI_RANK, source_id="gone", name="Old", latitude=36.72, longitude=-4.42
    )
    result = import_layer(Layer.TAXI_RANK, _server((DATA / "paradasTaxi.geojson").read_bytes()))
    assert (result.ok, result.stored, result.removed) == (True, 4, 1)
    assert not Place.objects.filter(source_id="gone").exists()
    # Importing again changes nothing.
    again = import_layer(Layer.TAXI_RANK, _server((DATA / "paradasTaxi.geojson").read_bytes()))
    assert (again.stored, again.removed) == (4, 0)
    assert Place.objects.filter(layer=Layer.TAXI_RANK).count() == 4


@pytest.mark.django_db
@pytest.mark.parametrize("body", [None, b'{"features": []}', b"<html>maintenance</html>"])
def test_a_bad_file_leaves_the_layer_as_it_was(body: bytes | None) -> None:
    Place.objects.create(
        layer=Layer.WIFI, source_id="1", name="Biblioteca", latitude=36.72, longitude=-4.42
    )
    result = import_layer(Layer.WIFI, _server(body))
    assert not result.ok
    assert Place.objects.filter(layer=Layer.WIFI).count() == 1


@pytest.mark.django_db
def test_nearby_sorts_by_distance_within_the_radius() -> None:
    centre = (36.7213, -4.4214)
    for source_id, lat in (("far", 36.7400), ("near", 36.7216), ("nearer", 36.7214)):
        Place.objects.create(
            layer=Layer.WIFI, source_id=source_id, name=source_id, latitude=lat, longitude=-4.4214
        )
    wifi = next(group for group in nearby(*centre) if group.layer == Layer.WIFI)
    assert [n.place.name for n in wifi.places] == ["nearer", "near"]
    assert wifi.places[0].metres == 11


@pytest.mark.django_db
def test_the_page() -> None:
    Place.objects.create(
        layer=Layer.BUS_STOP,
        source_id="152",
        name="Postas - Lorenza Correa",
        latitude=36.7214,
        longitude=-4.4214,
        extra={"code": "152", "lines": ["1", "C1"]},
    )
    client = Client()
    start = client.get("/cerca/").content.decode()
    assert "Usar mi ubicación" in start and "Churriana" in start
    page = client.get("/cerca/?lat=36.7213&lon=-4.4214").content.decode()
    assert "A menos de 800 metros de <strong>Centro</strong>" in page
    assert "Postas - Lorenza Correa" in page and "11 m" in page
    assert "fuera de Málaga" in client.get("/cerca/?lat=40.41&lon=-3.70").content.decode()
    assert "Usar mi ubicación" in client.get("/cerca/?lat=abc&lon=1").content.decode()
