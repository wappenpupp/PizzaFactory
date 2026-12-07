"""Sebaj üzleti terv (Numbers -> Excel export) beolvasása.

Használat:
    python manage.py import_sebaj_plan "Részletes üzleti tervexc.xlsx"

Az üzleti terv NINCS a repóban (bérek, árak) – a fájlt helyben kell megadni.
Többször is futtatható: a meglévő sorokat frissíti, nem duplikál.
"""

import re
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import (
    ChannelPrice, Company, CostItem, Equipment, Investment, Product,
    ProductCategory, SalesChannel, SalesPlan,
)

COST_KIND = {"fix": CostItem.Kind.FIXED, "változó": CostItem.Kind.VARIABLE, "egyéb": CostItem.Kind.OTHER}
EQUIPMENT_KIND = {
    "nagy eszköz": Equipment.Kind.FURNITURE,
    "kis eszköz": Equipment.Kind.TOOL,
    "nagy gépek": Equipment.Kind.LARGE_MACHINE,
    "kis gépek": Equipment.Kind.SMALL_MACHINE,
    "egyéb": Equipment.Kind.OTHER,
}
# Baji bolt: D..H oszlop = kedd..szombat
SHOP_DAYS = {3: SalesPlan.Weekday.TUE, 4: SalesPlan.Weekday.WED, 5: SalesPlan.Weekday.THU,
             6: SalesPlan.Weekday.FRI, 7: SalesPlan.Weekday.SAT}
UNIT_RE = re.compile(r"\s+(\d+(?:[.,]\d+)?\s*(?:kg|g))$", re.IGNORECASE)


def clean(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def num(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def sheet(wb, prefix):
    for name in wb.sheetnames:
        if name.startswith(prefix):
            return wb[name]
    raise CommandError(f"Nincs ilyen munkalap: {prefix}…")


class Command(BaseCommand):
    help = "A Sebaj üzleti terv (xlsx) betöltése a rendszerbe."

    def add_arguments(self, parser):
        parser.add_argument("xlsx", help="az üzleti terv Excel exportja")
        parser.add_argument("--company", default="Sebaj", help="a cég rövid neve (alap: Sebaj)")

    @transaction.atomic
    def handle(self, xlsx, company, **opts):
        import openpyxl

        wb = openpyxl.load_workbook(xlsx, data_only=True)
        self.company, _ = Company.objects.get_or_create(
            short_name=company, defaults={"name": company, "legal_name": "Tenke Gergő Kft"}
        )
        self.stats = {}
        self.import_costs(sheet(wb, "Költség lista"))
        self.import_market(sheet(wb, "Bevétel Pusztánpék"))
        self.import_shop(sheet(wb, "Bevétel Baji Bolt"))
        self.import_equipment(sheet(wb, "Gépek és adataik"))
        self.import_investments(sheet(wb, "Egyszeri beruh"))
        for key, count in self.stats.items():
            self.stdout.write(f"  {key}: {count}")
        self.stdout.write(self.style.SUCCESS("Kész."))

    def bump(self, key):
        self.stats[key] = self.stats.get(key, 0) + 1

    # --- Költség lista: A=csoport, B=név, C/E/G = min/átlag/max havi ---
    def import_costs(self, ws):
        kind = CostItem.Kind.FIXED
        for row in ws.iter_rows(min_row=3, values_only=True):
            group, name = clean(row[0]).lower(), clean(row[1])
            if group in COST_KIND:
                kind = COST_KIND[group]
            if not name or name.lower().startswith("össz") or clean(row[0]).lower().startswith("össz"):
                continue
            CostItem.objects.update_or_create(
                company=self.company, name=name,
                defaults={
                    "kind": kind,
                    "monthly_min": num(row[2]) or 0,
                    "monthly_avg": num(row[4]) or 0,
                    "monthly_max": num(row[6]) or 0,
                },
            )
            self.bump("költség tétel")

    def product(self, name, unit="", category=None, price=None):
        name = clean(name)
        if not unit:
            match = UNIT_RE.search(name)
            if match:
                unit = match.group(1)
        defaults = {"unit": unit} if unit else {}
        if category:
            defaults["category"] = category
        obj, created = Product.objects.get_or_create(company=self.company, name=name, defaults={**defaults, "net_price": price})
        if not created:
            changed = False
            for field, value in defaults.items():
                if not getattr(obj, field):
                    setattr(obj, field, value)
                    changed = True
            if obj.net_price is None and price is not None:
                obj.net_price = price
                changed = True
            if changed:
                obj.save()
        if created:
            self.bump("termék")
        return obj

    # --- Tatai piac: A=termék, B=kiszerelés, C=ár, D=heti db ---
    def import_market(self, ws):
        channel, _ = SalesChannel.objects.get_or_create(
            company=self.company, name="Tatai piac", defaults={"kind": SalesChannel.Kind.MARKET}
        )
        for row in ws.iter_rows(min_row=4, values_only=True):
            name, unit, price, qty = clean(row[0]), clean(row[1]), num(row[2]), num(row[3])
            if not name or price is None:
                if name.lower().startswith("gottwald"):
                    break
                continue
            product = self.product(name, unit=unit, price=price)
            ChannelPrice.objects.update_or_create(product=product, channel=channel, defaults={"net_price": price})
            SalesPlan.objects.update_or_create(product=product, channel=channel, weekday=None,
                                               defaults={"quantity": int(qty or 0)})
            self.bump("tatai piac sor")

    # --- Baji bolt: kategória sorok + A=termék, B=nettó ár, D..H = kedd..szombat db ---
    def import_shop(self, ws):
        channel, _ = SalesChannel.objects.get_or_create(
            company=self.company, name="Baji bolt", defaults={"kind": SalesChannel.Kind.SHOP}
        )
        category = None
        for row in ws.iter_rows(min_row=3, values_only=True):
            name, price = clean(row[0]), num(row[1])
            if not name:
                continue
            if name.lower().startswith("napi bevétel"):
                break
            if price is None:
                category, _ = ProductCategory.objects.get_or_create(name=name)
                continue
            product = self.product(name, category=category, price=price)
            ChannelPrice.objects.update_or_create(product=product, channel=channel, defaults={"net_price": price})
            for col, day in SHOP_DAYS.items():
                qty = num(row[col])
                if qty:
                    SalesPlan.objects.update_or_create(product=product, channel=channel, weekday=day,
                                                       defaults={"quantity": int(qty)})
                else:
                    SalesPlan.objects.filter(product=product, channel=channel, weekday=day).delete()
            self.bump("baji bolt sor")

    # --- Gépek: A=csoport, B=név, C=méret, D=kW, E=tulaj ---
    def import_equipment(self, ws):
        kind = Equipment.Kind.OTHER
        for row in ws.iter_rows(min_row=3, values_only=True):
            group, name = clean(row[0]).lower(), clean(row[1])
            if group in EQUIPMENT_KIND:
                kind = EQUIPMENT_KIND[group]
            if not name:
                continue
            owner = clean(row[4]) if len(row) > 4 else ""
            Equipment.objects.update_or_create(
                name=name, owner=owner, kind=kind,
                defaults={
                    "dimensions": clean(row[2]),
                    "power_kw": num(row[3]),
                    "company": self.company if owner == "Gergő" else None,
                },
            )
            self.bump("gép / eszköz")

    # --- Egyszeri beruházás: A=csoport, B=név, C=összeg ---
    def import_investments(self, ws):
        group = ""
        for row in ws.iter_rows(min_row=3, values_only=True):
            if clean(row[0]):
                group = clean(row[0])
            name = clean(row[1])
            if not name:
                continue
            Investment.objects.update_or_create(company=self.company, group=group, name=name,
                                                defaults={"amount": num(row[2])})
            self.bump("beruházás")
