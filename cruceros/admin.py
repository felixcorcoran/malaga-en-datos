from django.contrib import admin

from .models import CruiseCall, CruiseFetch


@admin.register(CruiseCall)
class CruiseCallAdmin(admin.ModelAdmin):
    list_display = ["ship", "arrival", "departure", "passengers", "cruise_line", "withdrawn_at"]
    list_filter = ["cruise_line"]
    search_fields = ["ship", "cruise_line"]
    date_hierarchy = "arrival"


@admin.register(CruiseFetch)
class CruiseFetchAdmin(admin.ModelAdmin):
    list_display = ["month", "fetched_at", "status", "calls", "skipped", "withdrawn", "error"]
    list_filter = ["status"]
