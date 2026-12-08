"""Celery task for the Docker setup: the same import the weekly workflow runs."""

from celery import shared_task

from .importer import import_feed


@shared_task
def import_transport() -> bool:
    return import_feed().ok
