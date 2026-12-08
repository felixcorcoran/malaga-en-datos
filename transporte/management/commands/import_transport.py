"""`manage.py import_transport`: the metropolitan bus network of Andalucía (GTFS).

Replaces every area, line and stop. Exits with status 1 if it failed.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from transporte.importer import import_feed


class Command(BaseCommand):
    help = "Import the lines and stops of Andalucía's metropolitan transport consortia."

    def handle(self, *args: Any, **options: Any) -> None:
        result = import_feed()
        if not result.ok:
            raise CommandError(result.error)
        self.stdout.write(f"{result.routes} lines, {result.stops} stops")
