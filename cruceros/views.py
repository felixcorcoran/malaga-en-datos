from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from . import port, queries


def calls(request: HttpRequest) -> HttpResponse:
    days = queries.upcoming()
    busiest = max((d.passengers for d in days), default=0)
    return render(
        request,
        "cruceros/calls.html",
        {
            "days": days,
            "busiest": busiest,
            "summary": queries.summary(),
            "source": port.PAGE,
            "today": timezone.localdate(),
        },
    )
