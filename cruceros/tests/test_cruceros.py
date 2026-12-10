"""Reading the port's cruise forecast, keeping calls, and the calendar page."""

import json
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse
from django.utils import timezone

from cruceros import collect, port, queries
from cruceros.models import CruiseCall, CruiseFetch, ship_name

DATA = Path(__file__).parent / "data"
DECEMBER = date(2026, 12, 1)
MADRID = port.MADRID


def sample() -> str:
    return (DATA / "prevision-12-2026.json").read_text()


def rows(*calls: list[str]) -> str:
    header = ["BUQUE</br>BANDERA</br>NAVIERA", "GT</br>ESLORA", "PASAJEROS", "", "", "", ""]
    return json.dumps([header, *calls])


def row(ship: str, when: str, passengers: str = "1000") -> list[str]:
    return [f"{ship}<br>MALTA<br>LINE", "1000</br>200", passengers, "AGENT", when, "A<br>B", ""]


def server(answers: dict[str, str], asked: list[str] | None = None) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        month = dict(x.split("=") for x in request.content.decode().split("&"))["date"]
        month = month.replace("%2F", "/")
        if asked is not None:
            asked.append(month)
        if month not in answers:
            return httpx.Response(200, text="[]")
        if answers[month] == "broken":
            return httpx.Response(503)
        return httpx.Response(200, text=answers[month])

    return httpx.Client(transport=httpx.MockTransport(handle))


# Parsing


def test_parses_the_recorded_month() -> None:
    parsed = port.parse(sample(), DECEMBER)
    assert parsed.skipped == 0
    assert len(parsed.calls) == 26
    aida = next(c for c in parsed.calls if c.ship == "AIDACOSMA")
    assert aida.passengers == 6880
    assert aida.cruise_line == "AIDA CRUISES"
    assert aida.gross_tonnage == 183774
    assert aida.length_m == 337
    assert aida.arrival == datetime(2026, 12, 5, 10, 0, tzinfo=MADRID)
    assert aida.departure == datetime(2026, 12, 5, 20, 0, tzinfo=MADRID)
    assert (aida.origin, aida.destination) == ("CARTAGENA", "PALMA DE MALLORCA")


def test_a_call_that_started_the_month_before_keeps_its_year() -> None:
    wind = next(c for c in port.parse(sample(), DECEMBER).calls if c.ship == "WIND SPIRIT")
    assert wind.arrival.date() == date(2026, 11, 7)
    assert wind.departure.date() == date(2026, 12, 9)
    assert wind.origin == wind.destination == ""


def test_dates_without_year_cross_new_year() -> None:
    text = rows(
        row("LATE", "30/12 08:00<br>02/01 18:00"), row("EARLY", "02/01 08:00<br>02/01 18:00")
    )
    calls = {c.ship: c for c in port.parse(text, date(2027, 1, 1)).calls}
    assert calls["LATE"].arrival.date() == date(2026, 12, 30)
    assert calls["LATE"].departure.date() == date(2027, 1, 2)
    assert calls["EARLY"].arrival.date() == date(2027, 1, 2)


def test_bad_rows_are_skipped_not_fatal() -> None:
    text = rows(
        row("GOOD", "05/12 08:00<br>05/12 18:00"),
        row("NO TIME", "<br>"),
        row("NO PEOPLE", "05/12 08:00<br>05/12 18:00", passengers=""),
        row("BACKWARDS", "18/12 07:45<br>15/12 17:05"),
        ["too short"],
    )
    parsed = port.parse(text, DECEMBER)
    assert [(c.ship, c.passengers) for c in parsed.calls] == [("GOOD", 1000), ("NO PEOPLE", None)]
    assert parsed.skipped == 3


def test_an_empty_month_has_no_calls() -> None:
    assert port.parse("[]", DECEMBER).calls == []


def test_not_json_is_an_error() -> None:
    with pytest.raises(port.PortError):
        port.parse("<html>", DECEMBER)


# Collecting


def test_months_ahead_and_between() -> None:
    assert collect.months_ahead(date(2026, 12, 10)) == [date(2026, 12, 1), date(2027, 1, 1)]
    assert collect.months_between(date(2026, 11, 20), date(2027, 1, 1)) == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


@pytest.mark.django_db
def test_collect_stores_calls_and_records_each_month() -> None:
    records = collect.collect(server({"12/2026": sample()}), today=date(2026, 12, 10))
    assert [(r.month, r.status, r.calls) for r in records] == [
        (date(2026, 12, 1), CruiseFetch.Status.STORED, 26),
        (date(2027, 1, 1), CruiseFetch.Status.STORED, 0),
    ]
    assert CruiseCall.objects.count() == 26
    # Reading again updates the same calls.
    collect.collect(server({"12/2026": sample()}), today=date(2026, 12, 10))
    assert CruiseCall.objects.count() == 26


@pytest.mark.django_db
def test_since_reads_every_month_up_to_next() -> None:
    asked: list[str] = []
    collect.collect(server({}, asked), today=date(2026, 12, 10), since=date(2026, 10, 1))
    assert asked == ["10/2026", "11/2026", "12/2026", "01/2027"]


@pytest.mark.django_db
def test_moved_times_update_the_call() -> None:
    month = date(2099, 5, 1)
    first = rows(row("SHIP", "05/05 08:00<br>05/05 18:00"))
    moved = rows(row("SHIP", "05/05 10:00<br>05/05 21:00"))
    collect.collect_month(server({"05/2099": first}), month)
    collect.collect_month(server({"05/2099": moved}), month)
    call = CruiseCall.objects.get()
    assert timezone.localtime(call.arrival).hour == 10
    assert timezone.localtime(call.departure).hour == 21


@pytest.mark.django_db
def test_a_future_call_that_disappears_is_withdrawn_and_can_come_back() -> None:
    month = date(2099, 5, 1)
    both = rows(
        row("STAYS", "05/05 08:00<br>05/05 18:00"), row("GOES", "06/05 08:00<br>06/05 18:00")
    )
    one = rows(row("STAYS", "05/05 08:00<br>05/05 18:00"))
    collect.collect_month(server({"05/2099": both}), month)
    record = collect.collect_month(server({"05/2099": one}), month)
    assert record.withdrawn == 1
    assert CruiseCall.objects.get(ship="GOES").withdrawn_at is not None
    assert CruiseCall.objects.get(ship="STAYS").withdrawn_at is None
    collect.collect_month(server({"05/2099": both}), month)
    assert CruiseCall.objects.get(ship="GOES").withdrawn_at is None


@pytest.mark.django_db
def test_an_empty_answer_withdraws_nothing() -> None:
    month = date(2099, 5, 1)
    collect.collect_month(
        server({"05/2099": rows(row("SHIP", "05/05 08:00<br>05/05 18:00"))}), month
    )
    record = collect.collect_month(server({}), month)
    assert record.withdrawn == 0
    assert CruiseCall.objects.get().withdrawn_at is None


@pytest.mark.django_db
def test_a_broken_answer_is_recorded_as_failed() -> None:
    record = collect.collect_month(server({"12/2026": "broken"}), DECEMBER)
    assert record.status == CruiseFetch.Status.FAILED
    assert "503" in record.error


# The command


@pytest.fixture
def fake_port(monkeypatch: pytest.MonkeyPatch) -> Callable[[dict[str, str]], list[str]]:
    def install(answers: dict[str, str]) -> list[str]:
        asked: list[str] = []
        monkeypatch.setattr(port, "client", lambda: server(answers, asked))
        return asked

    return install


@pytest.mark.django_db
def test_history_fills_a_few_months_per_run(
    fake_port: Callable[[dict[str, str]], list[str]],
) -> None:
    asked = fake_port({})
    today = timezone.localdate()
    now, following = f"{today:%m/%Y}", f"{collect.next_month(today):%m/%Y}"
    call_command("collect_cruises", "--every", "6")
    assert asked == [
        now,
        following,
        "01/2023",
        "02/2023",
        "03/2023",
        "04/2023",
        "05/2023",
        "06/2023",
    ]
    asked.clear()
    call_command("collect_cruises", "--every", "6")
    assert asked == ["07/2023", "08/2023", "09/2023", "10/2023", "11/2023", "12/2023"]
    past = len(collect.months_between(collect.HISTORY_START, today)) - 1
    runs = 0
    while True:
        asked.clear()
        call_command("collect_cruises", "--every", "6")
        if not asked:
            break
        runs += 1
    assert runs == -(-(past - 12) // 6)
    assert CruiseFetch.objects.filter(status=CruiseFetch.Status.STORED).count() == past + 2


@pytest.mark.django_db
def test_every_skips_this_month_when_read_recently(
    fake_port: Callable[[dict[str, str]], list[str]],
) -> None:
    asked = fake_port({})
    call_command("collect_cruises", "--every", "6", "--history", "0")
    assert len(asked) == 2
    call_command("collect_cruises", "--every", "6", "--history", "0")
    assert len(asked) == 2
    CruiseFetch.objects.update(fetched_at=timezone.now() - timedelta(hours=7))
    call_command("collect_cruises", "--every", "6", "--history", "0")
    assert len(asked) == 4


@pytest.mark.django_db
def test_a_failed_past_month_waits_before_trying_again() -> None:
    today = date(2026, 12, 10)
    collect.collect(server({"01/2023": "broken"}), today=today, history=1)
    assert collect.missing_history(today, 1) == [date(2023, 2, 1)]
    CruiseFetch.objects.update(fetched_at=timezone.now() - timedelta(hours=7))
    assert collect.missing_history(today, 1) == [date(2023, 1, 1)]


@pytest.mark.django_db
def test_command_fails_when_the_port_does(fake_port: Callable[[dict[str, str]], list[str]]) -> None:
    today = timezone.localdate()
    fake_port({f"{today:%m/%Y}": "broken"})
    with pytest.raises(CommandError):
        call_command("collect_cruises", "--history", "0")


def test_since_must_be_a_month() -> None:
    with pytest.raises(CommandError):
        call_command("collect_cruises", "--since", "2023")


# The page


def _call(
    ship: str, arrival: datetime, departure: datetime, passengers: int | None = 1000
) -> CruiseCall:
    return CruiseCall.objects.create(
        ship=ship,
        arrival_day=arrival.date(),
        arrival=arrival,
        departure=departure,
        passengers=passengers,
        last_seen=timezone.now(),
    )


@pytest.mark.django_db
def test_days_count_every_ship_in_port() -> None:
    today = date(2026, 12, 10)

    def at(day: int, hour: int) -> datetime:
        return datetime(2026, 12, day, hour, tzinfo=MADRID)

    _call("ONE DAY", at(12, 8), at(12, 18), 3000)
    _call("OVERNIGHT", at(12, 20), at(13, 18), 700)
    _call("UNKNOWN", at(13, 8), at(13, 18), None)
    _call("PAST", at(8, 8), at(8, 18))
    gone = _call("WITHDRAWN", at(12, 8), at(12, 18))
    gone.withdrawn_at = timezone.now()
    gone.save()
    days = queries.upcoming(today)
    assert [(d.day.day, d.passengers, d.arriving, d.unknown) for d in days] == [
        (12, 3700, 3700, 0),
        (13, 700, 0, 1),
    ]


@pytest.mark.django_db
def test_calendar_page(client: object) -> None:
    now = timezone.localtime()
    _call("MSC TEST", now + timedelta(days=1), now + timedelta(days=1, hours=8), 4321)
    response = client.get(reverse("cruises"))  # type: ignore[attr-defined]
    assert response.status_code == 200
    page = response.content.decode()
    assert "MSC Test" in page
    assert "4.321" in page
    assert "capacidad del barco" in page


@pytest.mark.django_db
def test_calendar_page_without_data(client: object) -> None:
    response = client.get(reverse("cruises"))  # type: ignore[attr-defined]
    assert response.status_code == 200
    assert "No hay escalas publicadas" in response.content.decode()


def test_ship_names_read_well() -> None:
    assert ship_name("MSC MAGNIFICA") == "MSC Magnifica"
    assert ship_name("EXPLORA II") == "Explora II"
    assert ship_name("MEIN SCHIFF 7") == "Mein Schiff 7"
