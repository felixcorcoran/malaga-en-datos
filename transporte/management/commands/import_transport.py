"""`manage.py import_transport`: the metropolitan bus network of Andalucía (GTFS)
and the Renfe Cercanías stations.

Replaces every area, line and stop, and every station. Exits with status 1 if
either failed.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from transporte.importer import import_feed, import_stations


class Command(BaseCommand):
    help = "Import the lines and stops of Andalucía's metropolitan transport consortia."

    def handle(self, *args: Any, **options: Any) -> None:
        result = import_feed()
        if result.ok:
            self.stdout.write(f"{result.routes} lines, {result.stops} stops")
        stations = import_stations()
        if stations.ok:
            self.stdout.write(f"{stations.stops} Cercanías stations")
        failed = [r.error for r in (result, stations) if not r.ok]
        if failed:
            raise CommandError("; ".join(failed))
