"""How fresh each source is: the last collections and imports, and what failed."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db.models import Count, Max, Min, Q
from django.utils import timezone

from andalucia.models import AccountsYear, InitialBudgetYear
from cerca.models import Place
from cruceros.models import CruiseCall, CruiseFetch
from gasto.models import BudgetYear
from movilidad.models import (
    BusLineHour,
    BusPosition,
    CarParkReading,
    CollectionRun,
    ForecastScore,
)
from transporte.models import FeedImport, Station

# A five-minute collection older than this is late.
LATE = timedelta(minutes=30)


@dataclass(frozen=True)
class Collection:
    source: str
    label: str
    last_run: CollectionRun | None
    last_stored: CollectionRun | None
    runs_today: int
    failed_today: int

    @property
    def late(self) -> bool:
        if self.last_stored is None:
            return True
        return timezone.now() - self.last_stored.started_at > LATE

    @property
    def failing(self) -> bool:
        return self.last_run is not None and self.last_run.status == CollectionRun.Status.FAILED


@dataclass(frozen=True)
class Stored:
    label: str
    rows: int
    since: datetime | None


@dataclass(frozen=True)
class Imported:
    label: str
    when: datetime | None
    detail: str


def collections() -> list[Collection]:
    day_ago = timezone.now() - timedelta(days=1)
    found = []
    for source, label in CollectionRun.Source.choices:
        runs = CollectionRun.objects.filter(source=source)
        today = runs.filter(started_at__gte=day_ago).aggregate(
            total=Count("id"), failed=Count("id", filter=Q(status=CollectionRun.Status.FAILED))
        )
        found.append(
            Collection(
                source=source,
                label={"car_parks": "Aparcamientos", "buses": "Autobuses de la EMT"}.get(
                    source, label
                ),
                last_run=runs.order_by("-started_at").first(),
                last_stored=runs.filter(status=CollectionRun.Status.STORED)
                .order_by("-started_at")
                .first(),
                runs_today=today["total"],
                failed_today=today["failed"],
            )
        )
    return found


def stored() -> list[Stored]:
    readings = CarParkReading.objects.aggregate(n=Count("id"), since=Min("observed_at"))
    hours = BusLineHour.objects.aggregate(n=Count("id"), since=Min("hour"))
    positions = BusPosition.objects.aggregate(n=Count("id"), since=Min("observed_at"))
    calls = CruiseCall.objects.aggregate(n=Count("id"), since=Min("first_seen"))
    return [
        Stored("Lecturas de aparcamientos", readings["n"], readings["since"]),
        Stored("Resúmenes por línea y hora (EMT)", hours["n"], hours["since"]),
        Stored("Posiciones de autobús (últimos 30 días)", positions["n"], positions["since"]),
        Stored("Escalas de cruceros", calls["n"], calls["since"]),
    ]


def imports() -> list[Imported]:
    places = Place.objects.aggregate(n=Count("id"), when=Max("updated_at"))
    budgets = BudgetYear.objects.aggregate(n=Count("year"), when=Max("imported_at"))
    accounts = AccountsYear.objects.aggregate(n=Count("year"), when=Max("imported_at"))
    initial = InitialBudgetYear.objects.aggregate(n=Count("year"), when=Max("imported_at"))
    feed = FeedImport.objects.order_by("-imported_at").first()
    stations = Station.objects.count()
    scores = ForecastScore.objects.aggregate(n=Count("car_park"), when=Max("checked_at"))
    cruises = (
        CruiseFetch.objects.filter(status=CruiseFetch.Status.STORED).order_by("-fetched_at").first()
    )
    return [
        Imported("Cerca de ti", places["when"], f"{places['n']} puntos"),
        Imported("Presupuestos de Málaga", budgets["when"], f"{budgets['n']} años"),
        Imported("Cuentas de los ayuntamientos", accounts["when"], f"{accounts['n']} años"),
        Imported(
            "Presupuestos iniciales de los ayuntamientos",
            initial["when"],
            f"{initial['n']} años",
        ),
        Imported(
            "Bus metropolitano",
            feed.imported_at if feed else None,
            f"{feed.routes} líneas, {feed.stops} paradas" if feed else "",
        ),
        Imported(
            "Estaciones de Cercanías",
            # Loaded in the same weekly run as the metropolitan buses.
            feed.imported_at if feed and stations else None,
            f"{stations} estaciones",
        ),
        Imported(
            "Acierto de la previsión de plazas", scores["when"], f"{scores['n']} aparcamientos"
        ),
        Imported(
            "Previsión de cruceros del Puerto",
            cruises.fetched_at if cruises else None,
            f"{cruises.calls} escalas en {cruises.month:%m/%Y}" if cruises else "",
        ),
    ]
