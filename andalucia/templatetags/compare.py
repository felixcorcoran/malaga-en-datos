"""Bar widths for comparisons: a value as a share of the widest one."""

from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def share_of(value: Decimal | float | None, largest: Decimal | float | None) -> str:
    """CSS width in percent, between 0 and 100, with a dot as decimal separator."""
    if not value or not largest:
        return "0"
    share = max(0.0, min(100.0, float(value) / float(largest) * 100))
    return f"{share:.2f}"


@register.filter
def thousands(value: int | None) -> str:
    """591637 -> 591.637."""
    if value is None:
        return "—"
    return f"{value:,}".replace(",", ".")
