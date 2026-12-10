from django.urls import path

from . import views

urlpatterns = [
    path("cruceros/", views.calls, name="cruises"),
]
