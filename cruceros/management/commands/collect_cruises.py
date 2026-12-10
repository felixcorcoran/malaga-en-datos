"""`manage.py collect_cruises`: read the port's cruise forecast once.

With --every, does nothing if it was read in the last that many hours, so it
can run inside the five-minute collection job and still ask the port only a
few times a day. With --since 2023-01, reads every month from then on; with no
calls stored yet, it does that on its own, so the first run fills the history.
Exits with status 1 if a month failed.
"""

from datetime import date, datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from cruceros import collect
from cruceros.models import CruiseCall, CruiseFetch

# The port answers for past months back to here at least.
HISTORY_START = date(2023, 1, 1)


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
            help="Skip if the forecast was read less than HOURS ago.",
        )
        parser.add_argument(
            "--since",
            type=_month,
            metavar="YYYY-MM",
            help="Read every month from this one on (the port keeps past months).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["every"] and collect.recently_fetched(options["every"]):
            self.stdout.write("cruises: read recently, skipped")
            return
        since = options["since"]
        if since is None and not CruiseCall.objects.exists():
            since = HISTORY_START
        failed = []
        for record in collect.collect(since=since):
            self.stdout.write(
                f"cruises {record.month:%Y-%m}: {record.status} "
                f"({record.calls} calls, {record.skipped} skipped, {record.withdrawn} withdrawn)"
            )
            if record.status == CruiseFetch.Status.FAILED:
                failed.append(f"{record.month:%Y-%m}: {record.error}")
        if failed:
            raise CommandError("; ".join(failed))
