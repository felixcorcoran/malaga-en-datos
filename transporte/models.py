from django.db import models


class Area(models.Model):
    """One of the nine metropolitan transport consortia."""

    code = models.CharField(max_length=10, primary_key=True)
    number = models.CharField(max_length=2, unique=True, help_text="Its number in the API.")
    name = models.CharField(max_length=60)
    url = models.URLField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def slug(self) -> str:
        return self.code.lower()


class Stop(models.Model):
    id = models.CharField(max_length=20, primary_key=True)
    area = models.ForeignKey(Area, on_delete=models.CASCADE, related_name="stops")
    name = models.CharField(max_length=150)
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def number(self) -> str:
        """Its id in the consortium's API, without the area prefix."""
        return self.id.split("_", 1)[-1]


class Route(models.Model):
    class Kind(models.TextChoices):
        BUS = "bus", "Autobús"
        BOAT = "boat", "Barco"

    id = models.CharField(max_length=20, primary_key=True)
    area = models.ForeignKey(Area, on_delete=models.CASCADE, related_name="routes")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=4, choices=Kind, default=Kind.BUS)
    colour = models.CharField(max_length=7, blank=True)
    url = models.URLField(max_length=300, blank=True)
    weekday_trips = models.PositiveIntegerField(
        default=0, help_text="Trips on a normal Wednesday, both directions."
    )
    paths = models.JSONField(
        default=dict, help_text='{"0": [[lat, lon], ...], "1": [...]}, thinned for maps.'
    )
    stops = models.ManyToManyField(Stop, through="RouteStop", related_name="routes")

    class Meta:
        ordering = ["area", "code"]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    @property
    def badge_style(self) -> str:
        """Background in the line's colour, with black or white text, whichever reads better."""
        if not self.colour:
            return ""
        red, green, blue = (int(self.colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
        light = 0.2126 * red + 0.7152 * green + 0.0722 * blue > 0.5
        return f"background: {self.colour}; color: {'#1c1917' if light else '#ffffff'}"


class RouteStop(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="route_stops")
    stop = models.ForeignKey(Stop, on_delete=models.CASCADE, related_name="route_stops")
    direction = models.CharField(max_length=1)
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["route", "direction", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "direction", "position"], name="one_stop_per_position"
            )
        ]

    def __str__(self) -> str:
        return f"{self.route_id} {self.direction} {self.position} {self.stop_id}"


class FeedImport(models.Model):
    """When the feed was last imported, and the day its trip counts are for."""

    imported_at = models.DateTimeField(auto_now_add=True)
    reference_day = models.DateField()
    routes = models.PositiveIntegerField()
    stops = models.PositiveIntegerField()

    class Meta:
        ordering = ["-imported_at"]
        get_latest_by = "imported_at"

    def __str__(self) -> str:
        return f"{self.imported_at:%Y-%m-%d}"


class Station(models.Model):
    """A Renfe Cercanías station in Andalucía, from Renfe's timetable."""

    class Network(models.TextChoices):
        SEVILLA = "30", "Sevilla"
        CADIZ = "31", "Cádiz"
        MALAGA = "32", "Málaga"

    id = models.CharField(primary_key=True, max_length=10)
    name = models.CharField(max_length=120)
    lat = models.FloatField()
    lon = models.FloatField()
    network = models.CharField(max_length=2, choices=Network)

    class Meta:
        ordering = ["network", "name"]

    def __str__(self) -> str:
        return self.name


class TrainLine(models.Model):
    network = models.CharField(max_length=2, choices=Station.Network)
    code = models.CharField(max_length=10)
    colour = models.CharField(max_length=7, blank=True)

    class Meta:
        ordering = ["network", "code"]
        constraints = [
            models.UniqueConstraint(fields=["network", "code"], name="one_train_line_per_code")
        ]

    def __str__(self) -> str:
        return f"{self.get_network_display()} {self.code}"

    @property
    def badge_style(self) -> str:
        return Route(colour=self.colour).badge_style
