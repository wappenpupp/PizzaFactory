"""Sebaj gyártási füzet (Numbers -> Excel export) beolvasása:
alapanyag árlista, receptúra lapok, napi rendelési lista.

Használat:
    python manage.py import_sebaj_production "1 szombat exc.xlsx" --date 2026-12-12

Újrafuttatható: az alapanyagokat és receptúrákat frissíti, az adott napi
rendeléseket felülírja.
"""

import datetime
import re
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Company, Customer, Ingredient, Order, OrderLine, Product, Recipe, RecipeItem

SKIP_SHEETS = ("Export Summary", "Alapanyag", "RENDELÉS")

# Rendelési lista oszlopkódja -> termék neve
ORDER_CODES = {
    "Rugbrod": "Rugbrod/sokmagvas",
    "Francia": "Francia paraszt",
    "Focc": "Focaccia",
    "Paraszt": "Paraszt kenyér",
    "Magos": "Sokmagvas cipó 0,75 kg",
    "Toast": "Burgonyás toast",
    "Drc": "Diós rozsos cipó",
    "RC": "Rozsos cipó",
    "Bagi": "Baguette",
    "Gyökér": "Sütőtökös gyökérke",
    "Karika": "Karika sajtos",
    "Kali": "Kalács",
    "Kis kali": "Kis kalács",
    "Babka": "Babka",
    "Diós csiga": "Diós csiga",
    "Kaki csiga": "Kakaos csiga",
    "Fahéj teki": "Fahéjas tekercs",
    "Hotcross": "Hot cross bun",
    "Broki": "Browkie",
}

# Receptúra neve -> termék neve
RECIPE_PRODUCTS = {
    "Burg toast": "Burgonyás toast",
    "Paraszt 840>750": "Paraszt kenyér",
    "Rozsos Cipó": "Rozsos cipó",
    "Magos": "Sokmagvas cipó 0,75 kg",
    "Rugbrod": "Rugbrod/sokmagvas",
    "Francia paraszt kenyér": "Francia paraszt",
    "Sütőtökös gyökérke": "Sütőtökös gyökérke",
    "Baguette": "Baguette",
    "Focaccia": "Focaccia",
    "Foszlós kalács": "Kalács",
}

# Receptúrában használt rövid név -> árlista neve
INGREDIENT_ALIASES = {
    "m700": "mantler700", "mantler 700": "mantler700", "marone": "marrone 00", "maronen": "marrone 00",
    "rozs m1250": "mantler rozs 1250", "rozs": "mantler rozs 1250", "tk rozs": "mantler rozs 1250",
    "dió": "dió", "élesztő": "sörélesztő", "tojàs": "l-es egész", "tojás": "l-es egész",
    "olaj": "napraforgó hidegen s", "olíva olaj": "olíva olaj exsz",
}


def clean(value):
    return re.sub(r"\s+", " ", str(value)).strip() if value is not None else ""


def num(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    return None


def next_saturday():
    today = datetime.date.today()
    return today + datetime.timedelta(days=(5 - today.weekday()) % 7 or 7)


class Command(BaseCommand):
    help = "A Sebaj gyártási füzet (alapanyag, receptúra, rendelés) betöltése."

    def add_arguments(self, parser):
        parser.add_argument("xlsx")
        parser.add_argument("--date", help="a rendelési lista napja (ÉÉÉÉ-HH-NN), alap: következő szombat")
        parser.add_argument("--company", default="Sebaj")

    @transaction.atomic
    def handle(self, xlsx, date, company, **opts):
        import openpyxl

        wb = openpyxl.load_workbook(xlsx, data_only=True)
        try:
            self.company = Company.objects.get(short_name=company)
        except Company.DoesNotExist:
            raise CommandError(f"Nincs ilyen cég: {company} – futtasd előbb: seed_base")
        self.date = datetime.date.fromisoformat(date) if date else next_saturday()
        self.ingredients = {}

        sheets = {name.split(" - ")[0]: wb[name] for name in wb.sheetnames}
        n_ing = self.import_ingredients(sheets["Alapanyag"])
        n_rec = sum(self.import_recipes(name, ws) for name, ws in sheets.items() if name not in SKIP_SHEETS)
        n_ord = self.import_orders(sheets["RENDELÉS"])
        self.stdout.write(f"  alapanyag: {n_ing}\n  receptúra: {n_rec}\n  rendelés ({self.date}): {n_ord}")
        self.stdout.write(self.style.SUCCESS("Kész."))

    # A=név, B=nettó ár/kg, D=beszállító, E=kiszerelés, F=hiány; csoport sor: csak A
    def import_ingredients(self, ws):
        category, count = "", 0
        for row in ws.iter_rows(min_row=3, values_only=True):
            name = clean(row[0])
            if not name:
                continue
            if row[1] is None and row[2] is None and row[3] is None and row[4] is None:
                category = name.capitalize()
                continue
            supplier = clean(row[3])
            obj, _ = Ingredient.objects.update_or_create(
                company=self.company, name=name,
                defaults={
                    "category": category,
                    "unit_price": num(row[1]) or 0,
                    "supplier": "" if supplier == "BESZÁLLÍTÓ" else supplier,
                    "package": clean(row[4]),
                    "out_of_stock": bool(row[5]) if len(row) > 5 else False,
                },
            )
            self.ingredients[name.lower()] = obj
            count += 1
        return count

    def match_ingredient(self, name):
        key = name.lower().strip()
        key = INGREDIENT_ALIASES.get(key, key)
        return self.ingredients.get(key)

    def product(self, name):
        obj, _ = Product.objects.get_or_create(company=self.company, name=name)
        return obj

    # Blokkok: cím sor (csak A), összetevő sorok (A + B/C), összeg sor (A üres, C szám)
    def import_recipes(self, group, ws):
        recipe, position, count = None, 0, 0
        for row in ws.iter_rows(min_row=1, min_col=1, values_only=True):
            row = list(row) + [None] * 8
            name, pct, grams, price = clean(row[0]), num(row[1]), num(row[2]), num(row[5])
            if clean(row[1]) == "%" or name.endswith("táblázat") or name.endswith("LISTA"):
                continue
            is_title = name and all(row[i] is None for i in (1, 2, 3, 5, 6, 7))
            if is_title:
                recipe, position = self.start_recipe(group, name), 0
                count += 1
            elif name and recipe:
                if name.lower().startswith("liszt") and price is None and pct == 1:
                    continue  # a lisztek összege, a fajták külön sorban jönnek
                position += 1
                RecipeItem.objects.create(
                    recipe=recipe, position=position, name=name, percent=pct, grams=grams,
                    price_per_kg=price if price else None, ingredient=self.match_ingredient(name),
                )
            elif not name and recipe and grams is not None:
                recipe.weight_g = grams
                recipe.save(update_fields=["weight_g"])
                recipe = None
        Recipe.objects.filter(company=self.company, group=group.capitalize(), lines__isnull=True).delete()
        return count

    def start_recipe(self, group, name):
        product_name = RECIPE_PRODUCTS.get(name)
        recipe, _ = Recipe.objects.update_or_create(
            company=self.company, group=group.capitalize(), name=name,
            defaults={"product": self.product(product_name) if product_name else None},
        )
        recipe.lines.all().delete()
        return recipe

    # 2. sor: termékkódok E..W; 4. sor: alapmennyiség; 19. sortól: B=vevő, C=átadva, E..W=db
    def import_orders(self, ws):
        rows = list(ws.iter_rows(min_row=1, min_col=1, values_only=True))
        header = rows[1]
        columns = {}
        for idx, code in enumerate(header):
            code = clean(code)
            if code in ORDER_CODES:
                columns[idx] = self.product(ORDER_CODES[code])
        Order.objects.filter(company=self.company, date=self.date).delete()

        def add_order(customer_name, done, values):
            lines = [(columns[i], num(values[i])) for i in columns if i < len(values) and num(values[i])]
            if not lines:
                return 0
            customer, _ = Customer.objects.get_or_create(company=self.company, name=customer_name)
            order = Order.objects.create(company=self.company, date=self.date, customer=customer, done=bool(done))
            OrderLine.objects.bulk_create(OrderLine(order=order, product=p, quantity=q) for p, q in lines)
            return 1

        count = add_order("Bolt + piac (alapmennyiség)", False, rows[3])
        for values in rows[18:]:
            name = clean(values[1]) if len(values) > 1 else ""
            if name:
                count += add_order(name, values[2] is True, values)
        return count
