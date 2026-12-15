import datetime

from django.contrib.staticfiles import finders

from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.clickjacking import xframe_options_sameorigin

from . import reports
from django.db.models import Q

from .models import Company, LegalDocument, Order, Room, SharedCost, user_company


@login_required
def home(request):
    months = SharedCost.objects.dates("month", "month", order="DESC")
    own = user_company(request.user)
    companies = Company.objects.filter(pk=own.pk) if own else Company.objects.all()
    order_days = Order.objects.filter(company__in=companies, date__gte=datetime.date.today() - datetime.timedelta(days=14))
    order_days = order_days.values_list("company__short_name", "date").distinct().order_by("-date")
    themes = {"Sebaj": "sebaj", "Pizza-Lab": "pizzalab"}
    cards = [dict(reports.company_dashboard(c), theme=themes.get(c.short_name, "plain")) for c in companies]
    return render(request, "core/home.html", {"cards": cards, "months": months, "order_days": order_days,
                                              "today": datetime.date.today(),
                                              "legal_docs": _legal_docs(request.user)[:5],
                                              "pizzalab_logo": finders.find("core/img/pizzalab.png") is not None})


@login_required
def bake_list(request, short_name, date):
    company = get_object_or_404(Company, short_name=short_name)
    own = user_company(request.user)
    if own and own != company:
        raise Http404
    day = datetime.date.fromisoformat(date)
    return render(request, "core/bake_list.html", {"company": company, "day": day, **reports.bake_list(company, day)})


@login_required
def company_plan(request, short_name):
    company = get_object_or_404(Company, short_name=short_name)
    own = user_company(request.user)
    if own and own != company:
        raise Http404
    return render(request, "core/plan.html", {"company": company, **reports.monthly_plan(company)})


@login_required
def settlement(request, year, month):
    month_date = datetime.date(year, month, 1)
    split, shared = reports.area_split()
    return render(request, "core/settlement.html", {
        "month": month_date, "split": split, "shared_area": shared, **reports.shared_cost_split(month_date),
    })


def _legal_docs(user):
    own = user_company(user)
    docs = LegalDocument.objects.select_related("company")
    return docs.filter(Q(company=own) | Q(company__isnull=True)) if own else docs


@login_required
def legal_list(request):
    docs = _legal_docs(request.user).exclude(category=LegalDocument.Category.FLOOR_PLAN)
    cat = request.GET.get("kategoria")
    if cat == LegalDocument.Category.FLOOR_PLAN:
        return redirect("floor_plan")
    if cat:
        docs = docs.filter(category=cat)
    categories = [c for c in LegalDocument.Category.choices if c[0] != LegalDocument.Category.FLOOR_PLAN]
    return render(request, "core/legal_list.html", {"docs": docs, "categories": categories, "tab": "docs",
                                                    "current": cat, "today": datetime.date.today()})


def _floor_plans(user):
    """Helyiségbeosztás / alaprajz változatok, a legújabb elöl (kelte, majd feltöltés szerint)."""
    return _legal_docs(user).filter(category=LegalDocument.Category.FLOOR_PLAN).order_by(
        "-document_date", "-uploaded_at")


@login_required
def floor_plan(request):
    plans = list(_floor_plans(request.user))
    latest = plans[0] if plans else None
    is_pdf = bool(latest and latest.file.name.lower().endswith(".pdf"))
    rooms = Room.objects.select_related("company")
    return render(request, "core/floor_plan.html", {
        "latest": latest, "older": plans[1:], "is_pdf": is_pdf, "rooms": rooms, "tab": "floor_plan",
        "total": sum(r.area_m2 for r in rooms)})


@login_required
def floor_plan_latest(request):
    latest = _floor_plans(request.user).first()
    if not latest:
        raise Http404
    return redirect("legal_file", pk=latest.pk)


@login_required
@xframe_options_sameorigin
def legal_file(request, pk):
    doc = get_object_or_404(_legal_docs(request.user), pk=pk)
    try:
        fh = doc.file.open("rb")
    except FileNotFoundError:
        raise Http404
    name = doc.file.name.rsplit("/", 1)[-1].split("_", 1)[-1]
    return FileResponse(fh, as_attachment=request.GET.get("letoltes") == "1", filename=name)


@login_required
def shared_cost_invoice(request, pk):
    cost = get_object_or_404(SharedCost, pk=pk)
    if not cost.invoice:
        raise Http404
    try:
        fh = cost.invoice.open("rb")
    except FileNotFoundError:
        raise Http404
    name = cost.invoice.name.rsplit("/", 1)[-1].split("_", 1)[-1]
    return FileResponse(fh, as_attachment=request.GET.get("letoltes") == "1", filename=name)
