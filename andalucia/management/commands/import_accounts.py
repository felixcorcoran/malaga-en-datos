"""`manage.py import_accounts [year ...] [--all] [--only settled|initial]`.

Settled accounts and initial budgets of Andalusian councils, from CONPREL.
With no years, the two most recent years published of each: they still fill
in as councils report late. ``--all`` imports every year from 2014. Needs
mdb-export (package mdbtools). Exits with status 1 if any year failed.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from andalucia import conprel
from andalucia.importer import available_years, client, import_year

KINDS = {"settled": conprel.SETTLED, "initial": conprel.INITIAL}


class Command(BaseCommand):
    help = (
        "Import Andalusian councils' accounts and budgets from the Ministry of Finance (CONPREL)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("years", nargs="*", type=int)
        parser.add_argument("--all", action="store_true", help="Every year from 2014.")
        parser.add_argument(
            "--only", choices=sorted(KINDS), help="Settled accounts or initial budgets alone."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        kinds = [KINDS[options["only"]]] if options["only"] else list(KINDS.values())
        failed = []
        for data in kinds:
            years: list[int] = options["years"]
            if not years:
                with client() as http:
                    found = available_years(http, data)
                years = found if options["all"] else found[-2:]
            for year in years:
                result = import_year(year, data=data)
                if result is None:
                    self.stdout.write(f"{data} {year}: not published")
                elif result.ok:
                    self.stdout.write(f"{data} {year}: {result.councils} councils")
                else:
                    self.stdout.write(f"{data} {year}: failed ({result.error})")
                    failed.append(f"{data} {year}: {result.error}")
        if failed:
            raise CommandError("; ".join(failed))
