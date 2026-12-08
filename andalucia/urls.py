from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("municipios/", views.councils, name="councils"),
    path("municipios/comparar/", views.compare, name="compare"),
    path("municipios/<str:code>/", views.council, name="council"),
    # Before all of Spain, these pages lived under /andalucia/.
    path("andalucia/", views.old_councils),
    path(
        "andalucia/comparar/",
        RedirectView.as_view(pattern_name="compare", permanent=True, query_string=True),
    ),
    path(
        "andalucia/<str:code>/",
        RedirectView.as_view(pattern_name="council", permanent=True, query_string=True),
    ),
]
