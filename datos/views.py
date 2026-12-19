from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

from django.db import connection
from django.http import Http404, HttpRequest, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.formats import date_format

from andalucia import queries as andalucia_queries
from andalucia.models import AccountsYear, Municipality
from gasto.templatetags.money import millions
from movilidad import queries as movilidad_queries
from movilidad.models import CarPark
from movilidad.sources import MADRID

from . import cards, exports, status


def robots(request: HttpRequest) -> HttpResponse:
    sitemap = request.build_absolute_uri("/sitemap.xml")
    lines = ["User-agent: *", "Disallow: /admin/", "Disallow: /datos/*.csv$", f"Sitemap: {sitemap}"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def state(request: HttpRequest) -> HttpResponse:
    return render(
        request,
        "datos/state.html",
        {
            "collections": status.collections(),
            "stored": status.stored(),
            "imports": status.imports(),
            "now": timezone.now(),
        },
    )


def downloads(request: HttpRequest) -> HttpResponse:
    today = timezone.localdate()
    return render(
        request,
        "datos/downloads.html",
        {
            "car_parks": CarPark.objects.order_by("name", "code"),
            "car_park_months": exports.months_since(exports.first_reading(), today),
            "bus_months": exports.months_since(exports.first_bus_hour(), today),
            "accounts_years": AccountsYear.objects.filter(councils__gt=0).order_by("-year"),
        },
    )


def _month(text: str) -> tuple[int, int]:
    try:
        year, month = (int(part) for part in text.split("-"))
    except ValueError:
        raise Http404("Bad month") from None
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise Http404("Bad month")
    return year, month


def _csv(rows: Iterator[list[Any]], name: str, past: bool) -> StreamingHttpResponse:
    # The rows are read while streaming, after the 200 is sent. Connect first, so
    # a database that is down gives a clean 503 (datos.middleware) and not a cut file.
    connection.ensure_connection()
    response = StreamingHttpResponse(
        exports.csv_lines(rows), content_type="text/csv; charset=utf-8"
    )
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    # A finished month does not change; the current one does.
    response["Cache-Control"] = f"public, max-age={86400 if past else 300}"
    return response


def _is_past(year: int, month: int) -> bool:
    today = timezone.localdate()
    return (year, month) < (today.year, today.month)


def car_park_csv(request: HttpRequest, code: str, month: str) -> StreamingHttpResponse:
    car_park = get_object_or_404(CarPark, code__iexact=code)
    year, number = _month(month)
    rows = exports.car_park_rows(car_park, year, number)
    return _csv(rows, f"aparcamiento-{car_park.code.lower()}-{month}.csv", _is_past(year, number))


def buses_csv(request: HttpRequest, month: str) -> StreamingHttpResponse:
    year, number = _month(month)
    return _csv(exports.bus_rows(year, number), f"autobuses-{month}.csv", _is_past(year, number))


def accounts_csv(request: HttpRequest, year: int) -> StreamingHttpResponse:
    chosen = get_object_or_404(AccountsYear, year=year)
    rows = exports.accounts_rows(chosen)
    return _csv(rows, f"cuentas-ayuntamientos-{year}.csv", year < date.today().year - 1)


# Share images change at most daily: let browsers and platforms keep them a day.
CARD_CACHE = "public, max-age=86400"


def _png(card: cards.Card) -> HttpResponse:
    response = HttpResponse(cards.render(card), content_type="image/png")
    response["Cache-Control"] = CARD_CACHE
    return response


# La imagen general no se dibuja: es la de la web en el portfolio (datos/images/web.png)
SITE_CARD = Path(__file__).resolve().parent / "images" / "web.png"


def site_card(request: HttpRequest) -> HttpResponse:
    response = HttpResponse(SITE_CARD.read_bytes(), content_type="image/png")
    response["Cache-Control"] = CARD_CACHE
    return response


def council_card(request: HttpRequest, code: str) -> HttpResponse:
    municipality = get_object_or_404(
        Municipality.objects.select_related("province__region"), code=code
    )
    year = (
        AccountsYear.objects.filter(accounts__municipality=municipality, accounts__population__gt=0)
        .order_by("-year")
        .first()
    )
    detail = andalucia_queries.detail(municipality, year) if year else None
    if detail is None:
        raise Http404("No accounts for this council")
    typical = detail.typical_per_person
    return _png(
        cards.Card(
            kicker=f"{municipality.province.name} · cuentas de {detail.accounts.year_id}",
            title=municipality.name,
            figure=millions(detail.per_person),
            figure_label="gastados por habitante",
            note=f"Lo típico en municipios {detail.band.name}: {millions(typical)}"
            if typical is not None
            else "",
        )
    )


def car_park_card(request: HttpRequest, code: str) -> HttpResponse:
    car_park = get_object_or_404(CarPark, code=code.upper())
    today = timezone.now().astimezone(MADRID).date()
    day = movilidad_queries.car_park_day(car_park, today)
    weekday = date_format(today, "l")
    return _png(
        cards.Card(
            kicker="Aparcamiento municipal · plazas libres",
            title=car_park.label,
            curve=[p.value for p in day.typical],
            curve_label=f"Plazas libres en un {weekday} normal, de 0 a 24 h" if day.typical else "",
            note="" if day.typical else "Plazas libres ahora y a cada hora de un día normal",
        )
    )
