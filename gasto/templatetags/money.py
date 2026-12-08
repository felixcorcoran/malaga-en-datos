"""Euros as people read them: 853,4 millones; 12.300 €."""

from decimal import Decimal

from django import template

register = template.Library()


def _spanish(number: float, decimals: int) -> str:
    text = f"{number:,.{decimals}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


@register.filter
def millions(value: Decimal | float | None) -> str:
    if value is None:
        return "—"
    amount = float(value)
    if abs(amount) >= 1_000_000:
        return f"{_spanish(amount / 1_000_000, 1)} M€"
    return f"{_spanish(amount, 0)} €"


@register.filter
def percent(value: float | None, decimals: int = 1) -> str:
    """With a non-breaking space, so "12 %" never splits across lines."""
    if value is None:
        return ""
    return f"{_spanish(value, decimals)}\u00a0%"


@register.filter
def change(value: float | None) -> str:
    if value is None:
        return "nuevo"
    minus = "\u2212"  # a real minus sign, as wide as the plus
    sign = "+" if value > 0.05 else minus if value < -0.05 else "±"
    return f"{sign}{_spanish(abs(value), 1)}\u00a0%"
