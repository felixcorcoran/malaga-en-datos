from typing import Any

from django.core.management.base import BaseCommand

from movilidad.backtest import DAYS, score_all


class Command(BaseCommand):
    help = f"Replay the car park forecast on the last {DAYS} days and store how far off it was."

    def handle(self, *args: Any, **options: Any) -> None:
        scored = score_all()
        self.stdout.write(f"Scored the forecast of {scored} car parks.")
