"""Renfe Cercanías: stations from the timetable, trains from GTFS-realtime."""

import io
import json
import zipfile
from datetime import UTC, datetime

import httpx
import pytest
from django.core.cache import cache
from django.test import Client

from transporte import live, renfe
from transporte.importer import import_stations
from transporte.models import Station, TrainLine

# Cut from Renfe's files on 8/12/2026: padded columns as Renfe writes them.
TIMETABLE = {
    "routes.txt": (
        "route_id,route_short_name,route_long_name,route_type,route_color,route_text_color\n"
        "32T0001C1  ,C1  ,Málaga-Centro Alameda -Fuengirola ,2,4a8ccc,FFFFFF\n"
        "30T0001C3  ,C3  ,Sevilla-Santa Justa -Cazalla ,2,E4242D,FFFFFF\n"
        "10T0001C1  ,C1  ,Principe Pio -Aeropuerto-T4 ,2,75B6E0,FFFFFF\n"
    ),
    "trips.txt": (
        "route_id,service_id,trip_id,trip_headsign,wheelchair_accessible\n"
        "32T0001C1  ,1,3041M23364C1,,1\n"
        "30T0001C3  ,1,3041M17907C3,,1\n"
        "10T0001C1  ,1,3041M10001C1,,1\n"
    ),
    "stop_times.txt": (
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
        "3041M23364C1,10:00:00,10:00:00,54500,1\n"
        "3041M23364C1,10:05:00,10:05:00,54501,2\n"
        "3041M17907C3,10:00:00,10:00:00,51003,1\n"
        "3041M10001C1,10:00:00,10:00:00,18000,1\n"
    ),
    "stops.txt": (
        "stop_id,stop_name,stop_lat,stop_lon,wheelchair_boarding\n"
        "54500,Málaga M.Z. Cercanías,36.7113885,-4.4328909,1\n"
        "54501,Victoria Kent,36.6982,-4.4446,1\n"
        "51003,Sevilla-Santa Justa,37.3924955,-5.9749269,1\n"
        "18000,Madrid-Atocha Cercanías,40.4065,-3.6903,1\n"
    ),
}


def timetable_zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, text in TIMETABLE.items():
            archive.writestr(name, text)
    return out.getvalue()


def _vehicle(label: str, trip: str, stop: str, status: str = "INCOMING_AT") -> dict:  # type: ignore[type-arg]
    return {
        "id": f"VP_{label}",
        "vehicle": {
            "trip": {"tripId": trip},
            "position": {"latitude": 36.70, "longitude": -4.44},
            "currentStatus": status,
            "timestamp": "1796747041",
            "stopId": stop,
            "vehicle": {"id": label.split("-")[1], "label": f"{label}-PLATF.(2)"},
        },
    }


POSITIONS = {
    "entity": [
        _vehicle("C1-23364", "3041M23364C1", "54501"),
        _vehicle("C3-17907", "3041M17907C3", "51003", "STOPPED_AT"),
        _vehicle("C1-10001", "3041M10001C1", "18000"),  # Madrid: not ours
        {"id": "VP_R11", "vehicle": {"trip": {"tripId": "x"}, "stopId": "54500"}},  # no position
    ]
}
UPDATES = {
    "entity": [
        {"tripUpdate": {"trip": {"tripId": "3041M23364C1"}, "delay": 420}},
        {
            "tripUpdate": {
                "trip": {"tripId": "3041M17907C3"},
                "stopTimeUpdate": [{"arrival": {"delay": 60}, "stopId": "51003"}],
            }
        },
    ]
}


def test_stations_belong_to_the_network_of_their_trains() -> None:
    timetable = renfe.read_timetable(timetable_zip())
    assert {(s.id, s.network) for s in timetable.stations} == {
        ("54500", "32"),
        ("54501", "32"),
        ("51003", "30"),
    }
    assert [(line.network, line.code, line.colour) for line in timetable.lines] == [
        ("30", "C3", "#e4242d"),
        ("32", "C1", "#4a8ccc"),
    ]


def test_trains_with_their_delay() -> None:
    delays = renfe.read_delays(UPDATES)
    assert delays == {"3041M23364C1": 420, "3041M17907C3": 60}
    trains = renfe.read_trains(POSITIONS, delays, {"54500": "32", "54501": "32", "51003": "30"})
    assert [(t.network, t.line, t.delay_minutes) for t in trains] == [
        ("30", "C3", 1),
        ("32", "C1", 7),
    ]
    assert [t.line for t in trains] == ["C3", "C1"]
    assert trains[1].delay_minutes == 7 and trains[0].status == "STOPPED_AT"
    assert trains[0].seen_at == datetime.fromtimestamp(1796747041, UTC)


def _renfe(status: int = 200) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status)
        if request.url.host == "ssl.renfe.com":
            return httpx.Response(200, content=timetable_zip())
        body = POSITIONS if "vehicle_positions" in request.url.path else UPDATES
        return httpx.Response(200, content=json.dumps(body))

    return httpx.Client(transport=httpx.MockTransport(handle))


@pytest.mark.django_db
def test_import_keeps_what_was_stored_when_it_fails() -> None:
    assert import_stations(_renfe()).stops == 3
    assert TrainLine.objects.count() == 2
    assert not import_stations(_renfe(503)).ok
    assert Station.objects.count() == 3


@pytest.mark.django_db
def test_the_live_page(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    cache.clear()
    assert "Todavía no se han cargado" in client.get("/transporte/cercanias/").content.decode()
    import_stations(_renfe())
    found = live.trains(_renfe())
    assert found is not None and len(found) == 2

    monkeypatch.setattr(live, "trains", lambda: found)
    page = client.get("/transporte/cercanias/").content.decode()
    assert "2 trenes en marcha" in page
    assert "llegando a Victoria Kent" in page and "7 min tarde" in page
    assert "en Sevilla-Santa Justa" in page
    malaga = client.get("/transporte/cercanias/malaga/").content.decode()
    assert "1 tren en marcha" in malaga and "Santa Justa" not in malaga.split("<h2>")[1]
    assert client.get("/transporte/cercanias/huelva/").status_code == 404

    monkeypatch.setattr(live, "trains", lambda: None)
    assert "No se ha podido consultar" in client.get("/transporte/cercanias/").content.decode()


@pytest.mark.django_db
def test_renfe_down_is_none_and_not_cached() -> None:
    cache.clear()
    import_stations(_renfe())
    assert live.trains(_renfe(500)) is None
    assert live.trains(_renfe()) is not None
