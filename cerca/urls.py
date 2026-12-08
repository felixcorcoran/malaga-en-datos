from django.urls import path

from . import views

urlpatterns = [path("cerca/", views.near, name="near")]
