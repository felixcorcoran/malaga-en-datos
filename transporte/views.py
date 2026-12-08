from dataclasses import dataclass

from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from . import live
from .models import Area, FeedImport, Route, RouteStop, Stop

DIRECTIONS = {"0": "Ida", "1": "Vuelta"}
SEARCH_LIMIT = 30


@dataclass(frozen=True)
class Direction:
    name: str
    to: str
    stops: list[Stop]


def _feed() -> FeedImport | None:
    return FeedImport.objects.order_by("-imported_at").first()


def _with_counts() -> list[Area]:
    """Areas with their number of lines and stops, in three small queries."""
    lines = dict(Route.objects.values_list("area").annotate(n=Count("id")).values_list("area", "n"))
    stops = dict(Stop.objects.values_list("area").annotate(n=Count("id")).values_list("area", "n"))
    found = list(Area.objects.all())
    for a in found:
        a.lines = lines.get(a.code, 0)  # type: ignore[attr-defined]
        a.stop_count = stops.get(a.code, 0)  # type: ignore[attr-defined]
    return found


def areas(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()[:60]
    found = []
    if len(query) >= 3:
        found = list(
            Stop.objects.filter(name__icontains=query)
            .select_related("area")
            .order_by("area__name", "name")[:SEARCH_LIMIT]
        )
    return render(
        request,
        "transporte/areas.html",
        {
            "areas": _with_counts(),
            "feed": _feed(),
            "query": query,
            "found": found,
            "search_limit": SEARCH_LIMIT,
        },
    )


def area(request: HttpRequest, slug: str) -> HttpResponse:
    chosen = get_object_or_404(Area, code=slug.upper())
    routes = chosen.routes.order_by("code", "name")
    return render(
        request,
        "transporte/area.html",
        {"area": chosen, "routes": routes, "feed": _feed()},
    )


def route(request: HttpRequest, route_id: str) -> HttpResponse:
    chosen = get_object_or_404(Route.objects.select_related("area"), id=route_id)
    directions: list[Direction] = []
    for direction, name in DIRECTIONS.items():
        stops = [
            rs.stop
            for rs in RouteStop.objects.filter(route=chosen, direction=direction)
            .select_related("stop")
            .order_by("position")
        ]
        if stops:
            directions.append(Direction(name, stops[-1].name, stops))
    colour = chosen.colour or "#c2410c"
    paths = [{"points": points, "colour": colour} for points in chosen.paths.values()]
    seen = {s.id: s for d in directions for s in d.stops}
    markers = [
        {
            "lat": s.lat,
            "lon": s.lon,
            "label": s.name,
            "url": reverse("stop", args=[s.id]),
            "small": True,
        }
        for s in seen.values()
    ]
    return render(
        request,
        "transporte/route.html",
        {
            "route": chosen,
            "directions": directions,
            "paths": paths,
            "markers": markers,
            "feed": _feed(),
        },
    )


def stop(request: HttpRequest, stop_id: str) -> HttpResponse:
    chosen = get_object_or_404(Stop.objects.select_related("area"), id=stop_id)
    routes = Route.objects.filter(route_stops__stop=chosen).distinct().order_by("code")
    nearby = (
        Stop.objects.filter(
            ~Q(id=chosen.id),
            lat__range=(chosen.lat - 0.002, chosen.lat + 0.002),
            lon__range=(chosen.lon - 0.0025, chosen.lon + 0.0025),
        )
        .annotate(lines=Count("route_stops__route", distinct=True))
        .filter(lines__gt=0)[:6]
    )
    departures = live.next_departures(chosen.area.number, chosen.number)
    names = {r.id: r for r in routes}
    leaving = None if departures is None else [(d, names.get(d.route_id)) for d in departures]
    return render(
        request,
        "transporte/stop.html",
        {
            "stop": chosen,
            "routes": routes,
            "nearby": nearby,
            "departures": leaving,
            "markers": [{"lat": chosen.lat, "lon": chosen.lon, "label": chosen.name}],
        },
    )
