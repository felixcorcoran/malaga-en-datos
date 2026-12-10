"""`manage.py collect_cruises`: read the port's cruise forecast once.

With --every, this month and the next are read only if they were not in the
last that many hours, so it can run inside the five-minute collection job and
still ask the port only a few times a day. Each run also reads up to --history
past months not stored yet (6 by default), so the history since 2023 fills in
over the first runs without any one of them taking long. --since reads every
month from then on. Exits with status 1 if a month failed.
"""

from datetime import date, datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from cruceros import collect
from cruceros.models import CruiseFetch


def _month(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m").date()
    except ValueError as error:
        raise CommandError(f"--since wants YYYY-MM, not {text!r}") from error


class Command(BaseCommand):
    help = "Collect the Port of Málaga's cruise calls for this month and the next."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--every",
            type=float,
            default=0,
            metavar="HOURS",
            help="Skip this month and the next if read less than HOURS ago.",
        )
        parser.add_argument(
            "--history",
            type=int,
            default=6,
            metavar="MONTHS",
            help="Past months not stored yet to read in this run (default 6).",
        )
        parser.add_argument(
            "--since",
            type=_month,
            metavar="YYYY-MM",
            help="Read every month from this one on (the port keeps past months).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        records = collect.collect(
            since=options["since"], every=options["every"], history=options["history"]
        )
        if not records:
            self.stdout.write("cruises: read recently, history complete; skipped")
            return
        failed = []
        for record in records:
            self.stdout.write(
                f"cruises {record.month:%Y-%m}: {record.status} "
                f"({record.calls} calls, {record.skipped} skipped, {record.withdrawn} withdrawn)"
            )
            if record.status == CruiseFetch.Status.FAILED:
                failed.append(f"{record.month:%Y-%m}: {record.error}")
        if failed:
            raise CommandError("; ".join(failed))
