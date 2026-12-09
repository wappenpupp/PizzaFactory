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


def _company_by_code():
    return {"pizzalab": Company.objects.filter(short_name="Pizza-Lab").first(),
            "sebaj": Company.objects.filter(short_name="Sebaj").first()}


def shared_cost_split(month):
    """Havi közös költségek felosztása. Visszaad: sorok, cégenkénti teher, a később
    eldöntendő tételek, és egyenleg (ki mennyit fizetett ki vs. mennyi terheli)."""
    split, _ = area_split()
    by_code = _company_by_code()
    pizzalab = by_code["pizzalab"]
    lines, totals = [], defaultdict(Decimal)
    paid = {c: Decimal(0) for c in split}
    pending = []
    for cost in SharedCost.objects.filter(month=month):
        payer = by_code.get(cost.paid_by)
        if cost.key == SharedCost.Key.LATER:
            pending.append({"cost": cost, "payer": payer})
            continue
        if payer in paid:
            paid[payer] += cost.amount
        parts = {}
        for company, data in split.items():
            if cost.key in (SharedCost.Key.PIZZALAB, SharedCost.Key.SEBAJ):
                share = Decimal(1) if company == by_code[cost.key] else Decimal(0)
            elif cost.key == SharedCost.Key.FIXED and cost.fixed_share_pizzalab is not None:
                pct = cost.fixed_share_pizzalab / 100
                share = pct if company == pizzalab else 1 - pct
            else:
                share = data["share"]
            parts[company] = (cost.amount * share).quantize(Decimal(1))
            totals[company] += parts[company]
        lines.append({"cost": cost, "parts": parts, "payer": payer})
    balance = {c: {"paid": paid[c], "due": totals.get(c, Decimal(0)), "diff": paid[c] - totals.get(c, Decimal(0))}
               for c in split}
    return {"lines": lines, "totals": dict(totals), "pending": pending,
            "pending_total": sum((p["cost"].amount for p in pending), Decimal(0)), "balance": balance}


def _need_key(item):
    """Összetevő neve az összesítéshez: árlista neve, ha össze van kötve; különben
    a sorban szereplő név ékezet- és zárójel-tisztítva (pl. "Víz (35)" -> "Víz")."""
    import re
    if item.ingredient_id:
        return item.ingredient.name
    name = re.sub(r"\(.*?\)", "", item.name).replace("à", "á").strip()
    return name.capitalize()


def bake_list(company, date):
    """Napi sütési lista: termékenkénti darabszám a rendelésekből, és a receptúrák
    alapján összesített alapanyag-szükséglet (gramm)."""
    from .models import OrderLine, Recipe

    lines = OrderLine.objects.filter(order__company=company, order__date=date).select_related("product", "order__customer")
    products = defaultdict(Decimal)
    for line in lines:
        products[line.product] += line.quantity
    recipes = {r.product_id: r for r in Recipe.objects.filter(company=company, product__in=list(products)).prefetch_related("lines__ingredient")}
    needs = defaultdict(Decimal)
    rows, missing = [], []
    for product, qty in sorted(products.items(), key=lambda kv: kv[0].name):
        recipe = recipes.get(product.pk)
        cost = recipe.cost_per_piece * qty if recipe else None
        if recipe:
            for item in recipe.lines.all():
                if item.grams:
                    needs[_need_key(item)] += item.grams * qty
        else:
            missing.append(product)
        rows.append({"product": product, "qty": qty, "recipe": recipe,
                     "dough_kg": (recipe.weight_g * qty / 1000) if recipe and recipe.weight_g else None, "cost": cost})
    orders = defaultdict(list)
    for line in lines:
        orders[line.order].append(line)
    return {
        "rows": rows,
        "needs": sorted(((n, (g / 1000).quantize(Decimal("0.001"))) for n, g in needs.items()), key=lambda x: -x[1]),
        "missing": missing,
        "orders": sorted(orders.items(), key=lambda kv: kv[0].customer.name),
        "total_cost": sum((r["cost"] for r in rows if r["cost"] is not None), Decimal(0)),
    }


def company_dashboard(company):
    """Számok a kezdőlap kártyáihoz."""
    import datetime

    from django.db.models import Sum as _Sum

    from .models import Customer, Ingredient, Order, OrderLine, Product, Recipe

    today = datetime.date.today()
    next_day = (Order.objects.filter(company=company, date__gte=today).order_by("date")
                .values_list("date", flat=True).first())
    next_info = None
    if next_day:
        qty = OrderLine.objects.filter(order__company=company, order__date=next_day).aggregate(s=_Sum("quantity"))["s"] or 0
        next_info = {"date": next_day, "orders": Order.objects.filter(company=company, date=next_day).count(), "pieces": qty}
    plan = monthly_plan(company)
    return {
        "company": company,
        "products": Product.objects.filter(company=company, active=True).count(),
        "recipes": Recipe.objects.filter(company=company).count(),
        "ingredients": Ingredient.objects.filter(company=company).count(),
        "customers": Customer.objects.filter(company=company, active=True).count(),
        "next": next_info,
        "plan_revenue": plan["revenue"],
        "plan_result": plan["result"]["avg"],
        "has_plan": bool(plan["channels"]),
    }
