"""Celery task for the Docker setup: the same import the weekly workflow runs."""

from celery import shared_task

from .prices import import_prices as run


@shared_task
def import_prices() -> int:
    return run()
