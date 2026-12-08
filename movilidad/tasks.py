"""Celery tasks: the same collection the scheduled job runs, on a worker."""

from celery import shared_task

from . import backtest, collect


@shared_task
def collect_car_parks() -> str:
    return collect.collect_car_parks().status


@shared_task
def collect_buses() -> str:
    return collect.collect_buses().status


@shared_task
def prune_bus_positions() -> int:
    return collect.prune_bus_positions()


@shared_task
def summarise_bus_hours() -> int:
    return collect.summarise_bus_hours()


@shared_task
def check_forecasts() -> int:
    return backtest.score_all()
