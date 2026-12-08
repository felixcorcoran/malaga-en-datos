from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from movilidad import queries
from transporte.queries import stops_near

from .models import Place
from .nearby import distance_m, in_malaga, nearby

# Places to start from without sharing a location.
NEIGHBOURHOODS = [
    ("Centro", 36.7213, -4.4214),
    ("El Perchel", 36.7148, -4.4305),
    ("La Malagueta", 36.7196, -4.4108),
    ("Pedregalejo", 36.7212, -4.3829),
    ("El Palo", 36.7213, -4.3612),
    ("Ciudad Jardín", 36.7408, -4.4140),
    ("Huelin", 36.7025, -4.4416),
    ("Carretera de Cádiz", 36.6982, -4.4521),
    ("Teatinos", 36.7234, -4.4776),
    ("Puerto de la Torre", 36.7445, -4.4925),
    ("Churriana", 36.6656, -4.5054),
]
MARKER_LAYERS = [layer for layer, _ in Place.Layer.choices]


def _coordinate(value: str | None) -> float | None:
    try:
        return round(float(value or ""), 4)  # ~10 m: no need for more
    except ValueError:
        return None


def distance_label(metres: float) -> str:
    if metres < 1000:
        return f"{round(metres, -1):.0f} m"
    return f"{metres / 1000:.1f} km".replace(".", ",")


def near(request: HttpRequest) -> HttpResponse:
    lat, lon = _coordinate(request.GET.get("lat")), _coordinate(request.GET.get("lon"))
    context: dict[str, object] = {
        "neighbourhoods": NEIGHBOURHOODS,
        "base_url": reverse("near"),
        "now": None,
    }
    if lat is None or lon is None:
        return render(request, "cerca/near.html", context)
    if not in_malaga(lat, lon):
        context["outside"] = True
        return render(request, "cerca/near.html", context, status=200)

    layers = nearby(lat, lon)
    car_parks = [
        (distance_label(metres), row)
        for metres, row in sorted(
            (
                (distance_m(lat, lon, row.car_park.latitude, row.car_park.longitude), row)
                for row in queries.car_parks_now().rows
                if row.car_park.latitude and row.car_park.longitude
            ),
            key=lambda pair: pair[0],
        )[:3]
    ]
    metro_stops = stops_near(lat, lon)
    name = next((n for n, la, lo in NEIGHBOURHOODS if (la, lo) == (lat, lon)), None)
    markers = [{"lat": lat, "lon": lon, "label": name or "Tu punto", "you": True}] + [
        {
            "lat": n.place.latitude,
            "lon": n.place.longitude,
            "label": f"{n.place.name} · {n.metres} m",
            "layer": MARKER_LAYERS.index(group.layer),
            "small": True,
        }
        for group in layers
        for n in group.places
    ]
    context |= {
        "lat": lat,
        "lon": lon,
        "place_name": name,
        "layers": layers,
        "car_parks": car_parks,
        "metro_stops": metro_stops,
        "markers": markers,
    }
    return render(request, "cerca/near.html", context)
