"""`manage.py import_places`: refresh the point layers from the city's files.

Exits with status 1 if any layer failed, so the scheduled job shows up red.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from cerca.importer import import_layer
from cerca.sources import LAYERS


class Command(BaseCommand):
    help = "Import bus stops, defibrillators, bike parking, taxi ranks and municipal wifi."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("layers", nargs="*", help=f"Any of {', '.join(LAYERS)}. Default: all.")

    def handle(self, *args: Any, **options: Any) -> None:
        unknown = set(options["layers"]) - set(LAYERS)
        if unknown:
            raise CommandError(f"Unknown layer: {', '.join(sorted(unknown))}")
        failed = []
        for layer in options["layers"] or LAYERS:
            result = import_layer(layer)
            if result.ok:
                self.stdout.write(
                    f"{layer}: {result.stored} stored, {result.removed} removed, "
                    f"{result.skipped} skipped"
                )
            else:
                self.stdout.write(f"{layer}: failed ({result.error}), kept as it was")
                failed.append(f"{layer}: {result.error}")
        if failed:
            raise CommandError("; ".join(failed))
