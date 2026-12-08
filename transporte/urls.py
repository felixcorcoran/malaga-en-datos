from django.urls import path

from . import views

urlpatterns = [
    path("transporte/", views.areas, name="transport"),
    path("transporte/linea/<str:route_id>/", views.route, name="route"),
    path("transporte/parada/<str:stop_id>/", views.stop, name="stop"),
    path("transporte/cercanias/", views.trains, name="trains"),
    path("transporte/cercanias/<slug:slug>/", views.trains, name="trains_network"),
    path("transporte/<slug:slug>/", views.area, name="area"),
]
