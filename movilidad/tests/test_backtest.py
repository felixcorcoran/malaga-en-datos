"""Replaying the forecast on past days."""

from datetime import date, datetime, timedelta

import pytest
from django.test import Client

from movilidad.backtest import score_all, score_day
from movilidad.models import CarPark, CarParkReading, ForecastScore
from movilidad.queries import Point
from movilidad.sources import MADRID

TYPICAL = [Point(h + 0.5, v) for h, v in [(9, 100.0), (10, 60.0), (11, 20.0)]]


def test_a_day_as_usual_has_no_misses_for_the_typical_guess() -> None:
    seen = [Point(9.0, 120), Point(9.5, 100), Point(10.5, 60), Point(11.5, 20)]
    misses = score_day(TYPICAL, seen, most=200)
    # From 9:00 it forecasts 10:xx and 11:xx; from 10:00 nothing was read close enough.
    assert len(misses) == 2
    assert [m.typical for m in misses] == [0, 0]
    assert [m.unchanged for m in misses] == [60, 100]
    assert all(m.forecast < m.unchanged for m in misses)


def test_no_reading_at_the_hour_no_check() -> None:
    assert score_day(TYPICAL, [Point(9.5, 100)], most=200) == []
    assert score_day([], [Point(9.0, 100), Point(10.5, 60)], most=200) == []


def _reading(car_park: CarPark, day: date, hour: int, minute: int, free: int) -> None:
    at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=MADRID)
    CarParkReading.objects.create(car_park=car_park, observed_at=at, free_spaces=free)


@pytest.mark.django_db
def test_scores_are_stored_and_shown(client: Client) -> None:
    car_park = CarPark.objects.create(code="CE", name="Cervantes", in_catalogue=True)
    today = date(2026, 12, 8)
    # Three Tuesdays the same: the last one is checked against the two before.
    for weeks in (3, 2, 1):
        day = today - timedelta(weeks=weeks)
        for hour, free in [(9, 100), (10, 60), (11, 20)]:
            _reading(car_park, day, hour, 0, free + 10)
            _reading(car_park, day, hour, 30, free)
    assert score_all(today) == 1
    score = ForecastScore.objects.get(car_park=car_park)
    assert score.days == 2 and score.checks > 0
    assert score.forecast_error <= score.unchanged_error
    page = client.get("/aparcamientos/ce/").content.decode()
    assert "¿Acierta?" in page and "se equivocó de media" in page
