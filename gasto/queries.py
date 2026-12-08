"""What the budget pages show: the Ayuntamiento's own budget (not its bodies and
companies), by spending policy and by chapter, compared with the year before."""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Substr

from .classification import (
    INCOME_CHAPTERS,
    POLICIES,
    POLICY_HINTS,
    SPENDING_CHAPTERS,
)
from .models import BudgetLine, BudgetYear

Kind = BudgetLine.Kind


@dataclass(frozen=True)
class Share:
    code: str
    name: str
    hint: str
    amount: Decimal
    share: float  # 0 to 100
    previous: Decimal | None

    @property
    def change(self) -> float | None:
        if not self.previous:
            return None
        return float((self.amount - self.previous) / self.previous * 100)


@dataclass(frozen=True)
class YearBudget:
    year: BudgetYear
    previous: BudgetYear | None
    spending: Decimal
    previous_spending: Decimal | None
    income: Decimal
    policies: list[Share]
    chapters: list[Share]
    income_chapters: list[Share]

    @property
    def change(self) -> float | None:
        if not self.previous_spending:
            return None
        return float((self.spending - self.previous_spending) / self.previous_spending * 100)


@dataclass(frozen=True)
class YearTotal:
    year: int
    spending: Decimal | None  # None: the file lacks the Ayuntamiento itself
    share: float


def _grouped(budget: BudgetYear, kind: str, field: str, length: int) -> dict[str, Decimal]:
    rows = (
        BudgetLine.objects.filter(year=budget, kind=kind, entity=budget.main_entity)
        .annotate(code=Substr(field, 1, length))
        .values("code")
        .annotate(total=Sum("amount"))
    )
    return {r["code"]: r["total"] for r in rows}


def _shares(
    now: dict[str, Decimal],
    before: dict[str, Decimal] | None,
    names: dict[str, str],
    hints: dict[str, str] | None = None,
) -> list[Share]:
    total = sum(now.values(), Decimal(0)) or Decimal(1)
    shares = [
        Share(
            code=code,
            name=names.get(code, f"Código {code}"),
            hint=(hints or {}).get(code, ""),
            amount=amount,
            share=float(amount / total * 100),
            previous=None if before is None else before.get(code),
        )
        for code, amount in now.items()
        if amount
    ]
    return sorted(shares, key=lambda s: s.amount, reverse=True)


def complete_years() -> list[BudgetYear]:
    return list(BudgetYear.objects.exclude(main_entity="").order_by("-year"))


def year_budget(budget: BudgetYear) -> YearBudget:
    previous = BudgetYear.objects.exclude(main_entity="").filter(year=budget.year - 1).first()

    def both(
        kind: str, field: str, length: int
    ) -> tuple[dict[str, Decimal], dict[str, Decimal] | None]:
        now = _grouped(budget, kind, field, length)
        return now, _grouped(previous, kind, field, length) if previous else None

    policies, policies_before = both(Kind.SPENDING, "programme", 2)
    chapters, chapters_before = both(Kind.SPENDING, "economic", 1)
    income, income_before = both(Kind.INCOME, "economic", 1)
    return YearBudget(
        year=budget,
        previous=previous,
        spending=sum(chapters.values(), Decimal(0)),
        previous_spending=sum(chapters_before.values(), Decimal(0)) if chapters_before else None,
        income=sum(income.values(), Decimal(0)),
        policies=_shares(policies, policies_before, POLICIES, POLICY_HINTS),
        chapters=_shares(chapters, chapters_before, SPENDING_CHAPTERS),
        income_chapters=_shares(income, income_before, INCOME_CHAPTERS),
    )


def totals_by_year() -> list[YearTotal]:
    totals: list[tuple[int, Decimal | None]] = []
    for budget in BudgetYear.objects.order_by("year"):
        if not budget.complete:
            totals.append((budget.year, None))
            continue
        total = BudgetLine.objects.filter(
            year=budget, kind=Kind.SPENDING, entity=budget.main_entity
        ).aggregate(total=Sum("amount"))["total"]
        totals.append((budget.year, total))
    top = max((t for _, t in totals if t), default=Decimal(1))
    return [YearTotal(y, t, float(t / top * 100) if t else 0.0) for y, t in totals]


def in_euros_of(
    totals: list[YearTotal], real: Callable[[Decimal | None, int], Decimal | None]
) -> list[YearTotal]:
    """The same totals after inflation, with the bars scaled again."""
    amounts = [(t.year, real(t.spending, t.year)) for t in totals]
    top = max((a for _, a in amounts if a), default=Decimal(1))
    return [YearTotal(y, a, float(a / top * 100) if a else 0.0) for y, a in amounts]
