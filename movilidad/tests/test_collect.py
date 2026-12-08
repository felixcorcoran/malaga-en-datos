"""Collecting against a fake server that serves the recorded files."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from movilidad import collect, sources
from movilidad.models import BusLineHour, BusPosition, CarPark, CarParkReading, CollectionRun

DATA = Path(__file__).parent / "data"
FILES = {
    sources.CAR_PARKS: "ocupappublicosmun.csv",
    sources.CAR_PARK_CATALOGUE: "catalogo.csv",
    sources.BUSES: "lineasyubicaciones.csv",
}
STORED, UNCHANGED, FAILED = (
    CollectionRun.Status.STORED,
    CollectionRun.Status.UNCHANGED,
    CollectionRun.Status.FAILED,
)

pytestmark = pytest.mark.django_db


def server(
    last_modified: str = "Tue, 08 Dec 2026 11:45:03 GMT",
    broken: set[str] = frozenset(),  # type: ignore[assignment]
    requests: list[str] | None = None,
) -> Callable[[], httpx.Client]:
    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/recursos/")
        if requests is not None:
            requests.append(path)
        if path in broken:
            return httpx.Response(503)
        if path not in FILES:
            return httpx.Response(404)
        headers = {"Last-Modified": last_modified} if path == sources.CAR_PARKS else {}
        return httpx.Response(200, content=(DATA / FILES[path]).read_bytes(), headers=headers)

    def make() -> httpx.Client:
        return httpx.Client(
            base_url="https://datosabiertos.malaga.eu/recursos/",
            transport=httpx.MockTransport(handle),
        )

    return make


def test_stores_car_park_readings_at_the_time_the_city_published_them() -> None:
    run = collect.collect_car_parks(server()())
    assert (run.status, run.rows) == (STORED, 12)
    assert CarParkReading.objects.count() == 12
    reading = CarParkReading.objects.get(car_park="AL")
    assert reading.free_spaces == 91
    assert reading.observed_at.isoformat() == "2026-12-08T11:45:03+00:00"


def test_car_parks_missing_from_the_catalogue_are_kept_without_a_name() -> None:
    collect.collect_car_parks(server()())
    assert CarPark.objects.get(code="CE").name == "Cervantes"
    sa = CarPark.objects.get(code="SA")
    assert (sa.name, sa.in_catalogue) == ("", False)


def test_the_catalogue_is_read_only_when_a_new_car_park_appears() -> None:
    requests: list[str] = []
    collect.collect_car_parks(server(requests=requests)())
    collect.collect_car_parks(
        server(last_modified="Tue, 08 Dec 2026 11:50:03 GMT", requests=requests)()
    )
    assert requests.count(sources.CAR_PARK_CATALOGUE) == 1


def test_collecting_the_same_file_twice_stores_it_once() -> None:
    collect.collect_car_parks(server()())
    again = collect.collect_car_parks(server()())
    assert again.status == UNCHANGED
    assert CarParkReading.objects.count() == 12

    later = collect.collect_car_parks(server(last_modified="Tue, 08 Dec 2026 11:50:03 GMT")())
    assert later.status == STORED
    assert CarParkReading.objects.count() == 24


def test_a_failed_download_is_recorded_and_stores_nothing() -> None:
    run = collect.collect_car_parks(server(broken={sources.CAR_PARKS})())
    assert run.status == FAILED
    assert "503" in run.error
    assert CarParkReading.objects.count() == 0
    assert CollectionRun.objects.get().status == FAILED


def test_without_the_catalogue_readings_are_still_stored() -> None:
    run = collect.collect_car_parks(server(broken={sources.CAR_PARK_CATALOGUE})())
    assert run.status == STORED
    assert not CarPark.objects.filter(in_catalogue=True).exists()


def test_stores_bus_positions_once() -> None:
    first = collect.collect_buses(server()())
    assert (first.status, first.rows) == (STORED, 20)
    again = collect.collect_buses(server()())
    assert (again.status, again.rows) == (UNCHANGED, 0)
    assert BusPosition.objects.count() == 20


def test_old_bus_positions_are_pruned(settings) -> None:  # type: ignore[no-untyped-def]
    settings.BUS_POSITIONS_KEEP_DAYS = 30
    collect.collect_buses(server()())
    BusPosition.objects.filter(bus="646").update(observed_at=timezone.now() - timedelta(days=31))
    assert collect.prune_bus_positions() == 1
    assert BusPosition.objects.count() == 19


def test_the_command_fails_when_a_source_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources, "client", server(broken={sources.BUSES}))
    with pytest.raises(CommandError, match="buses"):
        call_command("collect")
    # The other source was still collected.
    assert CarParkReading.objects.count() == 12


def test_the_command_rejects_unknown_sources() -> None:
    with pytest.raises(CommandError, match="Unknown source"):
        call_command("collect", "trains")


def _position(bus: str, line: str, at: str) -> BusPosition:
    return BusPosition(
        bus=bus,
        line=line,
        direction=1,
        latitude=36.72,
        longitude=-4.42,
        observed_at=datetime.fromisoformat(at),
    )


def test_buses_are_counted_per_line_and_finished_hour() -> None:
    BusPosition.objects.bulk_create(
        [
            _position("1", "1", "2026-12-08T08:00:00+00:00"),
            _position("1", "1", "2026-12-08T08:05:00+00:00"),
            _position("2", "1", "2026-12-08T08:55:00+00:00"),
            _position("3", "C1", "2026-12-08T08:30:00+00:00"),
            _position("1", "1", "2026-12-08T09:00:00+00:00"),
            # The current hour is not finished, so it waits.
            _position("1", "1", "2026-12-08T10:10:00+00:00"),
        ]
    )
    now = datetime.fromisoformat("2026-12-08T10:20:00+00:00")
    assert collect.summarise_bus_hours(now) == 3
    summary = {(s.line, s.hour.hour): (s.buses, s.samples) for s in BusLineHour.objects.all()}
    assert summary == {("1", 8): (2, 3), ("C1", 8): (1, 1), ("1", 9): (1, 1)}


def test_a_late_position_updates_the_last_summarised_hour() -> None:
    BusPosition.objects.bulk_create([_position("1", "1", "2026-12-08T09:00:00+00:00")])
    now = datetime.fromisoformat("2026-12-08T10:20:00+00:00")
    collect.summarise_bus_hours(now)
    BusPosition.objects.bulk_create([_position("2", "1", "2026-12-08T09:59:00+00:00")])
    collect.summarise_bus_hours(now)
    assert BusLineHour.objects.get(line="1").buses == 2


def test_positions_are_summarised_before_they_are_pruned(settings) -> None:  # type: ignore[no-untyped-def]
    settings.BUS_POSITIONS_KEEP_DAYS = 30
    old = timezone.now() - timedelta(days=40)
    BusPosition.objects.create(
        bus="1", line="1", direction=1, latitude=36.72, longitude=-4.42, observed_at=old
    )
    collect.prune_bus_positions()
    assert not BusPosition.objects.exists()
    assert BusLineHour.objects.get(line="1").buses == 1


def test_a_busy_portal_is_asked_again() -> None:
    answers = iter([503, 503, 200])

    def handle(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        body = (DATA / FILES[sources.BUSES]).read_bytes() if status == 200 else b""
        return httpx.Response(status, content=body)

    http = httpx.Client(base_url="https://x/recursos/", transport=httpx.MockTransport(handle))
    assert collect.collect_buses(http).status == STORED
