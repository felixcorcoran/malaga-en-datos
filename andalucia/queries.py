"""What the council pages show: settled budgets compared per person with
councils of a similar size in the same autonomous community."""

import statistics
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, ExpressionWrapper, F, QuerySet

from gasto.classification import INCOME_CHAPTERS, POLICIES, SPENDING_CHAPTERS

from .importer import sort_name
from .models import (
    Accounts,
    AccountsYear,
    Amount,
    InitialAmount,
    InitialBudget,
    Municipality,
    Province,
    Region,
)


@dataclass(frozen=True)
class Band:
    slug: str
    name: str
    low: int
    high: int | None  # exclusive; None: no upper limit

    def holds(self, population: int) -> bool:
        return population >= self.low and (self.high is None or population < self.high)


BANDS = [
    Band("menos-1000", "menos de 1.000 habitantes", 0, 1_000),
    Band("1000-5000", "de 1.000 a 5.000 habitantes", 1_000, 5_000),
    Band("5000-20000", "de 5.000 a 20.000 habitantes", 5_000, 20_000),
    Band("20000-50000", "de 20.000 a 50.000 habitantes", 20_000, 50_000),
    Band("50000-100000", "de 50.000 a 100.000 habitantes", 50_000, 100_000),
    Band("mas-100000", "más de 100.000 habitantes", 100_000, None),
]

ORDERS = {
    "nombre": ("municipality__sort_name",),
    "habitantes": ("-population",),
    "gasto": ("-per_person",),
    "ejecucion": ("-execution_rate",),
}


def band_for(population: int) -> Band:
    return next(b for b in BANDS if b.holds(population))


def band_by_slug(slug: str) -> Band | None:
    return next((b for b in BANDS if b.slug == slug), None)


def years() -> list[AccountsYear]:
    return list(AccountsYear.objects.filter(councils__gt=0).order_by("-year"))


def _in_band[Q: QuerySet[Any]](accounts: Q, band: Band) -> Q:
    accounts = accounts.filter(population__gte=band.low)
    return accounts.filter(population__lt=band.high) if band.high else accounts


def _peers(year_id: int, region_id: str, band: Band) -> QuerySet[Accounts]:
    """Councils of the same size and autonomous community that reported that year."""
    return _in_band(
        Accounts.objects.filter(
            year=year_id, population__gt=0, municipality__province__region_id=region_id
        ),
        band,
    )


def listing(
    year: AccountsYear,
    region: Region | None = None,
    province: str = "",
    band: Band | None = None,
    query: str = "",
    order: str = "nombre",
) -> QuerySet[Accounts]:
    money = DecimalField(max_digits=15, decimal_places=2)
    rows = (
        Accounts.objects.filter(year=year, population__gt=0)
        .select_related("municipality__province")
        .annotate(
            per_person=ExpressionWrapper(F("spent") / F("population"), output_field=money),
            execution_rate=ExpressionWrapper(
                F("spent") * 100 / F("planned_spending"), output_field=money
            ),
        )
    )
    if region:
        rows = rows.filter(municipality__province__region=region)
    if province:
        rows = rows.filter(municipality__province_id=province)
    if band:
        rows = _in_band(rows, band)
    if query:
        rows = rows.filter(municipality__sort_name__icontains=sort_name(query))
    nulls_last = order == "ejecucion"
    ordering = ORDERS.get(order, ORDERS["nombre"])
    if nulls_last:
        return rows.exclude(planned_spending=0).order_by(*ordering)
    return rows.order_by(*ordering)


def median(values: list[Decimal]) -> Decimal | None:
    return statistics.median(values) if values else None


@dataclass(frozen=True)
class Line:
    code: str
    name: str
    amount: Decimal
    per_person: Decimal
    typical: Decimal | None  # median per person among councils of the same size
    planned: Decimal | None = None

    @property
    def execution(self) -> float | None:
        if not self.planned:
            return None
        return float(self.amount / self.planned * 100)


@dataclass(frozen=True)
class Detail:
    accounts: Accounts
    region: Region
    band: Band
    peers: int
    typical_per_person: Decimal | None
    typical_execution: float | None
    policies: list[Line]
    chapters: list[Line]
    income: list[Line]
    history: list[Accounts]
    largest: Decimal  # the widest bar, per person

    @property
    def per_person(self) -> Decimal:
        return self.accounts.spent / self.accounts.population


def _peer_medians(peers: QuerySet[Accounts], kind: str, group: str) -> dict[str, Decimal]:
    """Median per person for each code; a council with nothing in a code counts as zero."""
    count = peers.count()
    values: dict[str, list[Decimal]] = defaultdict(list)
    for code, executed, population in Amount.objects.filter(
        accounts__in=peers, kind=kind, group=group
    ).values_list("code", "executed", "accounts__population"):
        values[code].append(executed / population)
    result = {}
    for code, found in values.items():
        found.extend([Decimal(0)] * (count - len(found)))
        result[code] = statistics.median(found)
    return result


def _lines(
    accounts: Accounts,
    kind: str,
    group: str,
    names: dict[str, str],
    typical: dict[str, Decimal],
) -> list[Line]:
    found = accounts.amounts.filter(kind=kind, group=group)
    lines = [
        Line(
            code=a.code,
            name=names.get(a.code, a.code),
            amount=a.executed,
            per_person=a.executed / accounts.population,
            typical=typical.get(a.code),
            planned=a.planned,
        )
        for a in found
        if a.executed or a.planned
    ]
    return sorted(lines, key=lambda line: line.amount, reverse=True)


def detail(municipality: Municipality, year: AccountsYear) -> Detail | None:
    accounts = (
        Accounts.objects.filter(municipality=municipality, year=year, population__gt=0)
        .select_related("municipality__province__region", "year")
        .first()
    )
    if accounts is None:
        return None
    region = accounts.municipality.province.region
    band = band_for(accounts.population)
    peers = _peers(year.year, region.code, band)
    found = list(peers.values_list("spent", "planned_spending", "population"))
    per_person = [spent / population for spent, _, population in found]
    execution = [float(spent / planned * 100) for spent, planned, _ in found if planned]

    policies: list[Line] = []
    chapters: list[Line] = []
    income: list[Line] = []
    if accounts.amounts.exists():  # the breakdown is only kept for some regions
        out, into = Amount.Kind.SPENDING, Amount.Kind.INCOME
        policy, chapter = Amount.Group.POLICY, Amount.Group.CHAPTER
        policies = _lines(accounts, out, policy, POLICIES, _peer_medians(peers, out, policy))
        chapters = _lines(
            accounts, out, chapter, SPENDING_CHAPTERS, _peer_medians(peers, out, chapter)
        )
        income = _lines(
            accounts, into, chapter, INCOME_CHAPTERS, _peer_medians(peers, into, chapter)
        )
    widest = [
        max(line.per_person, line.typical or Decimal(0)) for line in (*policies, *chapters, *income)
    ]
    history = list(
        Accounts.objects.filter(municipality=municipality, population__gt=0)
        .select_related("year")
        .order_by("year__year")
    )
    return Detail(
        accounts=accounts,
        region=region,
        band=band,
        peers=len(found),
        typical_per_person=median(per_person),
        typical_execution=statistics.median(execution) if execution else None,
        policies=policies,
        chapters=chapters,
        income=income,
        history=history,
        largest=max(widest, default=Decimal(1)) or Decimal(1),
    )


@dataclass(frozen=True)
class AreaSummary:
    """A province or an autonomous community; ``key`` is what the listing filters on."""

    key: str
    name: str
    councils: int
    population: int
    spent: Decimal
    typical_per_person: Decimal | None

    @property
    def per_person(self) -> Decimal | None:
        return self.spent / self.population if self.population else None


def areas(year: AccountsYear, region: Region | None = None) -> list[AreaSummary]:
    """Each autonomous community, or each province of one."""
    rows = Accounts.objects.filter(year=year, population__gt=0)
    if region:
        rows = rows.filter(municipality__province__region=region)
        by = ("municipality__province_id", "municipality__province__name")
    else:
        by = ("municipality__province__region__slug", "municipality__province__region__name")
    grouped: dict[tuple[str, str], list[tuple[Decimal, int]]] = defaultdict(list)
    for key, name, spent, population in rows.values_list(*by, "spent", "population"):
        grouped[(key, name)].append((spent, population))
    return sorted(
        (
            AreaSummary(
                key=key,
                name=name,
                councils=len(rows),
                population=sum(p for _, p in rows),
                spent=sum((s for s, _ in rows), Decimal(0)),
                typical_per_person=median([s / p for s, p in rows]),
            )
            for (key, name), rows in grouped.items()
        ),
        key=lambda p: p.name,
    )


def provinces_of(region: Region | None) -> QuerySet[Province]:
    return region.provinces.all() if region else Province.objects.select_related("region")


MAX_COMPARED = 4


def find_municipality(text: str) -> Municipality | None:
    """By INE code or by name, with or without accents and article."""
    text = text.strip()
    if not text:
        return None
    if text.isdigit():
        return Municipality.objects.filter(code=text.zfill(5)).first()
    return Municipality.objects.filter(sort_name=sort_name(text)).first()


@dataclass(frozen=True)
class CompareRow:
    name: str
    values: list[Decimal | None]  # per person, one per council
    largest: Decimal


@dataclass(frozen=True)
class Comparison:
    year: AccountsYear
    accounts: list[Accounts]
    rows: list[CompareRow]


def compare(municipalities: list[Municipality], year: AccountsYear) -> Comparison:
    """Spending per person by policy, side by side; a council that did not
    report that year is left out."""
    found = {
        a.municipality_id: a
        for a in Accounts.objects.filter(
            year=year, municipality__in=municipalities, population__gt=0
        ).select_related("municipality__province")
    }
    accounts = [found[m.code] for m in municipalities if m.code in found]
    per_policy: dict[str, dict[int, Decimal]] = defaultdict(dict)
    for accounts_id, code, executed in Amount.objects.filter(
        accounts__in=accounts, group=Amount.Group.POLICY
    ).values_list("accounts_id", "code", "executed"):
        per_policy[code][accounts_id] = executed
    rows = []
    for code, by_council in per_policy.items():
        values = [by_council[a.pk] / a.population if a.pk in by_council else None for a in accounts]
        present = [v for v in values if v is not None]
        if not any(present):
            continue
        rows.append(CompareRow(POLICIES.get(code, code), values, max(present)))
    rows.sort(key=lambda r: max(v or Decimal(0) for v in r.values), reverse=True)
    return Comparison(year, accounts, rows)


def common_years(municipalities: list[Municipality]) -> list[AccountsYear]:
    """Years in which at least one of them reported, newest first."""
    return list(
        AccountsYear.objects.filter(
            accounts__municipality__in=municipalities, accounts__population__gt=0
        )
        .distinct()
        .order_by("-year")
    )


@dataclass(frozen=True)
class PlanLine:
    name: str
    amount: Decimal
    per_person: Decimal
    change: float | None  # against the previous year's initial budget, in %


@dataclass(frozen=True)
class Plan:
    """The newest initial budget of a council."""

    budget: InitialBudget
    previous: InitialBudget | None
    policies: list[PlanLine]
    chapters: list[PlanLine]

    @property
    def change(self) -> float | None:
        return _change(self.budget.spending, self.previous.spending if self.previous else None)

    @property
    def change_size(self) -> float | None:
        return abs(self.change) if self.change is not None else None

    @property
    def largest(self) -> Decimal:
        return max((line.per_person for line in self.policies), default=Decimal(1))


def _change(now: Decimal, before: Decimal | None) -> float | None:
    return float((now - before) / before * 100) if before else None


def _plan_lines(
    budget: InitialBudget, previous: InitialBudget | None, group: str, names: dict[str, str]
) -> list[PlanLine]:
    def amounts(b: InitialBudget | None) -> dict[str, Decimal]:
        if b is None:
            return {}
        rows = InitialAmount.objects.filter(budget=b, kind=Amount.Kind.SPENDING, group=group)
        return dict(rows.values_list("code", "amount"))

    now, before = amounts(budget), amounts(previous)
    lines = [
        PlanLine(
            names.get(code, code),
            amount,
            amount / budget.population,
            _change(amount, before.get(code)),
        )
        for code, amount in now.items()
        if amount > 0
    ]
    return sorted(lines, key=lambda line: line.amount, reverse=True)


def plan(municipality: Municipality) -> Plan | None:
    budgets = InitialBudget.objects.filter(municipality=municipality, population__gt=0)
    budget = budgets.order_by("-year_id").first()
    if budget is None:
        return None
    previous = budgets.filter(year=budget.year_id - 1).first()
    return Plan(
        budget,
        previous,
        _plan_lines(budget, previous, Amount.Group.POLICY, POLICIES),
        _plan_lines(budget, previous, Amount.Group.CHAPTER, SPENDING_CHAPTERS),
    )


@dataclass(frozen=True)
class PlannedAndSpent:
    year: int
    initial: Decimal  # approved at the start of the year
    final: Decimal  # after the changes during the year
    spent: Decimal

    @property
    def spent_of_initial(self) -> float:
        return float(self.spent / self.initial * 100) if self.initial else 0.0


def planned_and_spent(municipality: Municipality) -> list[PlannedAndSpent]:
    """Each year with both an initial budget and settled accounts, newest first."""
    initial = dict(
        InitialBudget.objects.filter(municipality=municipality).values_list("year", "spending")
    )
    # By the key itself: "-year" would follow AccountsYear's own ordering, reversed.
    accounts = Accounts.objects.filter(municipality=municipality, year__in=initial).order_by(
        "-year_id"
    )
    return [
        PlannedAndSpent(a.year_id, initial[a.year_id], a.planned_spending, a.spent)
        for a in accounts
    ]


@dataclass(frozen=True)
class Finances:
    """How the council's money stood, from its settled accounts. Per person
    figures come with the median of councils of the same size."""

    population: int
    current_income: Decimal
    current_spending: Decimal
    interest: Decimal
    repaid: Decimal  # loans paid back (spending chapter 9)
    borrowed: Decimal  # new loans (income chapter 9)
    surplus: Decimal | None  # remanente de tesorería para gastos generales
    cash: Decimal | None
    typical_net_savings: Decimal | None
    typical_surplus: Decimal | None

    @property
    def net_savings(self) -> Decimal:
        """What ordinary income left after ordinary spending and paying back loans."""
        return self.current_income - self.current_spending - self.repaid

    @property
    def net_savings_per_person(self) -> Decimal:
        return self.net_savings / self.population

    @property
    def surplus_per_person(self) -> Decimal | None:
        return self.surplus / self.population if self.surplus is not None else None

    @property
    def net_borrowing(self) -> Decimal:
        return self.borrowed - self.repaid


def finances(accounts: Accounts) -> Finances:
    region = Province.objects.values_list("region", flat=True).get(
        municipalities=accounts.municipality_id
    )
    peers = _peers(accounts.year_id, region, band_for(accounts.population)).values_list(
        "population", "current_income", "current_spending", "repaid", "treasury_surplus"
    )
    return Finances(
        population=accounts.population,
        current_income=accounts.current_income,
        current_spending=accounts.current_spending,
        interest=accounts.interest,
        repaid=accounts.repaid,
        borrowed=accounts.borrowed,
        surplus=accounts.treasury_surplus,
        cash=accounts.cash,
        typical_net_savings=median(
            [(income - spending - repaid) / people for people, income, spending, repaid, _ in peers]
        ),
        typical_surplus=median(
            [surplus / people for people, *_, surplus in peers if surplus is not None]
        ),
    )
