"""Számítások a riportokhoz: Sebaj havi terv és közös költség felosztás."""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum

from .models import ChannelPrice, Company, CostItem, Room, SalesPlan, SharedCost

WEEKS_PER_MONTH = Decimal("4.33")


def monthly_plan(company):
    """Tervezett havi nettó bevétel csatornánként és a költség min/átlag/max."""
    prices = {(p.product_id, p.channel_id): p.net_price for p in ChannelPrice.objects.filter(product__company=company)}
    channels = defaultdict(lambda: {"rows": defaultdict(lambda: {"qty": 0, "revenue": Decimal(0)}), "weekly": Decimal(0)})
    for plan in SalesPlan.objects.filter(product__company=company).select_related("product", "channel"):
        price = prices.get((plan.product_id, plan.channel_id)) or plan.product.net_price or Decimal(0)
        ch = channels[plan.channel]
        row = ch["rows"][plan.product]
        row["qty"] += plan.quantity
        row["revenue"] += price * plan.quantity
        ch["weekly"] += price * plan.quantity
    result = []
    for channel, data in sorted(channels.items(), key=lambda kv: kv[0].name):
        rows = sorted(((p, r) for p, r in data["rows"].items() if r["qty"]), key=lambda pr: -pr[1]["revenue"])
        result.append({"channel": channel, "rows": rows, "weekly": data["weekly"],
                       "monthly": (data["weekly"] * WEEKS_PER_MONTH).quantize(Decimal(1))})
    revenue = sum((c["monthly"] for c in result), Decimal(0))
    costs = CostItem.objects.filter(company=company).aggregate(
        min=Sum("monthly_min"), avg=Sum("monthly_avg"), max=Sum("monthly_max"))
    costs = {k: v or Decimal(0) for k, v in costs.items()}
    return {
        "channels": result,
        "revenue": revenue,
        "costs": costs,
        "result": {k: revenue - v for k, v in costs.items()},
        "cost_items": CostItem.objects.filter(company=company),
    }


def area_split():
    """Használt m² cégenként; a közös helyiségek a saját m² arányában oszlanak."""
    own = {c: Decimal(0) for c in Company.objects.all()}
    shared = Decimal(0)
    for room in Room.objects.all():
        if room.company_id:
            own[room.company] += room.area_m2
        else:
            shared += room.area_m2
    total_own = sum(own.values()) or Decimal(1)
    return {c: {"own": a, "share": a / total_own} for c, a in own.items()}, shared


def shared_cost_split(month):
    split, _ = area_split()
    pizzalab = Company.objects.filter(short_name="Pizza-Lab").first()
    lines, totals = [], defaultdict(Decimal)
    for cost in SharedCost.objects.filter(month=month):
        parts = {}
        for company, data in split.items():
            if cost.key == SharedCost.Key.FIXED and cost.fixed_share_pizzalab is not None:
                pct = cost.fixed_share_pizzalab / 100
                share = pct if company == pizzalab else 1 - pct
            else:
                share = data["share"]
            parts[company] = (cost.amount * share).quantize(Decimal(1))
            totals[company] += parts[company]
        lines.append({"cost": cost, "parts": parts})
    return lines, dict(totals)
