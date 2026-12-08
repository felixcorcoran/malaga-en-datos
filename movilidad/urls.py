from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("aparcamientos/", views.car_parks, name="car_parks"),
    path("aparcamientos/<slug:code>/", views.car_park, name="car_park"),
    path("autobuses/", views.buses, name="buses"),
    path("autobuses/linea/<slug:line>/", views.bus_line, name="bus_line"),
    path("acerca/", views.about, name="about"),
]
