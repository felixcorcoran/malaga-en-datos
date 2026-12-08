from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from precios.prices import deflator

from . import queries
from .models import BudgetYear


def budget(request: HttpRequest) -> HttpResponse:
    years = queries.complete_years()
    if not years:
        return render(request, "gasto/budget.html", {"years": []})
    asked = request.GET.get("anio")
    chosen = years[0]
    if asked:
        try:
            chosen = next(y for y in years if y.year == int(asked))
        except (ValueError, StopIteration):
            raise Http404("No budget for that year") from None
    incomplete = BudgetYear.objects.filter(main_entity="").order_by("year")
    prices = deflator()
    budget = queries.year_budget(chosen)
    totals = queries.totals_by_year()
    real = prices is not None and request.GET.get("euros") == "constantes"
    if real and prices:
        totals = queries.in_euros_of(totals, prices.real)
    real_change = (
        prices.change(budget.spending, chosen.year, budget.previous_spending, budget.previous.year)
        if prices and budget.previous
        else None
    )
    return render(
        request,
        "gasto/budget.html",
        {
            "years": years,
            "budget": budget,
            "totals": totals,
            "incomplete": incomplete,
            "prices": prices,
            "real": real,
            "real_change": real_change,
        },
    )
