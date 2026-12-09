"""The pages and the numbers behind them."""

from datetime import date, datetime, timedelta

import pytest
from django.test import Client
from django.utils import timezone

from movilidad import charts, queries
from movilidad.models import BusLineHour, BusPosition, CarPark, CarParkReading
from movilidad.sources import MADRID

pytestmark = pytest.mark.django_db
TUESDAY = date(2026, 12, 8)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=MADRID)


@pytest.fixture
def cervantes() -> CarPark:
    return CarPark.objects.create(
        code="CE",
        name="Cervantes",
        address="Calle Cervantes, Málaga",
        latitude=36.72,
        longitude=-4.41,
        in_catalogue=True,
    )


def test_a_typical_day_averages_the_same_weekday_in_malaga_time(cervantes: CarPark) -> None:
    for weeks_ago, free in ((1, 100), (2, 50)):
        past = TUESDAY - timedelta(weeks=weeks_ago)
        CarParkReading.objects.create(
            car_park=cervantes, observed_at=at(past, 9, 10), free_spaces=free
        )
    # A Monday and an evening hour do not count for 9h on a Tuesday.
    CarParkReading.objects.create(
        car_park=cervantes, observed_at=at(TUESDAY - timedelta(days=1), 9), free_spaces=0
    )
    CarParkReading.objects.create(
        car_park=cervantes, observed_at=at(TUESDAY - timedelta(weeks=1), 20), free_spaces=7
    )
    CarParkReading.objects.create(
        car_park=cervantes, observed_at=at(TUESDAY, 9, 30), free_spaces=80
    )

    day = queries.car_park_day(cervantes, TUESDAY)
    assert queries.Point(9.5, 75.0) in day.typical
    assert queries.Point(20.5, 7.0) in day.typical
    assert day.today == [queries.Point(9.5, 80)]
    assert day.weeks_of_history == 2


def test_buses_now_keeps_the_latest_position_of_each_bus() -> None:
    now = timezone.now()
    for bus, line, minutes_ago in (
        ("1", "1", 0),
        ("1", "1", 5),
        ("2", "1", 2),
        ("3", "C1", 1),
        ("4", "2", 60),
    ):
        BusPosition.objects.create(
            bus=bus,
            line=line,
            direction=1,
            latitude=36.7,
            longitude=-4.4,
            observed_at=now - timedelta(minutes=minutes_ago),
        )
    snapshot, lines = queries.buses_now()
    assert sorted(b.bus for b in snapshot.rows) == ["1", "2", "3"]
    assert [(n.line, n.buses) for n in lines] == [("1", 2), ("C1", 1)]
    assert not snapshot.stale


def test_old_data_is_called_stale(cervantes: CarPark) -> None:
    CarParkReading.objects.create(
        car_park=cervantes, observed_at=timezone.now() - timedelta(hours=2), free_spaces=3
    )
    assert queries.car_parks_now().stale
    assert "Datos atrasados" in Client().get("/aparcamientos/").content.decode()


def test_the_chart_scales_to_the_data() -> None:
    chart = charts.day_chart([queries.Point(0, 0), queries.Point(24, 180)], [])
    assert chart.today.startswith(f"M{float(chart.plot_left)},{float(chart.plot_bottom)}")
    assert chart.y_ticks[-1].label == "200"
    assert charts.day_chart([], []).empty


def test_every_page_answers(cervantes: CarPark) -> None:
    CarPark.objects.create(code="SA", in_catalogue=False)
    CarParkReading.objects.create(car_park=cervantes, observed_at=timezone.now(), free_spaces=0)
    BusPosition.objects.create(
        bus="9", line="1", direction=1, latitude=36.7, longitude=-4.4, observed_at=timezone.now()
    )
    BusLineHour.objects.create(
        line="1", hour=timezone.now() - timedelta(hours=2), buses=4, samples=12
    )
    client = Client()
    for url, text in (
        ("/", "plazas libres"),
        ("/aparcamientos/", "Lleno"),
        ("/aparcamientos/ce/", "Cervantes"),
        ("/aparcamientos/sa/", "no aparece en el catálogo"),
        ("/autobuses/", "1 autobuses en 1 líneas"),
        ("/autobuses/linea/1/", "autobus ahora"),
        ("/acerca/", "CC BY 4.0"),
    ):
        response = client.get(url)
        assert response.status_code == 200, url
        assert text in response.content.decode(), url
    assert client.get("/aparcamientos/xx/").status_code == 404
    assert client.get("/autobuses/linea/99/").status_code == 404


@pytest.mark.parametrize(
    ("free", "level"),
    [(None, "none"), (0, "full"), (5, "full"), (6, "few"), (49, "few"), (50, "ok")],
)
def test_car_park_map_colours_by_free_spaces(free: int | None, level: str) -> None:
    from movilidad.views import space_level

    assert space_level(free) == level
