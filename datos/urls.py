from django.contrib.sitemaps.views import sitemap
from django.urls import path, re_path

from . import views
from .sitemaps import SITEMAPS

MONTH = r"(?P<month>\d{4}-\d{2})"

urlpatterns = [
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="sitemap"),
    path("robots.txt", views.robots, name="robots"),
    path("datos/", views.downloads, name="downloads"),
    path("estado/", views.state, name="state"),
    re_path(
        rf"^datos/aparcamientos/(?P<code>[\w-]+)/{MONTH}\.csv$",
        views.car_park_csv,
        name="car_park_csv",
    ),
    re_path(rf"^datos/autobuses/{MONTH}\.csv$", views.buses_csv, name="buses_csv"),
    path("datos/andalucia/<int:year>.csv", views.accounts_csv, name="accounts_csv"),
]
