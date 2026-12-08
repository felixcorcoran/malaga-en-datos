"""What is collected from Málaga's open data, every few minutes.

The city publishes only the current state, so the history here is the app's
own. A reading is unique per source timestamp, so collecting twice in the same
window stores nothing new.
"""

from django.db import models


class CarPark(models.Model):
    """A municipal public car park. The city's catalogue does not list every one."""

    code = models.CharField(primary_key=True, max_length=8)
    name = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=200, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    in_catalogue = models.BooleanField(
        default=False, help_text="Listed in the city's catalogue of car parks."
    )

    class Meta:
        ordering = ["name", "code"]

    def __str__(self) -> str:
        return self.name or self.code

    @property
    def label(self) -> str:
        return self.name or f"Aparcamiento {self.code}"


class CarParkReading(models.Model):
    car_park = models.ForeignKey(CarPark, on_delete=models.CASCADE, related_name="readings")
    observed_at = models.DateTimeField(help_text="When the city published it, not when we read it.")
    free_spaces = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["car_park", "observed_at"], name="one_reading_per_time"
            ),
        ]
        indexes = [models.Index(fields=["observed_at"])]

    def __str__(self) -> str:
        return f"{self.car_park_id} {self.observed_at:%Y-%m-%d %H:%M} {self.free_spaces}"


class BusPosition(models.Model):
    """Where an EMT bus was. Many rows: kept for BUS_POSITIONS_KEEP_DAYS, then pruned."""

    bus = models.CharField(max_length=10)
    line = models.CharField(max_length=10)
    direction = models.PositiveSmallIntegerField()
    latitude = models.FloatField()
    longitude = models.FloatField()
    last_stop = models.CharField(max_length=10, blank=True)
    observed_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bus", "observed_at"], name="one_position_per_time"),
        ]
        indexes = [
            models.Index(fields=["observed_at"]),
            models.Index(fields=["line", "observed_at"]),
        ]

    def __str__(self) -> str:
        return f"bus {self.bus} line {self.line} {self.observed_at:%Y-%m-%d %H:%M}"


class BusLineHour(models.Model):
    """How many buses of a line ran in an hour. Kept for good; raw positions are not."""

    line = models.CharField(max_length=10)
    hour = models.DateTimeField(help_text="Start of the hour.")
    buses = models.PositiveSmallIntegerField(help_text="Different buses seen in the hour.")
    samples = models.PositiveSmallIntegerField(help_text="Snapshots of the line in the hour.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["line", "hour"], name="one_summary_per_line_hour"),
        ]
        indexes = [models.Index(fields=["hour"])]

    def __str__(self) -> str:
        return f"line {self.line} {self.hour:%Y-%m-%d %H}h {self.buses} buses"


class CollectionRun(models.Model):
    """One attempt to collect a source: what it found, or why it failed."""

    class Source(models.TextChoices):
        CAR_PARKS = "car_parks"
        BUSES = "buses"

    class Status(models.TextChoices):
        STORED = "stored", "new data stored"
        UNCHANGED = "unchanged", "the source had not changed"
        FAILED = "failed"

    source = models.CharField(max_length=20, choices=Source)
    started_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=Status)
    observed_at = models.DateTimeField(null=True, blank=True)
    rows = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0, help_text="Rows that did not parse.")
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["source", "-started_at"])]

    def __str__(self) -> str:
        return f"{self.source} {self.started_at:%Y-%m-%d %H:%M} {self.status}"


class ForecastScore(models.Model):
    """How far off the forecast was over the last days, replayed on what happened."""

    car_park = models.OneToOneField(
        CarPark, on_delete=models.CASCADE, primary_key=True, related_name="forecast_score"
    )
    days = models.PositiveSmallIntegerField(help_text="Past days with something to compare.")
    checks = models.PositiveIntegerField(help_text="Forecasts compared with what happened.")
    forecast_error = models.FloatField(help_text="Average miss of the forecast, in spaces.")
    typical_error = models.FloatField(help_text="Average miss of the typical day alone.")
    unchanged_error = models.FloatField(help_text="Average miss of 'it stays as it is now'.")
    checked_at = models.DateTimeField()

    def __str__(self) -> str:
        return f"{self.car_park}: ±{self.forecast_error}"

    @property
    def better_than_both(self) -> bool:
        return self.forecast_error <= min(self.typical_error, self.unchanged_error)
