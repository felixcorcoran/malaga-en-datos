"""`manage.py collect`: one collection of every source, for a scheduled job.

Exits with status 1 if any source failed, so the job shows up red.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from movilidad import collect
from movilidad.models import CollectionRun

COLLECTORS = {
    "car-parks": collect.collect_car_parks,
    "buses": collect.collect_buses,
}


class Command(BaseCommand):
    help = "Collect car park occupancy and bus positions once."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "sources", nargs="*", help=f"Any of {', '.join(COLLECTORS)}. Default: all."
        )
        parser.add_argument("--prune", action="store_true", help="Also delete old bus positions.")

    def handle(self, *args: Any, **options: Any) -> None:
        unknown = set(options["sources"]) - set(COLLECTORS)
        if unknown:
            raise CommandError(f"Unknown source: {', '.join(sorted(unknown))}")
        failed = []
        for name in options["sources"] or COLLECTORS:
            run = COLLECTORS[name]()
            self.stdout.write(f"{name}: {run.status} ({run.rows} rows, {run.skipped} skipped)")
            if run.status == CollectionRun.Status.FAILED:
                failed.append(f"{name}: {run.error}")
        self.stdout.write(f"summarised {collect.summarise_bus_hours()} line-hours")
        if options["prune"]:
            self.stdout.write(f"pruned {collect.prune_bus_positions()} bus positions")
        if failed:
            raise CommandError("; ".join(failed))
