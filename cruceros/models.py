"""Cruise calls at the Port of Málaga, kept from the port's monthly forecast.

The port answers one month at a time: past months back to 2023 at least, and
ahead only the current month and sometimes the next. A call is one ship arriving on one day;
when the port moves its times, the same row is updated. A call that leaves the
forecast before it happens is kept and marked as withdrawn.
"""

import re

from django.db import models

# Kept in capitals when the port's all-caps names are shown in title case.
_UPPER = re.compile(r"^(?:[IVX]+|MSC|NCL|TUI|HAL|AIDA)$")


def ship_name(raw: str) -> str:
    """'MSC MAGNIFICA' -> 'MSC Magnifica', 'EXPLORA II' -> 'Explora II'."""
    return " ".join(w if _UPPER.match(w) else w.capitalize() for w in raw.split())


class CruiseCall(models.Model):
    ship = models.CharField(max_length=80)
    arrival_day = models.DateField(help_text="Local day of arrival; with the ship, the call's key.")
    flag = models.CharField(max_length=60, blank=True)
    cruise_line = models.CharField(max_length=120, blank=True)
    gross_tonnage = models.PositiveIntegerField(null=True, blank=True)
    length_m = models.FloatField(null=True, blank=True)
    passengers = models.PositiveIntegerField(
        null=True, blank=True, help_text="Ship capacity, not people ashore. Sometimes missing."
    )
    agent = models.CharField(max_length=120, blank=True)
    arrival = models.DateTimeField()
    departure = models.DateTimeField()
    origin = models.CharField(max_length=80, blank=True)
    destination = models.CharField(max_length=80, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()
    withdrawn_at = models.DateTimeField(
        null=True, blank=True, help_text="When it left the forecast before happening."
    )

    class Meta:
        ordering = ["arrival", "ship"]
        constraints = [
            models.UniqueConstraint(fields=["ship", "arrival_day"], name="one_call_per_ship_day"),
        ]
        indexes = [models.Index(fields=["arrival"]), models.Index(fields=["departure"])]

    def __str__(self) -> str:
        return f"{self.ship} {self.arrival:%Y-%m-%d %H:%M}"

    @property
    def name(self) -> str:
        return ship_name(self.ship)


class CruiseFetch(models.Model):
    """One read of one month of the forecast: what came back, or why it failed."""

    class Status(models.TextChoices):
        STORED = "stored"
        FAILED = "failed"

    month = models.DateField(help_text="First day of the month asked for.")
    fetched_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    calls = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    withdrawn = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-fetched_at"]
        indexes = [models.Index(fields=["fetched_at"])]

    def __str__(self) -> str:
        return f"{self.month:%Y-%m} {self.status} {self.fetched_at:%Y-%m-%d %H:%M}"
