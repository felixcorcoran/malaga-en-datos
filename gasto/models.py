from django.db import models


class BudgetYear(models.Model):
    """One year's approved budget file, as last imported."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    source_url = models.URLField(max_length=400)
    rows = models.PositiveIntegerField()
    main_entity = models.CharField(
        max_length=10,
        blank=True,
        help_text="The code of the Ayuntamiento itself in this file; empty if missing.",
    )
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year"]

    def __str__(self) -> str:
        return str(self.year)

    @property
    def complete(self) -> bool:
        return bool(self.main_entity)


class BudgetLine(models.Model):
    """One line of an approved budget: an amount for an entity, programme and economic code."""

    class Kind(models.TextChoices):
        SPENDING = "G", "Gastos"
        INCOME = "I", "Ingresos"

    year = models.ForeignKey(BudgetYear, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=1, choices=Kind)
    entity = models.CharField(max_length=10)
    organic = models.CharField(max_length=10, blank=True)
    programme = models.CharField(max_length=10, blank=True, help_text="Empty for income.")
    economic = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        indexes = [models.Index(fields=["year", "kind", "entity"])]

    def __str__(self) -> str:
        return f"{self.year_id} {self.kind} {self.entity} {self.programme} {self.economic}"
