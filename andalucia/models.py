from decimal import Decimal

from django.db import models


class Region(models.Model):
    """An autonomous community (or city), with CONPREL's code: "01" is Andalucía."""

    code = models.CharField(max_length=2, primary_key=True)
    name = models.CharField(max_length=40)
    slug = models.SlugField(max_length=40, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Province(models.Model):
    code = models.CharField(max_length=2, primary_key=True)
    name = models.CharField(max_length=40)
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="provinces")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Municipality(models.Model):
    code = models.CharField(max_length=5, primary_key=True, help_text="INE code.")
    name = models.CharField(max_length=80)
    sort_name = models.CharField(max_length=80, help_text="Without accents or leading article.")
    province = models.ForeignKey(Province, on_delete=models.PROTECT, related_name="municipalities")

    class Meta:
        ordering = ["sort_name"]
        verbose_name_plural = "municipalities"

    def __str__(self) -> str:
        return self.name


class AccountsYear(models.Model):
    """One year's CONPREL file, as last imported. Recent years fill in as more
    councils report, so they are imported again."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    source_url = models.URLField(max_length=400)
    councils = models.PositiveIntegerField()
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year"]

    def __str__(self) -> str:
        return str(self.year)


class Accounts(models.Model):
    """A council's settled budget for one year, consolidated with its
    autonomous bodies. Totals are kept here so lists can sort on them."""

    year = models.ForeignKey(AccountsYear, on_delete=models.CASCADE, related_name="accounts")
    municipality = models.ForeignKey(
        Municipality, on_delete=models.CASCADE, related_name="accounts"
    )
    population = models.PositiveIntegerField()
    planned_spending = models.DecimalField(max_digits=15, decimal_places=2)
    spent = models.DecimalField(max_digits=15, decimal_places=2)
    planned_income = models.DecimalField(max_digits=15, decimal_places=2)
    income = models.DecimalField(max_digits=15, decimal_places=2)
    treasury_surplus = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        null=True,
        help_text="Remanente de tesorería para gastos generales at year end, council only.",
    )
    cash = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, help_text="Cash at year end, council only."
    )
    # Committed or earned, from the chapters: kept here because the breakdown
    # (Amount) is only stored for some regions, and every council has these.
    current_income = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, help_text="Income chapters 1 to 5."
    )
    current_spending = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, help_text="Spending chapters 1 to 4."
    )
    interest = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, help_text="Spending chapter 3."
    )
    repaid = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, help_text="Loans paid back: spending chapter 9."
    )
    borrowed = models.DecimalField(
        max_digits=15, decimal_places=2, default=0, help_text="New loans: income chapter 9."
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["year", "municipality"], name="one_accounts_per_year")
        ]
        verbose_name_plural = "accounts"

    def __str__(self) -> str:
        return f"{self.municipality_id} {self.year_id}"

    @property
    def spent_per_person(self) -> Decimal | None:
        return self.spent / self.population if self.population else None

    @property
    def execution(self) -> float | None:
        """Share of the final budget actually committed, 0 to 100 (or more)."""
        if not self.planned_spending:
            return None
        return float(self.spent / self.planned_spending * 100)


class Amount(models.Model):
    class Kind(models.TextChoices):
        SPENDING = "G", "Gastos"
        INCOME = "I", "Ingresos"

    class Group(models.TextChoices):
        CHAPTER = "C", "Capítulo"
        POLICY = "P", "Política de gasto"

    accounts = models.ForeignKey(Accounts, on_delete=models.CASCADE, related_name="amounts")
    kind = models.CharField(max_length=1, choices=Kind)
    group = models.CharField(max_length=1, choices=Group)
    code = models.CharField(max_length=2)
    planned = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, help_text="Not published by policy."
    )
    executed = models.DecimalField(max_digits=15, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["accounts", "kind", "group", "code"], name="one_amount_per_code"
            )
        ]

    def __str__(self) -> str:
        return f"{self.accounts} {self.kind}{self.group}{self.code}"


class InitialBudgetYear(models.Model):
    """One year of initial budgets imported from CONPREL."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    source_url = models.URLField(max_length=400)
    councils = models.PositiveIntegerField()
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year"]

    def __str__(self) -> str:
        return str(self.year)


class InitialBudget(models.Model):
    """What a council approved at the start of the year, before any change."""

    year = models.ForeignKey(InitialBudgetYear, on_delete=models.CASCADE, related_name="budgets")
    municipality = models.ForeignKey(
        Municipality, on_delete=models.CASCADE, related_name="initial_budgets"
    )
    population = models.PositiveIntegerField()
    spending = models.DecimalField(max_digits=15, decimal_places=2)
    income = models.DecimalField(max_digits=15, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["year", "municipality"], name="one_initial_budget_per_year"
            )
        ]

    def __str__(self) -> str:
        return f"{self.municipality} {self.year_id}"

    @property
    def spending_per_person(self) -> Decimal | None:
        return self.spending / self.population if self.population else None


class InitialAmount(models.Model):
    budget = models.ForeignKey(InitialBudget, on_delete=models.CASCADE, related_name="amounts")
    kind = models.CharField(max_length=1, choices=Amount.Kind)
    group = models.CharField(max_length=1, choices=Amount.Group)
    code = models.CharField(max_length=2)
    amount = models.DecimalField(max_digits=15, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["budget", "kind", "group", "code"], name="one_initial_amount_per_code"
            )
        ]

    def __str__(self) -> str:
        return f"{self.budget} {self.kind}{self.group}{self.code}"
