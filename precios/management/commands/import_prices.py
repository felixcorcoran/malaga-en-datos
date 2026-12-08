"""`manage.py import_prices`: Spain's yearly consumer price index, from the INE."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from precios.prices import import_prices


class Command(BaseCommand):
    help = "Import the yearly average CPI (INE series IPC290751), to show amounts after inflation."

    def handle(self, *args: Any, **options: Any) -> None:
        years = import_prices()
        if not years:
            raise CommandError("could not read the CPI from the INE")
        self.stdout.write(f"{years} years")
