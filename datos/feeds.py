"""RSS feeds, so a reader can be told when something new arrives without an account.

- What is new: each year of council accounts, initial budgets and Málaga's
  budget, as it is imported.
- One council: each year of its accounts and its initial budget.
- One car park: each day of the last two weeks on which it filled up.

An item keeps its guid when it is imported again, so a reader shows it once.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import groupby

from django.contrib.syndication.views import Feed
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.feedgenerator import Rss201rev2Feed

from andalucia.models import Accounts, AccountsYear, InitialBudget, InitialBudgetYear, Municipality
from gasto.models import BudgetYear
from gasto.templatetags.money import millions
from movilidad.models import CarPark, CarParkReading
from movilidad.sources import MADRID


@dataclass(frozen=True)
class Item:
    guid: str
    title: str
    description: str
    link: str
    published: datetime


def _thousands(number: int) -> str:
    return f"{number:,}".replace(",", ".")


class _Feed(Feed):  # type: ignore[type-arg]
    feed_type = Rss201rev2Feed
    language = "es"

    def item_title(self, item: Item) -> str:
        return item.title

    def item_description(self, item: Item) -> str:
        return item.description

    def item_link(self, item: Item) -> str:
        return item.link

    def item_guid(self, item: Item) -> str:
        return item.guid

    def item_guid_is_permalink(self, item: Item) -> bool:
        return False

    def item_pubdate(self, item: Item) -> datetime:
        return item.published


class NewsFeed(_Feed):
    title = "Málaga en datos: novedades"
    description = "Cada año nuevo de cuentas y presupuestos, cuando llega."

    def link(self) -> str:
        return reverse("downloads")

    def items(self) -> list[Item]:
        councils = reverse("councils")
        found = [
            Item(
                f"cuentas-{y.year}",
                f"Cuentas de los ayuntamientos de {y.year}",
                f"Lo que gastó de verdad cada ayuntamiento en {y.year}. "
                f"Han enviado sus cuentas {_thousands(y.councils)} ayuntamientos.",
                f"{councils}?anio={y.year}",
                y.imported_at,
            )
            for y in AccountsYear.objects.filter(councils__gt=0)
        ]
        found += [
            Item(
                f"presupuestos-iniciales-{y.year}",
                f"Presupuestos de los ayuntamientos para {y.year}",
                f"Lo que aprobó gastar cada ayuntamiento al empezar {y.year}. "
                f"De momento, {_thousands(y.councils)} ayuntamientos.",
                councils,
                y.imported_at,
            )
            for y in InitialBudgetYear.objects.filter(councils__gt=0)
        ]
        found += [
            Item(
                f"presupuesto-malaga-{y.year}",
                f"Presupuesto del Ayuntamiento de Málaga para {y.year}",
                f"El presupuesto aprobado de {y.year}, partida a partida.",
                f"{reverse('budget')}?anio={y.year}",
                y.imported_at,
            )
            for y in BudgetYear.objects.all()
        ]
        return sorted(found, key=lambda i: i.published, reverse=True)[:30]


class CouncilFeed(_Feed):
    description = "Cada año nuevo de cuentas y de presupuesto de este ayuntamiento."

    def get_object(self, request: HttpRequest, code: str) -> Municipality:
        return get_object_or_404(Municipality, code=code)

    def title(self, municipality: Municipality) -> str:
        return f"{municipality.name}: cuentas y presupuestos"

    def link(self, municipality: Municipality) -> str:
        return reverse("council", args=[municipality.code])

    def items(self, municipality: Municipality) -> list[Item]:
        page = reverse("council", args=[municipality.code])
        found = [
            Item(
                f"{municipality.code}-cuentas-{a.year_id}",
                f"{municipality.name}: cuentas de {a.year_id}",
                f"En {a.year_id} gastó {millions(a.spent)}, "
                f"{millions(a.spent / a.population)} por habitante.",
                f"{page}?anio={a.year_id}",
                a.year.imported_at,
            )
            for a in Accounts.objects.filter(municipality=municipality, population__gt=0)
            .select_related("year")
            .order_by("-year_id")
        ]
        found += [
            Item(
                f"{municipality.code}-presupuesto-{b.year_id}",
                f"{municipality.name}: presupuesto para {b.year_id}",
                f"Al empezar {b.year_id} aprobó gastar {millions(b.spending)}, "
                f"{millions(b.spending / b.population)} por habitante.",
                f"{page}#presupuesto",
                b.year.imported_at,
            )
            for b in InitialBudget.objects.filter(municipality=municipality, population__gt=0)
            .select_related("year")
            .order_by("-year_id")
        ]
        return sorted(found, key=lambda i: i.published, reverse=True)


# At or below this many free spaces a car park counts as full: some never reach zero.
FULL = 5
FULL_DAYS = 14


@dataclass(frozen=True)
class FullDay:
    day: date
    first: datetime
    last: datetime
    fewest: int


def full_days(car_park: CarPark, today: date | None = None) -> list[FullDay]:
    """The days, newest first, on which the car park was full at some point."""
    today = today or timezone.localdate()
    since = datetime.combine(today - timedelta(days=FULL_DAYS), datetime.min.time(), MADRID)
    readings = (
        CarParkReading.objects.filter(
            car_park=car_park, observed_at__gte=since, free_spaces__lte=FULL
        )
        .order_by("observed_at")
        .values_list("observed_at", "free_spaces")
    )
    days = []
    for day, rows in groupby(readings, key=lambda r: r[0].astimezone(MADRID).date()):
        found = list(rows)
        days.append(
            FullDay(
                day,
                found[0][0].astimezone(MADRID),
                found[-1][0].astimezone(MADRID),
                min(free for _, free in found),
            )
        )
    return days[::-1]


DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class CarParkFeed(_Feed):
    description = "Cada día en que el aparcamiento se llenó, en las dos últimas semanas."

    def get_object(self, request: HttpRequest, code: str) -> CarPark:
        return get_object_or_404(CarPark, code__iexact=code)

    def title(self, car_park: CarPark) -> str:
        return f"{car_park.label}: días que se llenó"

    def link(self, car_park: CarPark) -> str:
        return reverse("car_park", args=[car_park.code])

    def items(self, car_park: CarPark) -> list[Item]:
        page = reverse("car_park", args=[car_park.code])
        return [
            Item(
                f"{car_park.code}-lleno-{d.day.isoformat()}",
                f"{car_park.label} se llenó el {DAYS[d.day.weekday()]} {d.day.day}/{d.day.month}",
                (
                    f"Completo a las {d.first:%H:%M}."
                    if d.first == d.last
                    else f"Completo o casi entre las {d.first:%H:%M} y las {d.last:%H:%M}."
                )
                + f" Como mucho quedaron {d.fewest} plazas libres.",
                page,
                d.last,
            )
            for d in full_days(car_park)
        ]
