import datetime

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from . import reports
from .models import Company, SharedCost


@login_required
def home(request):
    months = SharedCost.objects.dates("month", "month", order="DESC")
    return render(request, "core/home.html", {"companies": Company.objects.all(), "months": months})


@login_required
def company_plan(request, short_name):
    company = get_object_or_404(Company, short_name=short_name)
    return render(request, "core/plan.html", {"company": company, **reports.monthly_plan(company)})


@login_required
def settlement(request, year, month):
    month_date = datetime.date(year, month, 1)
    lines, totals = reports.shared_cost_split(month_date)
    split, shared = reports.area_split()
    return render(request, "core/settlement.html", {
        "month": month_date, "lines": lines, "totals": totals, "split": split, "shared_area": shared,
    })
