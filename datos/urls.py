from django.contrib.sitemaps.views import sitemap
from django.urls import path, re_path

from . import feeds, views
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
    path("datos/municipios/<int:year>.csv", views.accounts_csv, name="accounts_csv"),
    path("datos/andalucia/<int:year>.csv", views.accounts_csv),  # its address before Spain
    path("avisos/novedades.xml", feeds.NewsFeed(), name="news_feed"),
    path("avisos/municipios/<str:code>.xml", feeds.CouncilFeed(), name="council_feed"),
    path("avisos/aparcamientos/<str:code>.xml", feeds.CarParkFeed(), name="car_park_feed"),
    path("compartir/web.png", views.site_card, name="site_card"),
    path("compartir/municipios/<str:code>.png", views.council_card, name="council_card"),
    path("compartir/aparcamientos/<str:code>.png", views.car_park_card, name="car_park_card"),
]
