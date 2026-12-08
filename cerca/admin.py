from django.contrib import admin

from .models import Place


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ["name", "layer", "address", "hours", "updated_at"]
    list_filter = ["layer"]
    search_fields = ["name", "address"]
