from django.contrib import admin

from .models import Area, FeedImport, Route


@admin.register(Area)
class AreaAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "number"]


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "area", "weekday_trips"]
    list_filter = ["area"]
    search_fields = ["code", "name"]


@admin.register(FeedImport)
class FeedImportAdmin(admin.ModelAdmin):
    list_display = ["imported_at", "reference_day", "routes", "stops"]
