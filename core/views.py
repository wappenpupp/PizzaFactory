import datetime

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from . import reports
from .models import Company, Order, SharedCost, user_company


@login_required
def home(request):
    months = SharedCost.objects.dates("month", "month", order="DESC")
    own = user_company(request.user)
    companies = Company.objects.filter(pk=own.pk) if own else Company.objects.all()
    order_days = Order.objects.filter(company__in=companies, date__gte=datetime.date.today() - datetime.timedelta(days=14))
    order_days = order_days.values_list("company__short_name", "date").distinct().order_by("-date")
    return render(request, "core/home.html", {"companies": companies, "months": months, "order_days": order_days})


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
    lines, totals = reports.shared_cost_split(month_date)
    split, shared = reports.area_split()
    return render(request, "core/settlement.html", {
        "month": month_date, "lines": lines, "totals": totals, "split": split, "shared_area": shared,
    })
