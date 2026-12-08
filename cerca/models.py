from django.db import models


class Place(models.Model):
    """A point the city publishes: a bus stop, a defibrillator, a taxi rank…"""

    class Layer(models.TextChoices):
        BUS_STOP = "bus_stop", "Paradas de autobús"
        DEFIBRILLATOR = "defibrillator", "Desfibriladores"
        BIKE_PARKING = "bike_parking", "Aparcamientos de bici"
        TAXI_RANK = "taxi_rank", "Paradas de taxi"
        WIFI = "wifi", "Wifi municipal"

    layer = models.CharField(max_length=20, choices=Layer)
    source_id = models.CharField(max_length=40, help_text="The id in the city's file.")
    name = models.CharField(max_length=200)
    detail = models.CharField(max_length=300, blank=True)
    address = models.CharField(max_length=200, blank=True)
    hours = models.CharField(max_length=200, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    extra = models.JSONField(default=dict, blank=True, help_text="Layer-specific facts.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["layer", "source_id"], name="one_place_per_source_id"),
        ]
        indexes = [models.Index(fields=["latitude", "longitude"])]

    def __str__(self) -> str:
        return f"{self.get_layer_display()}: {self.name}"
