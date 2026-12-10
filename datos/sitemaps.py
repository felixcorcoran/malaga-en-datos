"""sitemap.xml: every page worth finding, about 7.000 of them."""

from typing import Any

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from andalucia.models import Municipality
from movilidad.models import CarPark
from movilidad.queries import known_lines
from transporte.models import Route, Stop


class Pages(Sitemap):
    changefreq = "daily"
    priority = 0.8

    def items(self) -> list[str]:
        return [
            "home", "car_parks", "buses", "near", "budget", "councils",
            "compare", "transport", "trains", "cruises", "downloads", "state", "about",
        ]  # fmt: skip

    def location(self, item: str) -> str:
        return reverse(item)


class CarParks(Sitemap):
    changefreq = "hourly"

    def items(self) -> Any:
        return CarPark.objects.order_by("code")

    def location(self, item: CarPark) -> str:
        return reverse("car_park", args=[item.code.lower()])


class BusLines(Sitemap):
    changefreq = "hourly"

    def items(self) -> list[str]:
        return known_lines()

    def location(self, item: str) -> str:
        return reverse("bus_line", args=[item])


class Councils(Sitemap):
    changefreq = "monthly"

    def items(self) -> Any:
        return Municipality.objects.filter(accounts__isnull=False).distinct().order_by("code")

    def location(self, item: Municipality) -> str:
        return reverse("council", args=[item.code])


class Routes(Sitemap):
    changefreq = "weekly"

    def items(self) -> Any:
        return Route.objects.order_by("id")

    def location(self, item: Route) -> str:
        return reverse("route", args=[item.id])


class Stops(Sitemap):
    changefreq = "weekly"
    priority = 0.3

    def items(self) -> Any:
        return Stop.objects.filter(route_stops__isnull=False).distinct().order_by("id")

    def location(self, item: Stop) -> str:
        return reverse("stop", args=[item.id])


SITEMAPS = {
    "paginas": Pages,
    "aparcamientos": CarParks,
    "lineas-emt": BusLines,
    "ayuntamientos": Councils,
    "lineas-metropolitanas": Routes,
    "paradas": Stops,
}
