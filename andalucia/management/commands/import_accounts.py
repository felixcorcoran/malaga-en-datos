"""`manage.py import_accounts [year ...] [--all]`: settled budgets of Andalusian councils.

With no years, the two most recent years published: they still fill in as
councils report late. ``--all`` imports every year from 2014. Needs
mdb-export (package mdbtools). Exits with status 1 if any year failed.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from andalucia.importer import available_years, client, import_year


class Command(BaseCommand):
    help = "Import Andalusian councils' settled budgets from the Ministry of Finance (CONPREL)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("years", nargs="*", type=int)
        parser.add_argument("--all", action="store_true", help="Every year from 2014.")

    def handle(self, *args: Any, **options: Any) -> None:
        years: list[int] = options["years"]
        if not years:
            with client() as http:
                found = available_years(http)
            years = found if options["all"] else found[-2:]
        failed = []
        for year in years:
            result = import_year(year)
            if result is None:
                self.stdout.write(f"{year}: not published")
            elif result.ok:
                self.stdout.write(f"{year}: {result.councils} councils")
            else:
                self.stdout.write(f"{year}: failed ({result.error})")
                failed.append(f"{year}: {result.error}")
        if failed:
            raise CommandError("; ".join(failed))
