from django.contrib import admin

from .models import AccountsYear, Municipality


@admin.register(AccountsYear)
class AccountsYearAdmin(admin.ModelAdmin):
    list_display = ["year", "councils", "imported_at"]


@admin.register(Municipality)
class MunicipalityAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "province"]
    list_filter = ["province"]
    search_fields = ["name", "code"]
