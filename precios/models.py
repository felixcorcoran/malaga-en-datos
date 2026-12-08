from django.db import models


class PriceIndex(models.Model):
    """Spain's consumer price index (IPC, INE), yearly average of the months published."""

    year = models.PositiveSmallIntegerField(primary_key=True)
    value = models.DecimalField(max_digits=8, decimal_places=3)
    months = models.PositiveSmallIntegerField(help_text="Months averaged; 12 when complete.")
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["year"]

    def __str__(self) -> str:
        return f"{self.year}: {self.value}"
