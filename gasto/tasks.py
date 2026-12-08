"""Celery task for the Docker setup: the same import the weekly workflow runs."""

from celery import shared_task

from .importer import all_years, import_year


@shared_task
def import_budgets() -> dict[int, bool]:
    results = {year: import_year(year) for year in all_years()}
    return {year: r.ok for year, r in results.items() if r is not None}
