"""Metropolitan buses: reading the GTFS feed, importing it, next departures, the pages."""

import io
import json
import zipfile
from datetime import date, datetime

import httpx
import pytest
from django.core.cache import cache
from django.test import Client

from transporte import gtfs, live
from transporte.importer import import_feed
from transporte.models import Route, RouteStop, Stop
from transporte.queries import stops_near

# A tiny feed in the shape of the real one (header quirks included): one
# Málaga line with two directions, one Sevilla line, a stop with a broken point.
FILES = {
    "agency.txt": (
        "agency_id, agency_name,agency_url,agency_timezone\n"
        "CTMAM,Red de Consorcios de Transporte de Andalucía - Área de Málaga,"
        "http://www.ctmam.es,Europe/Madrid\n"
        "CTMAS,Red de Consorcios de Transporte de Andalucía - Área de Sevilla,"
        "http://siu.ctas.ctan.es,Europe/Madrid\n"
    ),
    "routes.txt": (
        "route_id,agency_id,route_short_name,route_long_name,route_type,route_url,route_color\n"
        '4_1,CTMAM,"M-110","Málaga-Torremolinos-Benalmádena Costa",3,https://x/4_1,006600\n'
        '1_204,CTMAS,"1061","M-106 Carmona - El Viso",3,,FFFF00\n'
    ),
    "stops.txt": (
        "stop_id,stop_name,stop_lat,stop_lon\n"
        '4_149,"Terminal Muelle Heredia",36.7162,-4.4204\n'
        '4_150,"Estación Tren Málaga",36.7110,-4.4310\n'
        '4_151,"Torrenueva",36.5900,-4.5300\n'
        '1_10,"Carmona",37.4700,-5.6400\n'
        '1_11,"Sin sitio",0,0\n'
    ),
    "trips.txt": (
        "route_id,service_id,trip_id,trip_headsign,direction_id,shape_id\n"
        "4_1,weekdays,t1,,0,s1\n"
        "4_1,weekdays,t2,,0,s1\n"
        "4_1,weekdays,t3,,1,s2\n"
        "4_1,sundays,t4,,1,s2\n"
        "1_204,weekdays,t5,,0,s3\n"
    ),
    "stop_times.txt": (
        "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
        "t1,08:00:00,08:00:00,4_149,1\n"
        "t1,08:05:00,08:05:00,4_150,2\n"
        "t1,08:40:00,08:40:00,4_151,3\n"
        "t2,09:00:00,09:00:00,4_149,1\n"
        "t2,09:40:00,09:40:00,4_151,2\n"
        "t3,10:00:00,10:00:00,4_151,1\n"
        "t3,10:40:00,10:40:00,4_149,2\n"
        "t5,07:00:00,07:00:00,1_10,1\n"
        "t5,07:30:00,07:30:00,1_11,2\n"
    ),
    "shapes.txt": (
        "shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence\n"
        "s1,36.590000,-4.530000,2\n"
        "s1,36.716216,-4.420471,0\n"
        "s1,36.711000,-4.431000,1\n"
        "s2,36.59,-4.53,0\n"
        "s2,36.7162,-4.4204,1\n"
    ),
    "calendar.txt": (
        "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
        "weekdays,1,1,1,1,1,0,0,20260901,20270630\n"
        "sundays,0,0,0,0,0,0,1,20260901,20270630\n"
    ),
    "calendar_dates.txt": "service_id,date,exception_type\nsundays,20261209,1\n",
}


def feed_zip(files: dict[str, str] = FILES) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, text in files.items():
            # The real files start with a byte order mark.
            z.writestr(name, "﻿" + text)
    return buffer.getvalue()


def test_names_codes_and_colours() -> None:
    assert gtfs.split_name("1061", "M-106 Carmona - El Viso") == ("M-106", "Carmona - El Viso")
    assert gtfs.split_name("M-110", "Málaga-Torremolinos") == ("M-110", "Málaga-Torremolinos")
    assert gtfs.split_name("0111", "Granada - Peligros") == ("0111", "Granada - Peligros")
    assert gtfs.tidy_colour("ff0033") == "#FF0033"
    assert gtfs.tidy_colour("red") == ""


def test_thinning_keeps_both_ends() -> None:
    points = [(float(i), 0.0) for i in range(1000)]
    thinned = gtfs.thin(points, keep=50)
    assert len(thinned) == 50 and thinned[0] == points[0] and thinned[-1] == points[-1]


def test_the_reference_day_is_the_next_wednesday() -> None:
    assert gtfs.next_weekday(date(2026, 12, 8)) == date(2026, 12, 9)  # a Tuesday
    assert gtfs.next_weekday(date(2026, 12, 9)) == date(2026, 12, 16)  # a Wednesday


def test_reads_the_feed() -> None:
    with zipfile.ZipFile(io.BytesIO(feed_zip())) as archive:
        feed = gtfs.read_feed(archive, date(2026, 12, 8))
    assert [a.name for a in feed.areas] == ["Área de Málaga", "Área de Sevilla"]
    sevilla = next(r for r in feed.routes if r.id == "1_204")
    assert (sevilla.code, sevilla.name, sevilla.colour) == ("M-106", "Carmona - El Viso", "#FFFF00")
    # The longest trip gives the stops; the shape comes in order.
    assert feed.patterns[("4_1", "0")] == ["4_149", "4_150", "4_151"]
    assert feed.paths[("4_1", "0")][0] == (36.71622, -4.42047)
    # Wednesday 9: three weekday trips plus the Sunday one added that day.
    assert feed.weekday_trips == {"4_1": 4, "1_204": 1}
    assert "1_11" not in {s.id for s in feed.stops}


def _api(feed: bytes, status: int = 200) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, content=feed))
    )


@pytest.mark.django_db
def test_imports_and_replaces_everything() -> None:
    for _ in range(2):
        result = import_feed(_api(feed_zip()), today=date(2026, 12, 8))
        assert result.ok and result.routes == 2 and result.stops == 4
    route = Route.objects.get(id="4_1")
    assert route.weekday_trips == 4 and route.area.name == "Área de Málaga"
    assert set(route.paths) == {"0", "1"}
    # The stop without a place is not stored, nor its place on the route.
    assert list(RouteStop.objects.filter(route="1_204").values_list("stop", flat=True)) == ["1_10"]
    assert Stop.objects.get(id="4_149").number == "149"


@pytest.mark.django_db
def test_a_bad_download_keeps_what_was_stored() -> None:
    import_feed(_api(feed_zip()), today=date(2026, 12, 8))
    assert not import_feed(_api(b"oops", status=503)).ok
    assert not import_feed(_api(b"not a zip")).ok
    broken = dict(FILES, **{"routes.txt": "route_id,agency_id\n"})
    assert not import_feed(_api(feed_zip(broken))).ok
    assert Route.objects.count() == 2


def test_text_contrast_on_line_colours() -> None:
    assert Route(colour="#FFFF00").badge_style.endswith("color: #1c1917")
    assert Route(colour="#006600").badge_style.endswith("color: #ffffff")
    assert Route(colour="").badge_style == ""


SERVICES = {
    "servicios": [
        {
            "idLinea": "19",
            "linea": "M-160",
            "servicio": "14:51",
            "destino": "Rincón  de la Victoria",
        },
        {"idLinea": "1", "linea": "M-110", "servicio": "14:45", "destino": "Flatotel"},
        {"linea": "sin id"},
    ]
}


def test_next_departures_are_asked_once_a_minute() -> None:
    cache.clear()
    asked = []

    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(request.url)
        return httpx.Response(200, content=json.dumps(SERVICES))

    now = datetime(2026, 12, 8, 14, 44, tzinfo=live.MADRID)
    http = httpx.Client(transport=httpx.MockTransport(handle))
    departures = live.next_departures("4", "149", now=now, http=http)
    assert departures is not None
    assert [(d.time, d.line, d.route_id) for d in departures] == [
        ("14:45", "M-110", "4_1"),
        ("14:51", "M-160", "4_19"),
    ]
    assert departures[1].destination == "Rincón de la Victoria"
    assert asked[0].params["horaIni"] == "08-12-2026 14:44"
    assert asked[0].params["horaFin"] == "08-12-2026 15:44"
    live.next_departures("4", "149", now=now, http=http)
    assert len(asked) == 1


def test_a_failing_api_says_so() -> None:
    cache.clear()
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    assert live.next_departures("4", "149", http=http) is None


@pytest.mark.django_db
def test_pages(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "Todavía no se han cargado" in client.get("/transporte/").content.decode()
    import_feed(_api(feed_zip()), today=date(2026, 12, 8))
    departures = [live.Departure("14:45", "M-110", "4_1", "Flatotel")]
    monkeypatch.setattr(live, "next_departures", lambda area, stop: departures)

    home = client.get("/transporte/").content.decode()
    assert "Área de Málaga" in home and "1 línea" in home
    assert "Terminal Muelle Heredia" in client.get("/transporte/?q=muelle").content.decode()
    assert "Ninguna parada" in client.get("/transporte/?q=zzzz").content.decode()

    area = client.get("/transporte/ctmam/").content.decode()
    assert "M-110" in area and "4 <small>viajes" in area
    line = client.get("/transporte/linea/4_1/").content.decode()
    assert "hacia Torrenueva" in line and '"paths"' in line
    stop = client.get("/transporte/parada/4_149/").content.decode()
    assert "hacia Flatotel" in stop and "14:45" in stop and "Málaga-Torremolinos" in stop

    monkeypatch.setattr(live, "next_departures", lambda area, stop: None)
    assert "No se ha podido consultar" in client.get("/transporte/parada/4_149/").content.decode()
    assert client.get("/transporte/linea/9_9/").status_code == 404
    assert client.get("/transporte/parada/9_9/").status_code == 404
    assert client.get("/transporte/nada/").status_code == 404


@pytest.mark.django_db
def test_stops_near_a_point_with_their_lines() -> None:
    import_feed(_api(feed_zip()), today=date(2026, 12, 8))
    assert [n.stop.id for n in stops_near(36.7162, -4.4204)] == ["4_149"]
    near = stops_near(36.7162, -4.4204, radius_m=1500)
    assert [n.stop.id for n in near] == ["4_149", "4_150"]
    assert near[0].metres == 0 and [r.id for r in near[0].routes] == ["4_1"]
    assert stops_near(37.9, -3.0) == []
