from django.contrib import admin

from .models import BusLineHour, BusPosition, CarPark, CarParkReading, CollectionRun


@admin.register(CarPark)
class CarParkAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "address", "in_catalogue"]


@admin.register(CarParkReading)
class CarParkReadingAdmin(admin.ModelAdmin):
    list_display = ["car_park", "observed_at", "free_spaces"]
    list_filter = ["car_park"]
    date_hierarchy = "observed_at"


@admin.register(BusPosition)
class BusPositionAdmin(admin.ModelAdmin):
    list_display = ["bus", "line", "direction", "observed_at", "last_stop"]
    list_filter = ["line"]
    date_hierarchy = "observed_at"


@admin.register(CollectionRun)
class CollectionRunAdmin(admin.ModelAdmin):
    list_display = ["source", "started_at", "status", "rows", "skipped", "observed_at"]
    list_filter = ["source", "status"]


@admin.register(BusLineHour)
class BusLineHourAdmin(admin.ModelAdmin):
    list_display = ["line", "hour", "buses", "samples"]
    list_filter = ["line"]
    date_hierarchy = "hour"
