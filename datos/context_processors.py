"""Template variables every page needs."""

from typing import Any

from django.conf import settings
from django.http import HttpRequest


def analytics(request: HttpRequest) -> dict[str, Any]:
    """Whether to load Vercel Web Analytics (cookieless page views; only on Vercel)."""
    return {"vercel_analytics": settings.VERCEL_ANALYTICS}
