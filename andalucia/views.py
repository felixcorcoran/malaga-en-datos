from decimal import Decimal

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from precios.prices import deflator

from . import queries
from .models import AccountsYear, Municipality, Region

# With no filter, the list shows only this many: all 8,000 make a very long page.
SHORT_LIST = 30


def _year(request: HttpRequest, years: list[AccountsYear]) -> AccountsYear:
    asked = request.GET.get("anio")
    if not asked:
        return years[0]
    try:
        return next(y for y in years if y.year == int(asked))
    except (ValueError, StopIteration):
        raise Http404("No accounts for that year") from None


def councils(request: HttpRequest) -> HttpResponse:
    years = queries.years()
    if not years:
        return render(request, "andalucia/councils.html", {"years": []})
    year = _year(request, years)
    region = Region.objects.filter(slug=request.GET.get("ccaa", "")).first()
    province = request.GET.get("provincia", "")
    band = queries.band_by_slug(request.GET.get("tamano", ""))
    query = request.GET.get("q", "").strip()[:60]
    order = request.GET.get("orden", "nombre")
    if order not in queries.ORDERS:
        order = "nombre"
    filtered = bool(region or province or band or query)
    if not filtered and "orden" not in request.GET:
        order = "habitantes"
    rows = queries.listing(year, region, province, band, query, order)
    total = rows.count()
    if not filtered:
        rows = rows[:SHORT_LIST]
    return render(
        request,
        "andalucia/councils.html",
        {
            "years": years,
            "year": year,
            "regions": Region.objects.all(),
            "region": region,
            "provinces": queries.provinces_of(region),
            "summaries": queries.areas(year, region),
            "bands": queries.BANDS,
            "province": province,
            "band": band,
            "query": query,
            "order": order,
            "rows": rows,
            "filtered": filtered,
            "total": total,
        },
    )


def council(request: HttpRequest, code: str) -> HttpResponse:
    municipality = get_object_or_404(
        Municipality.objects.select_related("province__region"), code=code
    )
    years = list(
        AccountsYear.objects.filter(
            accounts__municipality=municipality, accounts__population__gt=0
        ).order_by("-year")
    )
    if not years:
        raise Http404("No accounts for this council")
    year = _year(request, years)
    detail = queries.detail(municipality, year)
    prices = deflator()
    real = prices is not None and request.GET.get("euros") == "constantes"
    history: list[tuple[int, Decimal]] = []
    if detail:
        for h in detail.history:
            per_person = h.spent / h.population
            history.append(
                (
                    h.year_id,
                    prices.factor(h.year_id) * per_person if real and prices else per_person,
                )
            )
    return render(
        request,
        "andalucia/council.html",
        {
            "municipality": municipality,
            "years": years,
            "year": year,
            "detail": detail,
            "prices": prices,
            "real": real,
            "history": history,
            "history_largest": max((v for _, v in history), default=Decimal(1)),
            "plan": queries.plan(municipality),
            "finances": queries.finances(detail.accounts) if detail else None,
            "planned_and_spent": queries.planned_and_spent(municipality),
        },
    )


def compare(request: HttpRequest) -> HttpResponse:
    asked = [t for t in request.GET.getlist("m") if t.strip()][: queries.MAX_COMPARED]
    chosen: list[Municipality] = []
    missing = []
    for text in asked:
        found = queries.find_municipality(text)
        if found is None:
            missing.append(text)
        elif found not in chosen:
            chosen.append(found)
    years = queries.common_years(chosen) if chosen else []
    comparison = queries.compare(chosen, _year(request, years)) if years else None
    return render(
        request,
        "andalucia/compare.html",
        {
            "chosen": chosen,
            "missing": missing,
            "years": years,
            "comparison": comparison,
            "slots": range(max(0, queries.MAX_COMPARED - len(chosen))),
            "names": Municipality.objects.values_list("name", flat=True),
            "codes": "&".join(f"m={m.code}" for m in chosen),
        },
    )


def old_councils(request: HttpRequest) -> HttpResponse:
    """The list used to be Andalucía's alone: keep its links working."""
    asked = request.GET.copy()
    asked.setdefault("ccaa", "andalucia")
    return redirect(f"{reverse('councils')}?{asked.urlencode()}", permanent=True)
