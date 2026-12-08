from django.contrib import admin

from .models import BudgetYear


@admin.register(BudgetYear)
class BudgetYearAdmin(admin.ModelAdmin):
    list_display = ["year", "rows", "main_entity", "imported_at"]
