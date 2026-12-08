"""Celery task for the Docker setup: the same import the weekly workflow runs."""

from celery import shared_task

from .importer import import_layer
from .sources import LAYERS


@shared_task
def import_places() -> dict[str, bool]:
    return {layer: import_layer(layer).ok for layer in LAYERS}
