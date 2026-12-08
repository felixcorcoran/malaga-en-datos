"""`manage.py import_budgets [year ...]`: import the approved budgets.

With no years, every year from 2011 to next year that the portal has.
Exits with status 1 if any year failed.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from gasto.importer import all_years, import_year


class Command(BaseCommand):
    help = "Import the Ayuntamiento's approved budgets from the open data portal."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("years", nargs="*", type=int, help="Default: every year available.")

    def handle(self, *args: Any, **options: Any) -> None:
        failed = []
        for year in options["years"] or all_years():
            result = import_year(year)
            if result is None:
                self.stdout.write(f"{year}: not published")
            elif result.ok:
                note = "" if result.complete else " (the Ayuntamiento itself is missing)"
                self.stdout.write(f"{year}: {result.rows} lines, {result.skipped} skipped{note}")
            else:
                self.stdout.write(f"{year}: failed ({result.error})")
                failed.append(f"{year}: {result.error}")
        if failed:
            raise CommandError("; ".join(failed))
