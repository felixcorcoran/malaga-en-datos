from django.urls import path

from . import views

urlpatterns = [
    path("transporte/", views.areas, name="transport"),
    path("transporte/linea/<str:route_id>/", views.route, name="route"),
    path("transporte/parada/<str:stop_id>/", views.stop, name="stop"),
    path("transporte/<slug:slug>/", views.area, name="area"),
]
