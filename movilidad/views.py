from django.db.models import Max
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone

from . import charts, queries
from .forecast import forecast
from .models import CarPark, ForecastScore
from .sources import MADRID


def home(request: HttpRequest) -> HttpResponse:
    car_parks = queries.car_parks_now()
    buses, lines = queries.buses_now()
    return render(
        request,
        "movilidad/home.html",
        {
            "car_parks": car_parks,
            "free_total": sum(c.free_spaces or 0 for c in car_parks.rows),
            "buses": buses,
            "line_count": len(lines),
        },
    )


# Free spaces at or under FEW_SPACES read as "almost full" on the map; under
# SOME_SPACES, as "few". The open data gives no capacity, so these are plain counts.
FEW_SPACES = 5
SOME_SPACES = 50


def space_level(free: int | None) -> str:
    if free is None:
        return "none"
    if free <= FEW_SPACES:
        return "full"
    if free < SOME_SPACES:
        return "few"
    return "ok"


def car_parks(request: HttpRequest) -> HttpResponse:
    snapshot = queries.car_parks_now()
    markers = [
        {
            "lat": row.car_park.latitude,
            "lon": row.car_park.longitude,
            "label": f"{row.car_park.label}: "
            + ("sin datos" if row.free_spaces is None else f"{row.free_spaces} libres"),
            "url": reverse("car_park", args=[row.car_park.code.lower()]),
            "id": row.car_park.code.lower(),
            "count": "—" if row.free_spaces is None else str(row.free_spaces),
            "level": space_level(row.free_spaces),
        }
        for row in snapshot.rows
        if row.car_park.latitude and row.car_park.longitude
    ]
    return render(request, "movilidad/car_parks.html", {"snapshot": snapshot, "markers": markers})


def _bus_markers(buses: list[queries.BusNow], link: bool) -> list[dict[str, object]]:
    return [
        {
            "lat": b.latitude,
            "lon": b.longitude,
            "label": f"Línea {b.line} · bus {b.bus}",
            "url": reverse("bus_line", args=[b.line]) if link else None,
            "small": True,
        }
        for b in buses
    ]


def car_park(request: HttpRequest, code: str) -> HttpResponse:
    car_park = get_object_or_404(CarPark, code=code.upper())
    today = timezone.now().astimezone(MADRID).date()
    day = queries.car_park_day(car_park, today)
    snapshot = queries.car_parks_now()
    now = next((c for c in snapshot.rows if c.car_park.code == car_park.code), None)
    local_now = timezone.now().astimezone(MADRID)
    most = car_park.readings.aggregate(most=Max("free_spaces"))["most"]
    coming = forecast(
        day.typical,
        local_now.hour + local_now.minute / 60,
        now.free_spaces if now and not snapshot.stale else None,
        most,
    )
    return render(
        request,
        "movilidad/car_park.html",
        {
            "car_park": car_park,
            "now": now,
            "day": day,
            "today": today,
            "chart": charts.day_chart(day.today, day.typical),
            "forecast": coming,
            "score": ForecastScore.objects.filter(car_park=car_park).first(),
        },
    )


def buses(request: HttpRequest) -> HttpResponse:
    snapshot, lines = queries.buses_now()
    return render(
        request,
        "movilidad/buses.html",
        {"snapshot": snapshot, "lines": lines, "markers": _bus_markers(snapshot.rows, link=True)},
    )


def bus_line(request: HttpRequest, line: str) -> HttpResponse:
    if line not in queries.known_lines():
        raise Http404("Unknown line")
    today = timezone.now().astimezone(MADRID).date()
    day = queries.line_day(line, today)
    snapshot, lines = queries.buses_now()
    positions = [b for b in snapshot.rows if b.line == line]
    return render(
        request,
        "movilidad/bus_line.html",
        {
            "line": line,
            "now": next((n.buses for n in lines if n.line == line), 0),
            "snapshot": snapshot,
            "positions": positions,
            "markers": _bus_markers(positions, link=False),
            "day": day,
            "today": today,
            "chart": charts.day_chart(day.today, day.typical),
        },
    )


def about(request: HttpRequest) -> HttpResponse:
    return render(request, "movilidad/about.html")
