"""Short relative times: "hace 5 min", "hace 2 h", "hace 3 días"."""

from datetime import datetime

from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def ago(moment: datetime | None, now: datetime | None = None) -> str:
    if not isinstance(moment, datetime):  # None, or a missing value in a template
        return "nunca"
    seconds = max(0, int(((now or timezone.now()) - moment).total_seconds()))
    if seconds < 60:
        return "hace menos de 1 min"
    if seconds < 3600:
        return f"hace {seconds // 60} min"
    if seconds < 2 * 86400:
        return f"hace {seconds // 3600} h"
    return f"hace {seconds // 86400} días"
