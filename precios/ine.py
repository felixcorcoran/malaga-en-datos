"""Spain's consumer price index from the INE's JSON API (Tempus).

Series IPC290751: "Nacional. Índice general. Índice", base 2025, monthly.
https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/IPC290751?nult=400
answers {"Data": [{"Anyo": 2025, "FK_Periodo": 12, "Valor": 100.0, ...}, ...]}.
"""

from collections import defaultdict
from decimal import Decimal
from typing import Any

SERIES = "IPC290751"
URL = f"https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/{SERIES}"
MONTHS = 400  # back to 1993


def yearly_averages(body: dict[str, Any]) -> dict[int, tuple[Decimal, int]]:
    """Year -> (average of its months, number of months)."""
    by_year: dict[int, list[Decimal]] = defaultdict(list)
    for point in body.get("Data") or []:
        try:
            if point.get("Secreto"):
                continue
            by_year[int(point["Anyo"])].append(Decimal(str(point["Valor"])))
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue
    return {
        year: (round(sum(values, Decimal(0)) / len(values), 3), len(values))
        for year, values in by_year.items()
        if values
    }
