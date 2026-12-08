"""Celery task for the Docker setup: the same import the monthly workflow runs."""

from celery import shared_task

from .importer import available_years, client, import_year


@shared_task
def import_accounts() -> dict[int, bool]:
    with client() as http:
        years = available_years(http)[-2:]
    results = {year: import_year(year) for year in years}
    return {year: r.ok for year, r in results.items() if r is not None}
