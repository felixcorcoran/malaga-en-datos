from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("movilidad.urls")),
    path("", include("cerca.urls")),
    path("", include("gasto.urls")),
    path("", include("andalucia.urls")),
    path("", include("transporte.urls")),
    path("", include("datos.urls")),
    path("", include("cruceros.urls")),
]
