"""When Postgres cannot be reached, keep the site up and say so."""

import logging
from collections.abc import Callable

from django.db import InterfaceError, OperationalError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

log = logging.getLogger(__name__)

# Feeds, downloads and share images are not pages: a plain 503 is enough there.
NOT_PAGES = (".xml", ".csv", ".png", ".txt")


class DatabaseUnavailableMiddleware:
    """Show the layout with a notice in place of the data while the database is down.

    Nothing is cached: every visit tries the database again, so the full pages
    come back on their own as soon as it answers.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        return self.get_response(request)

    def process_exception(self, request: HttpRequest, exception: Exception) -> HttpResponse | None:
        if not isinstance(exception, OperationalError | InterfaceError):
            return None
        log.warning("database unavailable for %s: %s", request.path, exception)
        if request.path.endswith(NOT_PAGES):
            response = HttpResponse(
                "Los datos no están disponibles ahora mismo.\n",
                status=503,
                content_type="text/plain; charset=utf-8",
            )
        else:
            response = render(request, "datos/no_disponible.html", status=503)
        response["Retry-After"] = "600"
        response["Cache-Control"] = "no-store"
        return response
