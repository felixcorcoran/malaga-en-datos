from django.urls import path

from . import views

urlpatterns = [
    path("andalucia/", views.councils, name="councils"),
    path("andalucia/comparar/", views.compare, name="compare"),
    path("andalucia/<str:code>/", views.council, name="council"),
]
