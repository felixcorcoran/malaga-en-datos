"""Celery task for the Docker setup: the same import the monthly workflow runs."""

from celery import shared_task

from . import conprel
from .importer import available_years, client, import_year


@shared_task
def import_accounts() -> dict[str, bool]:
    done = {}
    for data in (conprel.SETTLED, conprel.INITIAL):
        with client() as http:
            years = available_years(http, data)[-2:]
        for year in years:
            result = import_year(year, data=data)
            if result is not None:
                done[f"{data} {year}"] = result.ok
    return done
